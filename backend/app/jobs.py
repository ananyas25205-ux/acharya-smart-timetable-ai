from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.auth import identity
from app.db import engine,tables,snapshot,identifier,plain,audit,fingerprint,serialize_writes
from app.problem import Problem,validate,session_key

api=APIRouter(dependencies=[Depends(identity)])


class Generate(BaseModel):
    academic_term_id:str
    mode:Literal["weekly","semester","adjusted"]="adjusted"
    algorithm:Literal["CP-SAT","Genetic","Memetic","Compare"]="CP-SAT"
    seconds:int=Field(10,ge=1,le=120)
    seed:int=Field(42,ge=0,le=2**31-1)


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


def current_protected(conn,term,mode):
    v=tables()["timetable_versions"]
    current=conn.scalar(select(v.c.id).where(v.c.academic_term_id==term,v.c.mode==mode,v.c.status=="Published"))
    return [s for s in entries(conn,current) if s["locked"] or s["completed"]] if current else []


def enqueue(conn,data,user,parent=None,reference=()):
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
    errors=Problem(snap,data.mode,pins).errors
    if errors:
        raise HTTPException(422,errors)
    jid=identifier()
    opts=data.model_dump()|{"pinned":pins,"parent":parent,"reference":list(reference)}
    conn.execute(tables()["generation_jobs"].insert().values(id=jid,academic_term_id=data.academic_term_id,
        owner=user,status="QUEUED",settings=opts,snapshot=snap,input_hash=fingerprint(snap)))
    audit(conn,user,"generation queued",jid)
    return {"id":jid,"status":"QUEUED"}


@api.post("/timetables/generate",status_code=202)
def generate(data:Generate,user=Depends(identity)):
    with engine.begin() as conn:
        serialize_writes(conn)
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
def cancel(id:str,user=Depends(identity)):
    t=tables()["generation_jobs"]
    with engine.begin() as c:
        serialize_writes(c)
        if not c.execute(t.update().where(t.c.id==id,t.c.status.in_(["RUNNING","QUEUED"])).values(status="CANCELLED",finished_at=datetime.now(timezone.utc))).rowcount:
            raise HTTPException(409,"Only queued or running jobs can be cancelled.")
        audit(c,user["username"],"cancel job",id)
    return {"status":"CANCELLED"}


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
    pins+=j["settings"].get("pinned",[])
    prefs={rid:{(w,start,room,tuple(team)) for w,start,room,team in options} for rid,options in v["metrics"].get("weekly_preferences",{}).items()}
    report=validate(Problem(live,v["mode"],pins,prefs,j["settings"].get("reference",[])),sessions)
    report["inputs_changed"]=fingerprint(live)!=j["input_hash"]
    return report


@api.post("/timetables/{id}/validate")
def verify_version(id:str):
    with engine.connect() as c:
        return review(c,one(c,"timetable_versions",id),entries(c,id))


@api.post("/timetables/{id}/publish")
def publish(id:str,user=Depends(identity)):
    t=tables()["timetable_versions"]
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        report=review(c,v,entries(c,id))
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        if snapshot(c,v["academic_term_id"])["academic-terms"][0]["status"]!="Active":
            raise HTTPException(409,"Activate this term before publication.")
        c.execute(t.update().where(t.c.academic_term_id==v["academic_term_id"],t.c.mode==v["mode"],t.c.status=="Published").values(status="Historical"))
        c.execute(t.update().where(t.c.id==id).values(status="Published",published_at=datetime.now(timezone.utc)))
        audit(c,user["username"],"published revision",id)
    return {"status":"Published"}


class Edit(BaseModel):
    session_id:str
    room_id:str|None=None
    day:str|None=None
    start_min:int|None=Field(None,ge=0,le=1439)
    faculty_ids:list[str]|None=None
    locked:bool|None=None
    completed:bool|None=None


@api.patch("/timetables/{id}/entries")
def edit(id:str,data:Edit,user=Depends(identity)):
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


@api.post("/timetables/{id}/reschedule")
def reschedule(id:str,user=Depends(identity)):
    with engine.begin() as c:
        serialize_writes(c)
        v=one(c,"timetable_versions",id)
        return enqueue(c,Generate(academic_term_id=v["academic_term_id"],mode=v["mode"]),user["username"],id,entries(c,id))
