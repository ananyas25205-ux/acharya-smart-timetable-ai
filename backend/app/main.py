import os
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo
from collections import Counter
from fastapi import APIRouter,Depends,FastAPI,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select,text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from app import auth,jobs,workbooks,exports,integrations,backups,planning,manual_import,mailer
from app.auth import identity,require_roles
from app.calendar_engine import Calendar
from app.db import CATALOG,DEFAULTS,engine,tables,rows,settings,snapshot,serialize_writes,audit
from app.records import save,get_record,target_semesters,faculty_matches_sem,rename_faculty_id
from app.problem import Problem

app=FastAPI(title="Acharya Smart Timetable AI",version="0.1.0",docs_url="/api/docs",openapi_url="/api/openapi.json")
base="/api/v1"
api=APIRouter(prefix=base,dependencies=[Depends(identity)])
app.include_router(auth.api,prefix=base)
app.include_router(auth.users_api,prefix=base)
for router in [jobs.api,workbooks.api,exports.api,integrations.api,backups.api,planning.api,manual_import.api,mailer.api]:
    app.include_router(router,prefix=base)


@app.exception_handler(ValueError)
def validation_error(req,exc):
    return JSONResponse({"detail":str(exc)},status_code=422)


@app.exception_handler(IntegrityError)
def integrity_error(req,exc):
    msg=str(getattr(exc,"orig",exc)).lower()
    if "one_active_term" in msg:
        return JSONResponse({"detail":"Another academic semester is already Active. Switch it to Draft first or save again."},status_code=409)
    if "duplicate key" in msg or "unique constraint" in msg:
        return JSONResponse({"detail":"A record with this same ID or unique combination already exists."},status_code=409)
    if "foreign key" in msg:
        return JSONResponse({"detail":"This record is referenced by other data (or references a missing ID) and cannot be changed/removed."},status_code=409)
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


class SearchSettings(BaseModel):
    model_config=ConfigDict(extra="forbid")
    population:int=Field(18,ge=4,le=300)
    generations:int=Field(250,ge=1,le=5000)
    mutation:float=Field(.06,ge=0,le=1)
    crossover:float=Field(.8,ge=0,le=1)
    tournament:int=Field(3,ge=2,le=30)
    elite_fraction:float=Field(.06,ge=.01,le=.5)
    repair_trials:int=Field(100,ge=1,le=2000)
    cp_workers:int=Field(1,ge=1,le=4)
    search_log:bool=False
    include_rooms_in_generation:bool=False
    enforce_semester_hours:bool=False


class Configuration(BaseModel):
    solver:SearchSettings|None=None
    model_config=ConfigDict(extra="forbid")
    institution:str|None=Field(None,min_length=1,max_length=160)
    affiliation:str|None=Field(None,min_length=1,max_length=240)
    department:str|None=Field(None,min_length=1,max_length=160)
    document_code:str|None=Field(None,min_length=1,max_length=80)
    timezone:str|None=None
    setup_step:int|None=Field(None,ge=0,le=15)
    weights:dict[str,int]|None=None


@api.patch("/settings")
def update_settings(data:Configuration,user=Depends(require_roles("admin"))):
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
        snap=snapshot(c,term)
        p=Problem(snap,mode)
        issues=list(p.errors)
        if mode=="adjusted" and not p.enforce_semester_hours:
            for err in Problem(snap,"weekly").errors:
                if err not in issues:
                    issues.append(err)
        nss_codes={s["subject_code"] for s in snap["subjects"] if s.get("subject_type")=="NSS"}
        by_req=Counter(a["requirement_id"] for a in snap["faculty-allocations"] if a.get("status","Active")=="Active")
        for r in snap["teaching-requirements"]:
            if r["subject_code"] in nss_codes:
                continue
            if r["session_type"]=="Laboratory" and by_req[r["requirement_id"]]<2:
                issues.append(f"{r['requirement_id']}: Laboratory requires 2 assigned teachers (currently {by_req[r['requirement_id']]}).")
        return {"ready":not issues,"issues":issues,"requirements":len(p.target),"eligible_assignments":sum(map(len,p.domains.values()))}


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
def dashboard(term:str="",sem:int|None=None):
    with engine.connect() as c:
        terms=rows(c,"academic_terms")
        active=next((t for t in terms if t["academic_term_id"]==term),None) if term else next((t for t in terms if t["status"]=="Active"),None)
        if not active:
            return {"term":None,"terms":terms,"counts":{},"events":[],"workload":[],"coverage":[],"versions":[]}
        data=snapshot(c,active["academic_term_id"])
        sems=target_semesters(data,sem)
        sem_subjects=[s for s in data["subjects"] if s.get("semester_number") in sems]
        sem_codes={s["subject_code"] for s in sem_subjects}
        sem_sections=[s for s in data["sections"] if not sems or s.get("semester_number") in sems]
        sem_sec_ids={s["section_id"] for s in sem_sections}
        sem_groups=[g for g in data["student-groups"] if g["section_id"] in sem_sec_ids]
        sem_reqs=[r for r in data["teaching-requirements"] if r["section_id"] in sem_sec_ids and (not sem_codes or r["subject_code"] in sem_codes)]
        sem_req_ids={r["requirement_id"] for r in sem_reqs}
        alloc_fids={a["faculty_id"] for a in data["faculty-allocations"] if a.get("status","Active")=="Active" and a["requirement_id"] in sem_req_ids}
        incharge_fids={s["class_incharge_id"] for s in sem_sections if s.get("class_incharge_id")}
        has_qual=any(f.get("qualified_subjects") for f in data["faculty"])
        sem_faculty=[f for f in data["faculty"] if (not has_qual and not alloc_fids) or faculty_matches_sem(f,sem_codes,alloc_fids|incharge_fids)]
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
        counts={"faculty":len(sem_faculty),"sections":len(sem_sections),"student-groups":len(sem_groups),"subjects":len(sem_subjects)}
        counts["laboratories"]=sum(r["room_type"]=="Laboratory" for r in data["rooms"])
        counts["classrooms"]=sum(r["room_type"]=="Classroom" for r in data["rooms"])
        days=Calendar(data).statistics() if active["last_day"] or active["teaching_cutoff"] else {}
        instructional={d["date"] for group in days.values() for d in group if d["periods"]}
        today=datetime.now(ZoneInfo(settings(c)["timezone"])).date().isoformat()
        counts.update(instructional_days=len(instructional),remaining_days=sum(d>=today for d in instructional),
                      required_minutes=sum(r["semester_required_minutes"] for r in data["teaching-requirements"]),scheduled_minutes=sum(minutes.values()))
        counts.update(total_calendar_days=(date.fromisoformat(active["end_date"])-date.fromisoformat(active["commencement"])).days+1,
            working_days=len({day["date"] for group in days.values() for day in group if day["working"]}),
            completed_days=sum(d<today for d in instructional),pending_recovery=sum(s["recovery"] and not s["completed"] for s in sessions))
        calendar=Calendar(data)
        room_minutes=Counter()
        for s in sessions:
            room_minutes[s["room_id"]]+=s["end_min"]-s["start_min"]
        utilization=[]
        for room in data["rooms"]:
            capacity=0
            for day in calendar.days() if days else []:
                available=set()
                for section in data["sections"]:
                    sid=section["section_id"]
                    template,_=calendar.pattern(day,sid)
                    for a,b in calendar.periods.get(template,[]):
                        if not calendar.event_blocks(day.isoformat(),a,b,sid,(),room["room_id"]):
                            available.add((a,b))
                last=0
                for a,b in sorted(available):
                    capacity+=max(0,b-max(a,last))
                    last=max(last,b)
            booked=room_minutes[room["room_id"]]
            utilization.append({"room":room["room_name"],"available_minutes":capacity,"booked_minutes":booked,"percent":round(100*booked/capacity,1) if capacity else None})
        subjects={s["subject_code"]:s for s in data["subjects"]}
        completed_req=Counter()
        for s in sessions:
            if s["completed"]:
                completed_req[s["requirement_id"]]+=s["end_min"]-s["start_min"]
        j_tbl=tables()["generation_jobs"]
        recent_jobs=[dict(r) for r in c.execute(select(j_tbl.c.id,j_tbl.c.status,j_tbl.c.created_at,j_tbl.c.diagnostics).where(j_tbl.c.academic_term_id==active["academic_term_id"]).order_by(j_tbl.c.created_at.desc()).limit(10)).mappings()]
        return {"room_utilization":utilization,"term":active,"terms":terms,"semesters":sorted(sems),"counts":counts,"events":sorted(data["calendar/events"],key=lambda r:r["start_date"]),
                "versions":versions,"selected_version":view,"generation_jobs":recent_jobs,
                "workload":[{"faculty_id":f["faculty_id"],"name":f["faculty_name"],"hours":round(work[f["faculty_id"]]/60,2),"max_weekly_hours":round(f["max_weekly_minutes"]/60,2) if f.get("max_weekly_minutes") else None} for f in sem_faculty],
                "coverage":[{"name":r["requirement_id"],"subject_code":r["subject_code"],"subject_name":subjects.get(r["subject_code"],{}).get("subject_name",r["subject_code"]),"section":r["section_id"],"required":r["semester_required_minutes"],"scheduled":minutes[r["requirement_id"]],"completed":completed_req[r["requirement_id"]]} for r in sem_reqs]}


class BatchItems(BaseModel):
    items:list[dict]=Field(min_length=1,max_length=250)
    mode:Literal["add","update","upsert"]="upsert"


def crud(key):
    spec=CATALOG[key]
    path="/"+key
    @api.get(path,name=f"List {spec['title']}")
    def listing():
        with engine.connect() as c:
            return rows(c,spec["table"])
    @api.post(path,status_code=201,name=f"Create {key}")
    def create(data:dict,user=Depends(require_roles("admin"))):
        with engine.begin() as c:
            serialize_writes(c)
            row=save(c,key,data,"add")
            audit(c,user["username"],"create "+key,row[spec["pk"]])
            return row
    @api.post(path+"/batch",status_code=201,name=f"Batch save {key}")
    def batch_save(data:BatchItems,user=Depends(require_roles("admin"))):
        saved=[]
        with engine.begin() as c:
            serialize_writes(c)
            for item in data.items:
                saved.append(save(c,key,item,data.mode))
            audit(c,user["username"],f"batch {data.mode} {key}",f"{len(saved)} records")
        return {"count":len(saved),"items":saved}
    @api.patch(path+"/{id}",name=f"Update {key}")
    def update(id:str,data:dict,user=Depends(require_roles("admin"))):
        with engine.begin() as c:
            serialize_writes(c)
            old=get_record(c,key,id)
            if not old:
                raise HTTPException(404)
            base_fields={f["name"]:old.get(f["name"]) for f in spec["fields"]}
            if data.get(spec["pk"],id)!=id:
                if key=="faculty":
                    row=rename_faculty_id(c,id,base_fields|data)
                    audit(c,user["username"],"rename faculty",f"{id} -> {row['faculty_id']}")
                    return row
                raise ValueError("Stable ID cannot be changed.")
            row=save(c,key,base_fields|data,"update")
            audit(c,user["username"],"update "+key,id)
            return row
    @api.delete(path+"/{id}",name=f"Remove or archive {key}")
    def remove(id:str,user=Depends(require_roles("admin"))):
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
