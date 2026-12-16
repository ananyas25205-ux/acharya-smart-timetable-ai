from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.auth import identity,require_roles
from app.db import engine,tables,snapshot,identifier,plain,audit,fingerprint,serialize_writes
from app.problem import Problem,validate,session_key

api=APIRouter(dependencies=[Depends(identity)])


class Generate(BaseModel):
    academic_term_id:str
    mode:Literal["weekly","semester","adjusted"]="adjusted"
    algorithm:Literal["Auto","CP-SAT","Genetic","Memetic","Compare"]="Auto"
    seconds:int=Field(10,ge=1,le=120)
    seed:int=Field(42,ge=0,le=2**31-1)
    runs:int=Field(1,ge=1,le=10)


def one(conn,name,id):
    t=tables()[name]
    row=conn.execute(select(t).where(t.c.id==id)).mappings().first()
    if not row:
        raise HTTPException(404,"Record was not found.")
    return plain(dict(row))


def entries(conn,vid):
    t=tables()["teaching_sessions"]
    return plain([dict(r) for r in conn.execute(select(t).where(t.c.version_id==vid).order_by(t.c.day,t.c.start_min,t.c.session_id)).mappings()])


def create_version(conn,job,algorithm,sessions,metrics,parent=None):
    v=tables()["timetable_versions"]
    vid=identifier()
    conn.execute(v.insert().values(id=vid,job_id=job["id"],academic_term_id=job["academic_term_id"],mode=job["settings"]["mode"],
        algorithm=algorithm,status="Draft",metrics=metrics,parent_id=parent))
    if sessions:
        conn.execute(tables()["teaching_sessions"].insert(),[dict(s,version_id=vid) for s in sessions])
    return vid


def publication_scope(table,mode):
    return table.c.mode=="weekly" if mode=="weekly" else table.c.mode.in_(["semester","adjusted"])


def current_protected(conn,term,mode):
    v=tables()["timetable_versions"]
    current=conn.scalar(select(v.c.id).where(v.c.academic_term_id==term,publication_scope(v,mode),v.c.status=="Published"))
    return [s for s in entries(conn,current) if s["locked"] or s["completed"]] if current else []


def enqueue(conn,data,user,parent=None,reference=(),release=(),comparison=None):
    snap=snapshot(conn,data.academic_term_id)
    if snap["academic-terms"][0]["status"]!="Active":
        raise ValueError("Activate the semester before generating a timetable.")
    pins=current_protected(conn,data.academic_term_id,data.mode)
    if parent:
        pins_by_id={s["session_id"]:s for s in pins}
        for s in reference:
            if s["locked"] or s["completed"]:
                pins_by_id.setdefault(s["session_id"],s)
        pins=list(pins_by_id.values())
    release=set(release)
    releasable={s["session_id"] for s in pins if s["locked"] and not s["completed"]}
    if release-releasable:
        raise ValueError("Only locked, uncompleted sessions may be released for a recovery draft.")
    pins=[s for s in pins if s["session_id"] not in release]
    if release:
        audit(conn,user,"authorized lock releases for recovery",", ".join(sorted(release)))
        reference=[s|{"locked":False} if s["session_id"] in release else s for s in reference]
    errors=Problem(snap,data.mode,pins).errors
    if errors:
        raise HTTPException(422,errors)
    jid=identifier()
    opts=data.model_dump()|{"pinned":pins,"parent":parent,"reference":list(reference),"released":sorted(release),"comparison_group":comparison}
    conn.execute(tables()["generation_jobs"].insert().values(id=jid,academic_term_id=data.academic_term_id,
        owner=user,status="QUEUED",settings=opts,snapshot=snap,input_hash=fingerprint(snap)))
    audit(conn,user,"generation queued",jid)
    return {"id":jid,"status":"QUEUED"}


@api.post("/timetables/generate",status_code=202)
def generate(data:Generate,user=Depends(require_roles("admin"))):
    with engine.begin() as conn:
        serialize_writes(conn)
        if data.algorithm=="Compare":
            group=identifier()
            result=[enqueue(conn,data.model_copy(update={"seed":(data.seed+i)%(2**31)}),user["username"],comparison=group) for i in range(data.runs)]
            return result[0]|{"jobs":[r["id"] for r in result],"comparison_group":group}
        return enqueue(conn,data,user["username"])


@api.get("/generation-jobs")
def list_jobs():
    t=tables()["generation_jobs"]
    with engine.connect() as c:
        return [dict(r) for r in c.execute(select(t.c.id,t.c.academic_term_id,t.c.status,t.c.created_at,t.c.diagnostics).order_by(t.c.created_at.desc()).limit(100)).mappings()]


@api.get("/generation-jobs/{id}")
def job(id:str):
    with engine.connect() as c:
        row=one(c,"generation_jobs",id)
        return {k:row[k] for k in ("id","status","diagnostics","created_at","started_at","finished_at")}


@api.post("/generation-jobs/{id}/cancel")
def cancel(id:str,user=Depends(require_roles("admin"))):
    t=tables()["generation_jobs"]
    with engine.begin() as c:
        serialize_writes(c)
        if not c.execute(t.update().where(t.c.id==id,t.c.status.in_(["RUNNING","QUEUED"])).values(status="CANCELLED",finished_at=datetime.now(timezone.utc))).rowcount:
            raise HTTPException(409,"Only queued or running jobs can be cancelled.")
        audit(c,user["username"],"cancel job",id)
    return {"status":"CANCELLED"}


def _delete_version_rows(c,v_ids):
    if not v_ids:
        return
    vt=tables()["timetable_versions"]
    ts=tables()["teaching_sessions"]
    nf=tables()["notifications"]
    c.execute(vt.update().where(vt.c.parent_id.in_(v_ids)).values(parent_id=None))
    c.execute(nf.delete().where(nf.c.version_id.in_(v_ids)))
    c.execute(ts.delete().where(ts.c.version_id.in_(v_ids)))
    c.execute(vt.delete().where(vt.c.id.in_(v_ids)))


@api.delete("/generation-jobs/{id}")
def delete_job(id:str,user=Depends(require_roles("admin"))):
    jt=tables()["generation_jobs"]
    vt=tables()["timetable_versions"]
    with engine.begin() as c:
        serialize_writes(c)
        row=one(c,"generation_jobs",id)
        if row["status"] in ("QUEUED","RUNNING"):
            raise HTTPException(409,"Cancel the running job before deleting it.")
        linked=c.execute(select(vt.c.id,vt.c.status).where(vt.c.job_id==id)).mappings().all()
        if any(v["status"]=="Published" for v in linked):
            raise HTTPException(409,"This run produced a published timetable and cannot be deleted.")
        _delete_version_rows(c,[v["id"] for v in linked])
        c.execute(jt.delete().where(jt.c.id==id))
        audit(c,user["username"],"delete job",id)
    return {"deleted":id}


@api.delete("/timetables/{id}")
def delete_version(id:str,user=Depends(require_roles("admin"))):
    jt=tables()["generation_jobs"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        if v["status"]=="Published":
            raise HTTPException(409,"Published timetables cannot be deleted.")
        _delete_version_rows(c,[id])
        job_row=c.execute(select(jt).where(jt.c.id==v["job_id"])).mappings().first()
        if job_row:
            diag=[d for d in (job_row["diagnostics"] or []) if d.get("version")!=id]
            c.execute(jt.update().where(jt.c.id==job_row["id"]).values(diagnostics=diag))
        audit(c,user["username"],"delete version",id)
    return {"deleted":id}


@api.get("/timetables")
def versions():
    v=tables()["timetable_versions"]
    with engine.connect() as c:
        return [dict(r) for r in c.execute(select(v).order_by(v.c.revision.desc()).limit(200)).mappings()]


@api.get("/timetables/{id}")
def version(id:str):
    with engine.connect() as c:
        return one(c,"timetable_versions",id)|{"sessions":entries(c,id)}


def review(c,v,sessions):
    j=one(c,"generation_jobs",v["job_id"])
    live=snapshot(c,v["academic_term_id"])
    pins=current_protected(c,v["academic_term_id"],v["mode"])
    released=set(j["settings"].get("released",[]))
    pins=[s for s in pins if s["completed"] or s["session_id"] not in released]
    pins+=j["settings"].get("pinned",[])
    prefs={rid:{(w,start,room,tuple(team)) for w,start,room,team in options} for rid,options in v["metrics"].get("weekly_preferences",{}).items()}
    report=validate(Problem(live,v["mode"],pins,prefs,j["settings"].get("reference",[])),sessions)
    report["inputs_changed"]=fingerprint(live)!=j["input_hash"]
    return report


@api.post("/timetables/{id}/validate")
def verify_version(id:str):
    with engine.connect() as c:
        return review(c,one(c,"timetable_versions",id),entries(c,id))


class ApprovalNote(BaseModel):
    note:str|None=Field(None,max_length=500)


def notify(conn,role,title,message,link="",version_id=None):
    conn.execute(tables()["notifications"].insert().values(
        id=identifier(),recipient_role=role,title=title,message=message,link=link,version_id=version_id,is_read=False
    ))


@api.get("/notifications")
def list_notifications(user=Depends(identity)):
    t=tables()["notifications"]
    with engine.connect() as c:
        return plain([dict(r) for r in c.execute(select(t).where(t.c.recipient_role==user["role"]).order_by(t.c.created_at.desc()).limit(40)).mappings()])


@api.post("/notifications/{id}/read")
def read_notification(id:str,user=Depends(identity)):
    t=tables()["notifications"]
    with engine.begin() as c:
        c.execute(t.update().where(t.c.id==id,t.c.recipient_role==user["role"]).values(is_read=True))
    return {"ok":True}


@api.post("/notifications/read-all")
def read_all_notifications(user=Depends(identity)):
    t=tables()["notifications"]
    with engine.begin() as c:
        c.execute(t.update().where(t.c.recipient_role==user["role"],t.c.is_read.is_(False)).values(is_read=True))
    return {"ok":True}


@api.post("/timetables/{id}/submit-approval")
def submit_approval(id:str,data:ApprovalNote|None=None,user=Depends(require_roles("admin"))):
    t=tables()["timetable_versions"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        if v["status"]!="Draft":
            raise HTTPException(409,"Only Draft timetables can be submitted for HOD approval.")
        report=review(c,v,entries(c,id))
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        c.execute(t.update().where(t.c.id==id).values(status="Pending Approval",submitted_by=user["username"],approval_note=data.note if data else None))
        notify(c,"hod",f"Timetable Revision {v['revision']} pending review",
               f"Submitted by {user['username']} for {v['academic_term_id']} ({v['mode']}). Review and approve to notify the coordinator.",
               f"/semester?v={id}",id)
        audit(c,user["username"],"submitted for HOD approval",id)
    return {"status":"Pending Approval"}


@api.post("/timetables/{id}/approve")
def approve(id:str,data:ApprovalNote|None=None,user=Depends(require_roles("hod","admin"))):
    t=tables()["timetable_versions"]
    n=tables()["notifications"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        if v["status"]!="Pending Approval":
            raise HTTPException(409,"Only Pending Approval timetables can be approved.")
        report=review(c,v,entries(c,id))
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        note=data.note if data and data.note else v.get("approval_note")
        now=datetime.now(timezone.utc)
        c.execute(t.update().where(t.c.id==id).values(status="HOD Approved",approved_by=user["username"],approved_at=now,approval_note=note))
        c.execute(n.update().where(n.c.version_id==id,n.c.recipient_role=="hod").values(is_read=True))
        notify(c,"admin",f"HOD approved Revision {v['revision']}",
               f"Approved by {user['username']}. Ready to publish and distribute to faculty and students.",
               f"/faculty-timetable?v={id}",id)
        audit(c,user["username"],"HOD approved timetable (awaiting coordinator publish)",id)
    return {"status":"HOD Approved","approved_by":user["username"]}


@api.post("/timetables/{id}/reject")
def reject_approval(id:str,data:ApprovalNote|None=None,user=Depends(require_roles("admin","hod"))):
    t=tables()["timetable_versions"]
    n=tables()["notifications"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        if v["status"]!="Pending Approval":
            raise HTTPException(409,"Only Pending Approval timetables can be returned.")
        remark=data.note if data and data.note else "Returned for revision"
        c.execute(t.update().where(t.c.id==id).values(status="Draft",approval_note=remark))
        c.execute(n.update().where(n.c.version_id==id,n.c.recipient_role=="hod").values(is_read=True))
        notify(c,"admin",f"Revision {v['revision']} returned by HOD",
               f"Returned by {user['username']}: {remark}",
               f"/editor?v={id}",id)
        audit(c,user["username"],"returned timetable to draft",f"{id}: {remark}")
    return {"status":"Draft"}


@api.post("/timetables/{id}/publish")
def publish(id:str,data:ApprovalNote|None=None,user=Depends(require_roles("admin"))):
    t=tables()["timetable_versions"]
    n=tables()["notifications"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        if v["status"]=="Pending Approval":
            raise HTTPException(409,"This timetable is awaiting HOD approval before it can be published.")
        report=review(c,v,entries(c,id))
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        if snapshot(c,v["academic_term_id"])["academic-terms"][0]["status"]!="Active":
            raise HTTPException(409,"Activate this term before publication.")
        c.execute(t.update().where(t.c.academic_term_id==v["academic_term_id"],publication_scope(t,v["mode"]),t.c.status=="Published").values(status="Historical"))
        note=data.note if data and data.note else v.get("approval_note")
        c.execute(t.update().where(t.c.id==id).values(status="Published",published_at=datetime.now(timezone.utc),approved_by=v.get("approved_by") or user["username"],approval_note=note))
        c.execute(n.update().where(n.c.version_id==id,n.c.recipient_role=="admin").values(is_read=True))
        audit(c,user["username"],"published revision",id)
    return {"status":"Published","approved_by":v.get("approved_by") or user["username"]}


class Edit(BaseModel):
    session_id:str
    room_id:str|None=None
    day:str|None=None
    start_min:int|None=Field(None,ge=0,le=1439)
    faculty_ids:list[str]|None=None
    locked:bool|None=None
    completed:bool|None=None


@api.patch("/timetables/{id}/entries")
def edit(id:str,data:Edit,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        sessions=entries(c,id)
        s=next((s for s in sessions if s["session_id"]==data.session_id),None)
        if not s:
            raise HTTPException(404,"Unknown teaching session.")
        changes=data.model_dump(exclude_none=True,exclude={"session_id"})
        if (s["locked"] or s["completed"]) and set(changes)-{"locked"}:
            raise HTTPException(409,"This session is protected.")
        if "start_min" in changes:
            changes["end_min"]=changes["start_min"]+s["end_min"]-s["start_min"]
        s.update(changes)
        report=review(c,v,sessions)
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        j=one(c,"generation_jobs",v["job_id"])
        vid=create_version(c,j,v["algorithm"],sessions,v["metrics"]|report,id)
        audit(c,user["username"],"edited session",vid)
    return {"id":vid}


class SwapSessions(BaseModel):
    session_a:str
    session_b:str
    swap_rooms:bool=True


@api.post("/timetables/{id}/swap")
def swap_sessions(id:str,data:SwapSessions,user=Depends(require_roles("admin"))):
    if data.session_a==data.session_b:
        raise ValueError("Choose two different sessions to swap.")
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        sessions=entries(c,id)
        a=next((s for s in sessions if s["session_id"]==data.session_a),None)
        b=next((s for s in sessions if s["session_id"]==data.session_b),None)
        if not a or not b:
            raise HTTPException(404,"Unknown teaching session.")
        if a["locked"] or a["completed"] or b["locked"] or b["completed"]:
            raise HTTPException(409,"Protected or completed sessions cannot be swapped.")
        dur_a=a["end_min"]-a["start_min"]
        dur_b=b["end_min"]-b["start_min"]
        a_day,a_start,a_room=a["day"],a["start_min"],a["room_id"]
        b_day,b_start,b_room=b["day"],b["start_min"],b["room_id"]
        a["day"],a["start_min"],a["end_min"]=b_day,b_start,b_start+dur_a
        b["day"],b["start_min"],b["end_min"]=a_day,a_start,a_start+dur_b
        if data.swap_rooms:
            a["room_id"],b["room_id"]=b_room,a_room
        report=review(c,v,sessions)
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        j=one(c,"generation_jobs",v["job_id"])
        vid=create_version(c,j,v["algorithm"],sessions,v["metrics"]|report,id)
        audit(c,user["username"],"swapped sessions",vid)
    return {"id":vid}


class CompleteBatch(BaseModel):
    version_id:str
    session_ids:list[str]=Field(min_length=1,max_length=500)
    completed:bool=True


@api.post("/sessions/{session_id}/complete")
def mark_complete(session_id:str,version_id:str,completed:bool=True,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        one(c,"timetable_versions",version_id)
        t=tables()["teaching_sessions"]
        res=c.execute(t.update().where(t.c.version_id==version_id,t.c.session_id==session_id).values(completed=completed))
        if not res.rowcount:
            raise HTTPException(404,"Unknown teaching session.")
        audit(c,user["username"],"marked session "+("completed" if completed else "incomplete"),f"{version_id}:{session_id}")
    return {"ok":True,"session_id":session_id,"completed":completed}


@api.post("/sessions/complete-batch")
def mark_complete_batch(data:CompleteBatch,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        one(c,"timetable_versions",data.version_id)
        t=tables()["teaching_sessions"]
        res=c.execute(t.update().where(t.c.version_id==data.version_id,t.c.session_id.in_(data.session_ids)).values(completed=data.completed))
        audit(c,user["username"],"bulk completion update",f"{data.version_id}:{res.rowcount}")
    return {"ok":True,"updated":res.rowcount}


class AddRecovery(BaseModel):
    requirement_id:str
    day:str
    start_min:int=Field(ge=0,le=1439)
    room_id:str
    faculty_ids:list[str]=Field(min_length=1,max_length=20)


@api.post("/timetables/{id}/recovery-session")
def add_recovery_session(id:str,data:AddRecovery,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        snap=snapshot(c,v["academic_term_id"])
        req=next((r for r in snap["teaching-requirements"] if r["requirement_id"]==data.requirement_id),None)
        if not req:
            raise ValueError("Unknown teaching requirement in this term.")
        sessions=entries(c,id)
        used={s["session_id"] for s in sessions}
        n=1
        while f"{data.requirement_id}.R{n}" in used:
            n+=1
        new_session=dict(
            session_id=f"{data.requirement_id}.R{n}",
            requirement_id=data.requirement_id,
            day=data.day,
            start_min=data.start_min,
            end_min=data.start_min+req["session_duration_minutes"],
            room_id=data.room_id,
            faculty_ids=sorted(data.faculty_ids),
            locked=False,
            completed=False,
            recovery=True,
        )
        sessions.append(new_session)
        report=review(c,v,sessions)
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        j=one(c,"generation_jobs",v["job_id"])
        vid=create_version(c,j,v["algorithm"],sessions,v["metrics"]|report,id)
        audit(c,user["username"],"added recovery session",vid)
    return {"id":vid,"session_id":new_session["session_id"]}


class RecoveryOptions(BaseModel):
    release_locked:list[str]=Field(default_factory=list,max_length=500)


@api.post("/timetables/{id}/reschedule")
def reschedule(id:str,options:RecoveryOptions|None=None,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        return enqueue(c,Generate(academic_term_id=v["academic_term_id"],mode=v["mode"]),user["username"],id,entries(c,id),options.release_locked if options else [])
