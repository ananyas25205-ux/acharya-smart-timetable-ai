"""Academic planning summaries and bounded reuse of term configuration."""
from datetime import date,timedelta
from collections import Counter
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import select
from app.auth import identity
from app.calendar_engine import Calendar,dates
from app.db import engine,tables,rows,snapshot,serialize_writes,audit,identifier
from app.jobs import one,entries,review
from app.records import get_record,save
from app.penalties import DEFAULT_WEIGHTS,DESCRIPTIONS

api=APIRouter(dependencies=[Depends(identity)])


@api.get("/constraints")
def constraints():
    return {"weights":DEFAULT_WEIGHTS,"descriptions":DESCRIPTIONS,
        "mandatory":["Faculty, section, group and room occupancy","Faculty eligibility and team teaching","Capacity, type and equipment",
        "Continuous teaching blocks and breaks","Approved closures, leave and reservations","Instructional boundaries and exact teaching targets",
        "Official workload and mandatory daily maxima","Protected sessions"]}


@api.get("/calendar/instructional-days")
def instructional(term:str):
    with engine.connect() as c:
        data=snapshot(c,term)
    return {sec:[d for d in days if d["periods"]] for sec,days in Calendar(data).statistics().items()}


@api.get("/calendar/proposed-last-day")
def proposed_day(term:str):
    with engine.connect() as c:
        data=snapshot(c,term)
    term_record=data["academic-terms"][0]
    term_record["teaching_cutoff"]=term_record["teaching_cutoff"] or term_record["end_date"]
    cal=Calendar(data)
    available=[r["date"] for group in cal.statistics().values() for r in group if r["periods"]]
    return {"proposed":max(available,default=None),"official":term_record["last_day"]}


class CopyPlan(BaseModel):
    source_term:str
    target_term:str
    copy_working_days:bool=True
    copy_periods:bool=True


@api.post("/academic-terms/reuse")
def reuse(data:CopyPlan,user=Depends(identity)):
    if data.source_term==data.target_term:
        raise ValueError("Choose different source and target semesters.")
    with engine.begin() as c:
        serialize_writes(c)
        source=snapshot(c,data.source_term)
        target=get_record(c,"academic-terms",data.target_term)
        if not target or target["status"]=="Archived":
            raise ValueError("Select an editable target semester.")
        total=0
        for resource,pk,enabled in [("working-days","rule_id",data.copy_working_days),("period-timings","period_id",data.copy_periods)]:
            if not enabled:
                continue
            if any(r["academic_term_id"]==data.target_term for r in rows(c,resource.replace("-","_"))):
                raise ValueError("The target already has "+resource+". Review its existing configuration.")
            for r in source[resource]:
                save(c,resource,r|{pk:identifier(),"academic_term_id":data.target_term},"add")
                total+=1
        audit(c,user["username"],"reused term configuration",data.target_term)
        return {"copied":total}


@api.get("/teaching-coverage")
def teaching_coverage(version_id:str):
    with engine.connect() as c:
        v=one(c,"timetable_versions",version_id)
        data=snapshot(c,v["academic_term_id"])
        sessions=entries(c,version_id)
        validation=review(c,v,sessions)
    tally=Counter()
    complete=Counter()
    for s in sessions:
        n=s["end_min"]-s["start_min"]
        tally[s["requirement_id"]]+=n
        if s["completed"]:
            complete[s["requirement_id"]]+=n
    result=[]
    for r in data["teaching-requirements"]:
        rid=r["requirement_id"]
        target=r["sessions_per_week"]*r["session_duration_minutes"] if v["mode"]=="weekly" else r["semester_required_minutes"]
        result.append(dict(requirement=rid,subject=r["subject_code"],section=r["section_id"],required_minutes=target,scheduled_minutes=tally[rid],
            completed_minutes=complete[rid],remaining_minutes=max(0,target-complete[rid]),shortage_minutes=max(0,target-tally[rid]),coverage_percent=round(100*tally[rid]/target,2)))
    return {"rows":result,"validation":validation}


@api.get("/timetables/{id}/impact")
def impact(id:str):
    from app.problem import Problem,session_key
    with engine.connect() as c:
        v=one(c,"timetable_versions",id)
        problem=Problem(snapshot(c,v["academic_term_id"]),v["mode"])
        sessions=entries(c,id)
    return [{"session":s["session_id"],"date":s["day"],"requirement":s["requirement_id"],"locked":s["locked"],"completed":s["completed"]}
            for s in sessions if session_key(s) not in problem.lookup]


@api.get("/imports/history")
def import_history():
    t=tables()["imports"]
    with engine.connect() as c:
        return [dict(r) for r in c.execute(select(t.c.id,t.c.owner,t.c.mode,t.c.confirmed,t.c.errors).limit(200)).mappings()]
