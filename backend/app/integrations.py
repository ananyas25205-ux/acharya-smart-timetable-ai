"""Optional calendar integration. Imports enter the same review queue as workbooks."""
import hashlib
import json
import os
import secrets
import time as timer
from datetime import date,datetime,time,timedelta,timezone
from zoneinfo import ZoneInfo
from cryptography.fernet import Fernet
from fastapi import APIRouter,Depends,File,UploadFile,HTTPException
from fastapi.responses import RedirectResponse
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as TokenRequest
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from icalendar import Calendar
import recurring_ical_events
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from app.auth import require_roles,digest
from app.db import engine,tables,settings,identifier,audit,serialize_writes
from app.jobs import one,entries
from app.records import normalize,get_record

api=APIRouter(prefix="/integrations",dependencies=[Depends(require_roles("admin"))])
SCOPES=["https://www.googleapis.com/auth/calendar.calendarlist.readonly","https://www.googleapis.com/auth/calendar.events.owned"]


def configured():
    return os.getenv("GOOGLE_CALENDAR_ENABLED","false").lower()=="true" and all(os.getenv(k) for k in ("GOOGLE_CLIENT_ID","GOOGLE_CLIENT_SECRET","GOOGLE_REDIRECT_URI","TOKEN_ENCRYPTION_KEY"))


def flow():
    if not configured():
        raise HTTPException(409,"Configure the Google OAuth client, redirect URI and encryption key on the server.")
    client={"web":{"client_id":os.environ["GOOGLE_CLIENT_ID"],"client_secret":os.environ["GOOGLE_CLIENT_SECRET"],
                   "auth_uri":"https://accounts.google.com/o/oauth2/auth","token_uri":"https://oauth2.googleapis.com/token"}}
    return Flow.from_client_config(client,scopes=SCOPES,redirect_uri=os.environ["GOOGLE_REDIRECT_URI"],autogenerate_code_verifier=False)


def connection(c,user):
    t=tables()["calendar_connections"]
    return c.execute(select(t).where(t.c.owner==user)).mappings().first()


@api.get("/google/status")
def status(user=Depends(require_roles("admin"))):
    with engine.connect() as c:
        r=connection(c,user["username"])
        return {"configured":bool(configured()),"connected":bool(r and r["encrypted_token"]),"last_sync":r["last_sync"] if r else None}


@api.post("/google/connect")
def connect(user=Depends(require_roles("admin"))):
    f=flow()
    url,state=f.authorization_url(access_type="offline",prompt="consent")
    t=tables()["calendar_connections"]
    values={"state_hash":digest(state),"expires":int(timer.time())+600}
    with engine.begin() as c:
        c.execute(insert(t).values(owner=user["username"],**values).on_conflict_do_update(index_elements=["owner"],set_=values))
    return {"url":url}


@api.get("/google/callback")
def callback(state:str,code:str,user=Depends(require_roles("admin"))):
    t=tables()["calendar_connections"]
    with engine.begin() as c:
        serialize_writes(c)
        r=connection(c,user["username"])
        if not r or not r["state_hash"] or not secrets.compare_digest(r["state_hash"],digest(state)) or r["expires"]<timer.time():
            raise HTTPException(403,"OAuth state expired or mismatched.")
        f=flow()
        f.fetch_token(code=code)
        token=Fernet(os.environ["TOKEN_ENCRYPTION_KEY"]).encrypt(f.credentials.to_json().encode()).decode()
        c.execute(t.update().where(t.c.owner==user["username"]).values(encrypted_token=token,state_hash=None,expires=None))
        audit(c,user["username"],"connected Google Calendar")
    return RedirectResponse("/integration",303)


def service(c,user):
    r=connection(c,user)
    if not configured() or not r or not r["encrypted_token"]:
        raise HTTPException(409,"Connect an authorized Google account first.")
    enc=Fernet(os.environ["TOKEN_ENCRYPTION_KEY"])
    cred=Credentials.from_authorized_user_info(json.loads(enc.decrypt(r["encrypted_token"].encode())))
    if not cred.valid:
        try:
            cred.refresh(TokenRequest())
        except Exception:
            raise HTTPException(409,"Google authorization expired. Reconnect the account.")
        t=tables()["calendar_connections"]
        c.execute(t.update().where(t.c.owner==user).values(encrypted_token=enc.encrypt(cred.to_json().encode()).decode()))
    return build("calendar","v3",credentials=cred,cache_discovery=False)


@api.get("/google/calendars")
def calendars(user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        client=service(c,user["username"])
        items=[]
        token=None
        while True:
            result=client.calendarList().list(minAccessRole="owner",pageToken=token).execute()
            items.extend({"id":r["id"],"name":r["summary"]} for r in result.get("items",[]))
            token=result.get("nextPageToken")
            if not token:
                return items


def import_preview(c,raw,term,section,owner,source):
    if section!="ALL":
        sec=get_record(c,"sections",section)
        if not sec or sec["academic_term_id"]!=term:
            raise ValueError("Select an applicable section.")
    academic=get_record(c,"academic-terms",term)
    if not academic:
        raise ValueError("Unknown academic semester.")
    timezone_local=ZoneInfo(settings(c)["timezone"])
    records=[]
    for uid,title,start,end in raw:
        all_day=not isinstance(start,datetime)
        if not all_day:
            start=start.astimezone(timezone_local) if start.tzinfo else start.replace(tzinfo=timezone_local)
            end=end.astimezone(timezone_local) if end.tzinfo else end.replace(tzinfo=timezone_local)
            if start.date()!=end.date():
                raise ValueError("Split multi-day timed events into daily intervals before import.")
        first=start if all_day else start.date()
        last=end-timedelta(days=1) if all_day else end.date()
        if last.isoformat()<academic["commencement"] or first.isoformat()>academic["end_date"]:
            continue
        rid="EXT-"+digest(source+term+str(uid))[:32]
        record=normalize("calendar/events",dict(event_id=rid,academic_term_id=term,event_name=title,category="College-event",
            start_date=first,end_date=last,all_day=all_day,start_time=None if all_day else start.strftime("%H:%M"),end_time=None if all_day else end.strftime("%H:%M"),
            affected_section_ids=[section],approval="Draft",source_reference=source,external_id=str(uid)[:500],source_timezone=str(timezone_local)))
        records.append({"sheet":"Calendar_Events","row":len(records)+2,"key":"calendar/events","data":record})
        if len(records)>5000:
            raise ValueError("Limit calendar imports to 5,000 events.")
    jid=identifier()
    c.execute(tables()["imports"].insert().values(id=jid,owner=owner,payload=records,errors=[],mode="upsert"))
    return {"id":jid,"count":len(records),"events":[r["data"] for r in records[:50]]}


@api.post("/ics/import")
async def import_ics(term:str,section:str,file:UploadFile=File(...),user=Depends(require_roles("admin"))):
    buf=await file.read(2_000_001)
    if len(buf)>2_000_000:
        raise ValueError("ICS upload exceeds two MB.")
    with engine.begin() as c:
        academic=get_record(c,"academic-terms",term)
        if not academic:
            raise ValueError("Unknown academic semester.")
        source=Calendar.from_ical(buf)
        for event in source.walk("VEVENT"):
            if "UID" not in event or "DTSTART" not in event:
                raise ValueError("Calendar entries require a UID and start time.")
        lower=date.fromisoformat(academic["commencement"])
        upper=date.fromisoformat(academic["end_date"])+timedelta(days=1)
        pages=recurring_ical_events.of(source).paginate(100,start=lower,end=upper)
        raw=[]
        for page in pages:
            for e in page:
                rid=str(e.get("UID"))+"/"+str(e.decoded("RECURRENCE-ID") if e.get("RECURRENCE-ID") else "")
                if str(e.get("STATUS",""))!="CANCELLED":
                    raw.append((rid,str(e.get("SUMMARY","Academic event")),e.decoded("DTSTART"),e.decoded("DTEND")))
                if len(raw)>5000:
                    raise ValueError("Select a calendar containing at most 5,000 occurrences in this term.")
        return import_preview(c,raw,term,section,user["username"],"ICS")


@api.post("/google/import")
def import_google(term:str,section:str,calendar_id:str,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        client=service(c,user["username"])
        a=get_record(c,"academic-terms",term)
        if not a:
            raise ValueError("Unknown term.")
        tz=ZoneInfo(settings(c)["timezone"])
        lower=datetime.combine(date.fromisoformat(a["commencement"]),time.min,tz)
        upper=datetime.combine(date.fromisoformat(a["end_date"])+timedelta(days=1),time.min,tz)
        raw=[]
        token=None
        while True:
            res=client.events().list(calendarId=calendar_id,timeMin=lower.isoformat(),timeMax=upper.isoformat(),singleEvents=True,pageToken=token).execute()
            for e in res.get("items",[]):
                if e.get("status")=="cancelled" or e.get("extendedProperties",{}).get("private",{}).get("acharya"):
                    continue
                def value(v):
                    return date.fromisoformat(v["date"]) if "date" in v else datetime.fromisoformat(v["dateTime"])
                raw.append((e["id"],e.get("summary","Academic event"),value(e["start"]),value(e["end"])))
            token=res.get("nextPageToken")
            if not token or len(raw)>5000:
                break
        return import_preview(c,raw,term,section,user["username"],calendar_id)


@api.post("/google/sync")
def sync(version_id:str,calendar_id:str,user=Depends(require_roles("admin"))):
    owner=user["username"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",version_id)
        if v["status"]!="Published" or v["mode"]=="weekly":
            raise ValueError("Select a published, dated semester timetable.")
        client=service(c,owner)
        tz=ZoneInfo(settings(c)["timezone"])
        maps=tables()["external_event_mappings"]
        prefix=v["academic_term_id"]+"/"
        existing={r.local_id:r.remote_id for r in c.execute(select(maps).where(maps.c.owner==owner,maps.c.calendar_id==calendar_id)) if r.local_id.startswith(prefix)}
        for s in entries(c,version_id):
            key=prefix+s["session_id"]
            remote=digest(owner+calendar_id+key)
            midnight=datetime.combine(date.fromisoformat(s["day"]),time.min,tz)
            body={"summary":s["requirement_id"],"location":s["room_id"],"start":{"dateTime":(midnight+timedelta(minutes=s["start_min"])).isoformat()},
                  "end":{"dateTime":(midnight+timedelta(minutes=s["end_min"])).isoformat()},"extendedProperties":{"private":{"acharya":key}}}
            if key not in existing:
                try:
                    client.events().insert(calendarId=calendar_id,body=body|{"id":remote}).execute()
                except HttpError as e:
                    if e.resp.status!=409:
                        raise
                    client.events().patch(calendarId=calendar_id,eventId=remote,body=body).execute()
                c.execute(insert(maps).values(owner=owner,calendar_id=calendar_id,local_id=key,remote_id=remote).on_conflict_do_nothing())
            else:
                client.events().patch(calendarId=calendar_id,eventId=existing.pop(key),body=body).execute()
        for key,remote in existing.items():
            try:
                client.events().delete(calendarId=calendar_id,eventId=remote).execute()
            except HttpError as e:
                if e.resp.status not in (404,410):
                    raise
            c.execute(maps.delete().where(maps.c.owner==owner,maps.c.calendar_id==calendar_id,maps.c.local_id==key))
        c.execute(tables()["calendar_connections"].update().where(tables()["calendar_connections"].c.owner==owner).values(last_sync=datetime.now(timezone.utc),calendar_id=calendar_id))
        audit(c,owner,"synchronized published timetable",version_id)
    return {"ok":True}


@api.post("/google/disconnect")
def disconnect(user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        t=tables()["calendar_connections"]
        c.execute(t.delete().where(t.c.owner==user["username"]))
        audit(c,user["username"],"disconnected Google Calendar")
    return {"ok":True}
