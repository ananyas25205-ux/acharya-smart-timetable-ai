import os
from datetime import date, datetime
from zoneinfo import ZoneInfo
from collections import Counter
from fastapi import APIRouter,Depends,FastAPI,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select,text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from app import auth,jobs,workbooks,exports,integrations,backups,planning
from app.auth import identity
from app.calendar_engine import Calendar
from app.db import CATALOG,DEFAULTS,engine,tables,rows,settings,snapshot,serialize_writes,audit
from app.records import save,get_record
from app.problem import Problem

app=FastAPI(title="Acharya Smart Timetable AI",version="0.1.0",docs_url="/api/docs",openapi_url="/api/openapi.json")
base="/api/v1"
api=APIRouter(prefix=base,dependencies=[Depends(identity)])
app.include_router(auth.api,prefix=base)
for router in [jobs.api,workbooks.api,exports.api,integrations.api,backups.api,planning.api]:
    app.include_router(router,prefix=base)


@app.exception_handler(ValueError)
def validation_error(req,exc):
    return JSONResponse({"detail":str(exc)},status_code=422)


@app.exception_handler(IntegrityError)
def integrity_error(req,exc):
    return JSONResponse({"detail":"A duplicate, dependent record or database constraint prevents this change."},status_code=409)


@app.middleware("http")
async def headers(req:Request,call_next):
    response=await call_next(req)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    return response


@app.get(base+"/health")
def health():
    with engine.connect() as c:
        revision=c.scalar(text("select version_num from alembic_version"))
    return {"status":"ok","migration":revision}


@api.get("/catalog")
def catalog():
    return CATALOG


@api.get("/settings")
def get_settings():
    with engine.connect() as c:
        return settings(c)


class Configuration(BaseModel):
    model_config=ConfigDict(extra="forbid")
    institution:str|None=Field(None,min_length=1,max_length=160)
    department:str|None=Field(None,min_length=1,max_length=160)
    timezone:str|None=None
    setup_step:int|None=Field(None,ge=0,le=15)
    weights:dict[str,int]|None=None


@api.patch("/settings")
def update_settings(data:Configuration,user=Depends(identity)):
    values=data.model_dump(exclude_none=True)
    if "timezone" in values:
        try:
            ZoneInfo(values["timezone"])
        except Exception:
            raise ValueError("Unknown IANA time zone.")
    if data.weights is not None and (set(data.weights)!=set(DEFAULTS["weights"]) or any(not 0<=w<=10000 for w in data.weights.values())):
        raise ValueError("Supply all supported weights between 0 and 10000.")
    with engine.begin() as c:
        serialize_writes(c)
        merged=settings(c)|values
        t=tables()["app_settings"]
        c.execute(insert(t).values(id="institution",payload=merged).on_conflict_do_update(index_elements=["id"],set_={"payload":merged}))
        audit(c,user["username"],"updated settings")
        return merged


@api.get("/readiness")
def readiness(term:str,mode:str="adjusted"):
    with engine.connect() as c:
        p=Problem(snapshot(c,term),mode)
        return {"ready":not p.errors,"issues":p.errors,"requirements":len(p.target),"eligible_assignments":sum(map(len,p.domains.values()))}


@api.get("/calendar/statistics")
def statistics(term:str):
    with engine.connect() as c:
        return Calendar(snapshot(c,term)).statistics()


@api.get("/audit-logs")
def logs():
    t=tables()["audit_logs"]
    with engine.connect() as c:
        return [dict(r) for r in c.execute(select(t).order_by(t.c.id.desc()).limit(200)).mappings()]


@api.get("/dashboard")
def dashboard(term:str=""):
    with engine.connect() as c:
        terms=rows(c,"academic_terms")
        active=next((t for t in terms if t["academic_term_id"]==term),None) if term else next((t for t in terms if t["status"]=="Active"),None)
        if not active:
            return {"term":None,"terms":terms,"counts":{},"events":[],"workload":[],"coverage":[],"versions":[]}
        data=snapshot(c,active["academic_term_id"])
        v=tables()["timetable_versions"]
        versions=[dict(r) for r in c.execute(select(v).where(v.c.academic_term_id==active["academic_term_id"]).order_by(v.c.revision.desc()).limit(100)).mappings()]
        view=next((r for r in versions if r["status"]=="Published" and r["mode"]!="weekly"),None) or next((r for r in versions if r["mode"]!="weekly"),None)
        sessions=jobs.entries(c,view["id"]) if view else []
        work,minutes=Counter(),Counter()
        for s in sessions:
            duration=s["end_min"]-s["start_min"]
            minutes[s["requirement_id"]]+=duration
            for f in s["faculty_ids"]:
                work[f]+=duration
        counts={k:len(data[k]) for k in ("faculty","sections","subjects","student-groups")}
        counts["laboratories"]=sum(r["room_type"]=="Laboratory" for r in data["rooms"])
        counts["classrooms"]=sum(r["room_type"]=="Classroom" for r in data["rooms"])
        days=Calendar(data).statistics() if active["last_day"] or active["teaching_cutoff"] else {}
        instructional={d["date"] for group in days.values() for d in group if d["periods"]}
        today=datetime.now(ZoneInfo(settings(c)["timezone"])).date().isoformat()
        counts.update(instructional_days=len(instructional),remaining_days=sum(d>=today for d in instructional),
                      required_minutes=sum(r["semester_required_minutes"] for r in data["teaching-requirements"]),scheduled_minutes=sum(minutes.values()))
        return {"term":active,"terms":terms,"counts":counts,"events":sorted(data["calendar/events"],key=lambda r:r["start_date"]),
                "versions":versions,"selected_version":view,"workload":[{"name":f["faculty_name"],"hours":round(work[f["faculty_id"]]/60,2)} for f in data["faculty"]],
                "coverage":[{"name":r["requirement_id"],"section":r["section_id"],"required":r["semester_required_minutes"],"scheduled":minutes[r["requirement_id"]]} for r in data["teaching-requirements"]]}


def crud(key):
    spec=CATALOG[key]
    path="/"+key
    @api.get(path,name=f"List {spec['title']}")
    def listing():
        with engine.connect() as c:
            return rows(c,spec["table"])
    @api.post(path,status_code=201,name=f"Create {key}")
    def create(data:dict,user=Depends(identity)):
        with engine.begin() as c:
            serialize_writes(c)
            row=save(c,key,data,"add")
            audit(c,user["username"],"create "+key,row[spec["pk"]])
            return row
    @api.patch(path+"/{id}",name=f"Update {key}")
    def update(id:str,data:dict,user=Depends(identity)):
        with engine.begin() as c:
            serialize_writes(c)
            old=get_record(c,key,id)
            if not old:
                raise HTTPException(404)
            if data.get(spec["pk"],id)!=id:
                raise ValueError("Stable ID cannot be changed.")
            base_fields={f["name"]:old.get(f["name"]) for f in spec["fields"]}
            row=save(c,key,base_fields|data,"update")
            audit(c,user["username"],"update "+key,id)
            return row
    @api.delete(path+"/{id}",name=f"Remove or archive {key}")
    def remove(id:str,user=Depends(identity)):
        with engine.begin() as c:
            serialize_writes(c)
            old=get_record(c,key,id)
            if not old:
                raise HTTPException(404)
            if "status" in old:
                save(c,key,old|{"status":"Archived"},"update")
            else:
                t=tables()[spec["table"]]
                c.execute(t.delete().where(t.c[spec["pk"]]==id))
            audit(c,user["username"],"archive/remove "+key,id)
            return {"ok":True}


for key in CATALOG:
    crud(key)
app.include_router(api)
