"""Sender email profile and Faculty PDF distribution over standard SMTP."""
from email.message import EmailMessage
import os
import re
import smtplib
import ssl
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from app.auth import require_roles
from app.db import ROOT, audit, engine, serialize_writes, settings, tables
from app.exports import _build_official_pdf
from app.jobs import entries, one

api=APIRouter(dependencies=[Depends(require_roles("admin"))])


def _fernet():
    key=os.getenv("SMTP_ENCRYPTION_KEY") or os.getenv("TOKEN_ENCRYPTION_KEY")
    if key:
        return Fernet(key.encode() if isinstance(key,str) else key)
    if os.getenv("APP_ENV")=="production":
        raise HTTPException(409,"Set TOKEN_ENCRYPTION_KEY on the server or configure SMTP_* environment variables.")
    path=ROOT/".runtime"/"mail.key"
    path.parent.mkdir(exist_ok=True)
    if not path.is_file():
        path.write_bytes(Fernet.generate_key())
    return Fernet(path.read_bytes().strip())


def _env_smtp():
    host=os.getenv("SMTP_HOST","")
    user=os.getenv("SMTP_USER","")
    pw=os.getenv("SMTP_PASSWORD","")
    sender=os.getenv("SMTP_FROM") or user
    if host and sender and pw:
        return {
            "sender_name":os.getenv("SMTP_FROM_NAME","Department Timetable Office"),
            "sender_email":sender,
            "smtp_user":user or sender,
            "smtp_host":host,
            "smtp_port":int(os.getenv("SMTP_PORT","587")),
            "use_tls":os.getenv("SMTP_USE_TLS","true").lower()!="false",
            "password":pw,
        }
    return None


def _resolve_smtp(conn,username):
    t=tables()["mail_profiles"]
    row=conn.execute(select(t).where(t.c.owner==username)).mappings().first()
    if row and row["encrypted_password"]:
        return {
            "sender_name":row["sender_name"],
            "sender_email":row["sender_email"],
            "smtp_user":row["sender_email"],
            "smtp_host":row["smtp_host"],
            "smtp_port":row["smtp_port"],
            "use_tls":bool(row["use_tls"]),
            "password":_fernet().decrypt(row["encrypted_password"].encode()).decode(),
        }
    env_cfg=_env_smtp()
    if env_cfg:
        return env_cfg
    raise HTTPException(409,"Configure your sender email and App Password in Profile before sending emails.")


def _send_messages(cfg,messages):
    ctx=ssl.create_default_context()
    if cfg["smtp_port"]==465:
        client=smtplib.SMTP_SSL(cfg["smtp_host"],cfg["smtp_port"],timeout=25,context=ctx)
    else:
        client=smtplib.SMTP(cfg["smtp_host"],cfg["smtp_port"],timeout=25)
    with client:
        if cfg["smtp_port"]!=465 and cfg["use_tls"]:
            client.starttls(context=ctx)
        client.login(cfg["smtp_user"],cfg["password"])
        results=[]
        for meta,msg in messages:
            try:
                client.send_message(msg)
                results.append(meta|{"status":"sent"})
            except Exception as exc:
                results.append(meta|{"status":"failed","error":str(exc)})
        return results


class MailProfileIn(BaseModel):
    sender_name:str=Field(min_length=1,max_length=160)
    sender_email:str=Field(min_length=3,max_length=320)
    smtp_host:str=Field(min_length=1,max_length=255)
    smtp_port:int=Field(587,ge=1,le=65535)
    use_tls:bool=True
    password:str|None=Field(None,max_length=256)


class TestMailIn(BaseModel):
    recipient:str|None=Field(None,max_length=320)


class EmailFacultyIn(BaseModel):
    version_id:str
    faculty_ids:list[str]=Field(default_factory=list,max_length=200)
    subject:str|None=Field(None,max_length=200)
    message:str|None=Field(None,max_length=2000)


@api.get("/profile/mail")
def get_mail_profile(user=Depends(require_roles("admin"))):
    t=tables()["mail_profiles"]
    with engine.connect() as c:
        row=c.execute(select(t).where(t.c.owner==user["username"])).mappings().first()
    env_cfg=_env_smtp()
    if not row:
        return {
            "sender_name":user.get("full_name") or "CSE Timetable Office",
            "sender_email":user.get("email") or "",
            "smtp_host":"smtp.gmail.com",
            "smtp_port":587,
            "use_tls":True,
            "has_password":False,
            "env_configured":bool(env_cfg),
        }
    return {
        "sender_name":row["sender_name"],
        "sender_email":row["sender_email"],
        "smtp_host":row["smtp_host"],
        "smtp_port":row["smtp_port"],
        "use_tls":bool(row["use_tls"]),
        "has_password":bool(row["encrypted_password"]),
        "env_configured":bool(env_cfg),
    }


@api.put("/profile/mail")
def save_mail_profile(data:MailProfileIn,user=Depends(require_roles("admin"))):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",data.sender_email.strip()):
        raise ValueError("Enter a valid sender email address.")
    t=tables()["mail_profiles"]
    u=tables()["users"]
    with engine.begin() as c:
        serialize_writes(c)
        old=c.execute(select(t).where(t.c.owner==user["username"])).mappings().first()
        enc=old["encrypted_password"] if old else None
        if data.password:
            enc=_fernet().encrypt(data.password.encode()).decode()
        if not enc:
            raise ValueError("Enter an SMTP password or App Password.")
        values={
            "sender_name":data.sender_name.strip(),
            "sender_email":data.sender_email.strip(),
            "smtp_host":data.smtp_host.strip(),
            "smtp_port":data.smtp_port,
            "use_tls":data.use_tls,
            "encrypted_password":enc,
            "updated_at":func.now(),
        }
        c.execute(insert(t).values(owner=user["username"],**values).on_conflict_do_update(index_elements=["owner"],set_=values))
        c.execute(u.update().where(u.c.id==user["username"]).values(email=data.sender_email.strip(),full_name=data.sender_name.strip()))
        audit(c,user["username"],"updated sender email profile",data.sender_email.strip())
    return {"ok":True,"sender_email":data.sender_email.strip(),"has_password":True}


@api.post("/profile/mail/test")
def test_mail(data:TestMailIn|None=None,user=Depends(require_roles("admin"))):
    with engine.connect() as c:
        cfg=_resolve_smtp(c,user["username"])
    to=(data.recipient if data and data.recipient else cfg["sender_email"]).strip()
    msg=EmailMessage()
    msg["Subject"]="Acharya Smart Timetable AI — Test Email"
    msg["From"]=f"{cfg['sender_name']} <{cfg['sender_email']}>"
    msg["To"]=to
    msg.set_content("Your sender email configuration for Acharya Smart Timetable AI is working.")
    try:
        res=_send_messages(cfg,[({"recipient":to},msg)])
    except Exception as exc:
        raise HTTPException(400,f"SMTP connection failed: {exc}")
    if res[0]["status"]!="sent":
        raise HTTPException(400,res[0].get("error","Failed to send test email."))
    return {"ok":True,"recipient":to}


@api.post("/exports/email-faculty")
def email_faculty(data:EmailFacultyIn,user=Depends(require_roles("admin"))):
    with engine.connect() as c:
        cfg=_resolve_smtp(c,user["username"])
        v=one(c,"timetable_versions",data.version_id)
        s=entries(c,data.version_id)
        snap=one(c,"generation_jobs",v["job_id"])["snapshot"]
        config=settings(c)
    term=snap["academic-terms"][0]
    selected=set(data.faculty_ids)
    targets=[f for f in snap["faculty"] if f.get("status","Active")=="Active" and (not selected or f["faculty_id"] in selected)]
    if not targets:
        raise ValueError("Select at least one active faculty member.")
    subject=data.subject or f"Faculty Timetable — AY {term['academic_year']} ({term['designation']} Semester)"
    body_tpl=data.message or (
        f"Dear {{name}},\n\n"
        f"Please find attached your official Faculty Timetable for AY {term['academic_year']} ({term['designation']} Semester), "
        f"effective from {term['first_day']}.\n\n"
        f"Regards,\n{cfg['sender_name']}\n{config['department']}\n{config['institution']}"
    )
    to_send=[]
    skipped=[]
    for fac in targets:
        addr=(fac.get("email") or "").strip()
        if not addr:
            skipped.append({"faculty_id":fac["faculty_id"],"faculty_name":fac["faculty_name"],"email":"","status":"skipped","error":"No email address"})
            continue
        pdf_bytes=_build_official_pdf(snap,v,s,config,faculty=fac["faculty_id"])
        msg=EmailMessage()
        msg["Subject"]=subject
        msg["From"]=f"{cfg['sender_name']} <{cfg['sender_email']}>"
        msg["To"]=addr
        msg.set_content(body_tpl.replace("{name}",fac["faculty_name"]))
        safe_name=re.sub(r"[^A-Za-z0-9_-]+","_",fac["faculty_name"]).strip("_") or fac["faculty_id"]
        msg.add_attachment(pdf_bytes,maintype="application",subtype="pdf",filename=f"{safe_name}_Timetable.pdf")
        to_send.append(({"faculty_id":fac["faculty_id"],"faculty_name":fac["faculty_name"],"email":addr},msg))
    sent_results=[]
    if to_send:
        try:
            sent_results=_send_messages(cfg,to_send)
        except Exception as exc:
            raise HTTPException(400,f"SMTP sign-in or connection failed: {exc}")
    results=sent_results+skipped
    sent_count=sum(1 for r in results if r["status"]=="sent")
    with engine.begin() as c:
        audit(c,user["username"],"emailed faculty timetables",f"version {v['revision']}: {sent_count} sent, {len(results)-sent_count} skipped/failed")
    return {"sent":sent_count,"total":len(results),"results":results}
