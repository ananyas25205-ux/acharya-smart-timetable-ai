"""Academic planning summaries and bounded reuse of term configuration."""
from datetime import date,timedelta
from collections import Counter,defaultdict
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import select
from app.auth import identity,require_roles
from app.calendar_engine import Calendar,dates
from app.db import engine,tables,rows,snapshot,serialize_writes,audit,identifier
from app.jobs import one,entries,review
from app.records import get_record,save,is_qualified_for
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
def reuse(data:CopyPlan,user=Depends(require_roles("admin"))):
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
    subjects={s["subject_code"]:s for s in data["subjects"]}
    nss_codes={code for code,sub in subjects.items() if sub.get("subject_type")=="NSS"}
    section_working_days={sec:sum(1 for d in days if d["working"]) for sec,days in Calendar(data).statistics().items()}
    tally=Counter()
    complete=Counter()
    recovery=Counter()
    sched_cnt=Counter()
    comp_cnt=Counter()
    for s in sessions:
        n=s["end_min"]-s["start_min"]
        tally[s["requirement_id"]]+=n
        sched_cnt[s["requirement_id"]]+=1
        if s["completed"]:
            complete[s["requirement_id"]]+=n
            comp_cnt[s["requirement_id"]]+=1
        if s["recovery"]:
            recovery[s["requirement_id"]]+=1
    result=[]
    for r in data["teaching-requirements"]:
        if r["subject_code"] in nss_codes:
            continue
        rid=r["requirement_id"]
        dur=r["session_duration_minutes"]
        target=r["sessions_per_week"]*dur if v["mode"]=="weekly" else r["semester_required_minutes"]
        vtu_sessions=target//dur if dur else 0
        result.append(dict(
            requirement=rid,
            subject=r["subject_code"],
            subject_name=subjects.get(r["subject_code"],{}).get("subject_name",r["subject_code"]),
            section=r["section_id"],
            student_group=r.get("student_group_id"),
            weekly_sessions=r["sessions_per_week"],
            working_days=section_working_days.get(r["section_id"],0),
            vtu_target_sessions=vtu_sessions,
            scheduled_sessions=sched_cnt[rid],
            completed_sessions=comp_cnt[rid],
            required_minutes=target,
            scheduled_minutes=tally[rid],
            completed_minutes=complete[rid],
            recovery_sessions=recovery[rid],
            remaining_minutes=max(0,target-complete[rid]),
            shortage_minutes=max(0,target-tally[rid]),
            coverage_percent=round(100*tally[rid]/target,2) if target else 100.0,
        ))
    return {"rows":result,"validation":validation,"sessions":sessions,"enforce_semester_hours":bool(data.get("solver",{}).get("enforce_semester_hours",False))}


@api.get("/calendar/working-days")
def working_days_report(term:str):
    with engine.connect() as c:
        data=snapshot(c,term)
    return Calendar(data).statistics()


@api.get("/calendar/available-periods")
def available_periods(term:str,section:str=""):
    with engine.connect() as c:
        data=snapshot(c,term)
    cal=Calendar(data)
    sections=[s["section_id"] for s in data["sections"] if not section or s["section_id"]==section]
    out={}
    for sid in sections:
        items=[]
        for d in cal.days():
            tpl,pat=cal.pattern(d,sid)
            if not tpl:
                continue
            slots=[{"start_min":a,"end_min":b} for a,b in cal.periods.get(tpl,[]) if not cal.event_blocks(d.isoformat(),a,b,sid)]
            if slots:
                items.append({"date":d.isoformat(),"weekday_pattern":pat,"template":tpl,"slots":slots})
        out[sid]=items
    return out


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


@api.get("/planning/course-allotment")
def planning_course_allotment(term:str="",sem:int|None=None):
    from app.db import settings
    from app.exports import build_course_allotment
    with engine.connect() as c:
        if not term:
            t_tbl=tables()["academic_terms"]
            term=c.scalar(select(t_tbl.c.academic_term_id).where(t_tbl.c.status=="Active")) or c.scalar(select(t_tbl.c.academic_term_id).limit(1)) or ""
        if not term:
            raise HTTPException(404,"No academic term configured.")
        data=snapshot(c,term)
        config=settings(c)
    return build_course_allotment(data,config,sem)


@api.post("/planning/auto-allocate")
def auto_allocate_qualified(term:str="",sem:int|None=None,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        if not term:
            t_tbl=tables()["academic_terms"]
            term=c.scalar(select(t_tbl.c.academic_term_id).where(t_tbl.c.status=="Active")) or c.scalar(select(t_tbl.c.academic_term_id).limit(1)) or ""
        if not term:
            raise HTTPException(404,"No academic term configured.")
        data=snapshot(c,term)
        sec_sem={s["section_id"]:s["semester_number"] for s in data["sections"] if s["academic_term_id"]==term}
        nss_codes={s["subject_code"] for s in data["subjects"] if s.get("subject_type")=="NSS"}
        reqs=[r for r in data["teaching-requirements"] if r["academic_term_id"]==term and r["subject_code"] not in nss_codes and (sem is None or sec_sem.get(r["section_id"])==sem)]
        fac_list=[f for f in data["faculty"] if f.get("status","Active")=="Active"]
        all_allocs=data["faculty-allocations"]
        active_by_req={r["requirement_id"]:[] for r in reqs}
        weekly_load=Counter()
        req_map={r["requirement_id"]:r for r in reqs}
        for a in all_allocs:
            if a.get("status","Active")=="Active" and a["requirement_id"] in active_by_req:
                active_by_req[a["requirement_id"]].append(a)
                rq=req_map[a["requirement_id"]]
                weekly_load[a["faculty_id"]]+=rq["sessions_per_week"]*rq["session_duration_minutes"]
        assigned=0
        skipped=0
        for r in reqs:
            rid=r["requirement_id"]
            needed=2 if r.get("session_type")=="Laboratory" else 1
            existing_fids={a["faculty_id"] for a in active_by_req[rid]}
            if len(existing_fids)>=needed:
                continue
            candidates=[f for f in fac_list if (f.get("qualified_subjects") or []) and is_qualified_for(f,r) and f["faculty_id"] not in existing_fids]
            if not candidates:
                skipped+=1
                continue
            mins=r["sessions_per_week"]*r["session_duration_minutes"]
            candidates.sort(key=lambda f:(
                1 if f.get("max_weekly_minutes") and weekly_load[f["faculty_id"]]+mins>f["max_weekly_minutes"] else 0,
                weekly_load[f["faculty_id"]],
                f["faculty_name"],
            ))
            picks=candidates[:needed-len(existing_fids)]
            for idx,fac in enumerate(picks):
                fid=fac["faculty_id"]
                role="Team" if r.get("session_type")=="Laboratory" and (existing_fids or idx>0) else "Primary"
                save(c,"faculty-allocations",{
                    "allocation_id":f"A-{rid}-{fid}",
                    "requirement_id":rid,
                    "faculty_id":fid,
                    "assignment_role":role,
                    "status":"Active",
                },"upsert")
                weekly_load[fid]+=mins
                assigned+=1
            if len(existing_fids)+len(picks)<needed:
                skipped+=1
        audit(c,user["username"],"auto-allocated faculty",f"{term}: {assigned} assigned, {skipped} without qualified faculty")
        return {"assigned":assigned,"skipped":skipped}


def build_timetable_report(c,version_id:str,sem:int|None=None):
    v=one(c,"timetable_versions",version_id)
    term_id=v["academic_term_id"]
    data=snapshot(c,term_id)
    sessions=entries(c,version_id)
    term_rec=next((t for t in data["academic-terms"] if t["academic_term_id"]==term_id),{})
    sections=[s for s in data["sections"] if s.get("status","Active")=="Active" and (sem is None or s.get("semester_number")==sem)]
    sec_map={s["section_id"]:s for s in sections}
    sec_ids=set(sec_map)
    subjects={s["subject_code"]:s for s in data["subjects"]}
    nss_codes={code for code,sub in subjects.items() if sub.get("subject_type")=="NSS"}
    fac_map={f["faculty_id"]:f for f in data["faculty"]}
    room_map={r["room_id"]:r for r in data["rooms"]}
    grp_map={g["group_id"]:g for g in data["student-groups"]}
    reqs=[r for r in data["teaching-requirements"] if r["section_id"] in sec_ids and r["subject_code"] not in nss_codes]
    req_map={r["requirement_id"]:r for r in reqs}
    scoped_sessions=[s for s in sessions if s["requirement_id"] in req_map]
    allocs_by_req=defaultdict(list)
    for a in data["faculty-allocations"]:
        if a.get("status","Active")=="Active" and a["requirement_id"] in req_map:
            allocs_by_req[a["requirement_id"]].append(a)
    cal_stats=Calendar(data).statistics()
    sec_working_days={sid:sum(1 for d in cal_stats.get(sid,[]) if d["working"]) for sid in sec_ids}
    holiday_dates,exam_dates=set(),set()
    f_day=term_rec.get("first_day") or ""
    l_day=term_rec.get("last_day") or term_rec.get("teaching_cutoff") or term_rec.get("end_date") or ""
    for e in data["calendar/events"]:
        if e.get("approval","Approved")!="Approved" or e.get("category") not in ("Holiday","Examination"):
            continue
        cur=date.fromisoformat(e["start_date"])
        end_d=date.fromisoformat(e["end_date"])
        while cur<=end_d:
            iso=cur.isoformat()
            if (not f_day or iso>=f_day) and (not l_day or iso<=l_day):
                (holiday_dates if e["category"]=="Holiday" else exam_dates).add(iso)
            cur+=timedelta(days=1)

    sched_min,comp_min,sched_cnt,comp_cnt,rec_cnt=Counter(),Counter(),Counter(),Counter(),Counter()
    fac_sched_min,fac_comp_min,fac_sched_cnt=Counter(),Counter(),Counter()
    for s in scoped_sessions:
        rid=s["requirement_id"]
        dur=s["end_min"]-s["start_min"]
        sched_min[rid]+=dur
        sched_cnt[rid]+=1
        if s["completed"]:
            comp_min[rid]+=dur
            comp_cnt[rid]+=1
        if s["recovery"]:
            rec_cnt[rid]+=1
        for fid in s["faculty_ids"]:
            fac_sched_min[fid]+=dur
            fac_sched_cnt[fid]+=1
            if s["completed"]:
                fac_comp_min[fid]+=dur

    by_requirement=[]
    sub_agg=defaultdict(lambda:{"req_min":0,"sched_min":0,"comp_min":0,"sched_cnt":0,"comp_cnt":0,"weekly_min":0,"secs":set(),"facs":set(),"rec_cnt":0})
    sec_agg=defaultdict(lambda:{"req_min":0,"sched_min":0,"comp_min":0,"sched_cnt":0,"comp_cnt":0,"subs":set()})
    fac_weekly_min=Counter()
    fac_subs=defaultdict(set)
    fac_secs=defaultdict(set)

    for r in reqs:
        rid=r["requirement_id"]
        sid=r["section_id"]
        scode=r["subject_code"]
        sub=subjects.get(scode,{})
        dur=r["session_duration_minutes"]
        req_m=r["sessions_per_week"]*dur if v["mode"]=="weekly" else r["semester_required_minutes"]
        sch_m=sched_min[rid]
        cmp_m=comp_min[rid]
        short_m=max(0,req_m-sch_m)
        inst_names=[]
        for a in allocs_by_req.get(rid,[]):
            fid=a["faculty_id"]
            fac_weekly_min[fid]+=r["sessions_per_week"]*dur
            fac_subs[fid].add(scode)
            fac_secs[fid].add(sec_map[sid]["section_name"])
            fname=fac_map.get(fid,{}).get("faculty_name",fid)
            if fname not in inst_names:
                inst_names.append(fname)
            sub_agg[scode]["facs"].add(fname)
        grp_name=grp_map.get(r.get("student_group_id") or "",{}).get("batch_name","")
        by_requirement.append({
            "requirement_id":rid,
            "section_id":sid,
            "section_name":sec_map[sid]["section_name"],
            "student_group":grp_name,
            "subject_code":scode,
            "subject_name":sub.get("subject_name",scode),
            "session_type":r["session_type"],
            "instructors":", ".join(inst_names) or "—",
            "weekly_sessions":r["sessions_per_week"],
            "scheduled_sessions":sched_cnt[rid],
            "completed_sessions":comp_cnt[rid],
            "scheduled_hours":round(sch_m/60,2),
            "required_hours":round(req_m/60,2),
            "completed_hours":round(cmp_m/60,2),
            "shortage_hours":round(short_m/60,2),
            "coverage_percent":round(100*sch_m/req_m,1) if req_m else 100.0,
        })
        sa=sub_agg[scode]
        sa["req_min"]+=req_m; sa["sched_min"]+=sch_m; sa["comp_min"]+=cmp_m
        sa["sched_cnt"]+=sched_cnt[rid]; sa["comp_cnt"]+=comp_cnt[rid]
        sa["weekly_min"]+=r["sessions_per_week"]*dur; sa["rec_cnt"]+=rec_cnt[rid]
        sa["secs"].add(sec_map[sid]["section_name"])
        se=sec_agg[sid]
        se["req_min"]+=req_m; se["sched_min"]+=sch_m; se["comp_min"]+=cmp_m
        se["sched_cnt"]+=sched_cnt[rid]; se["comp_cnt"]+=comp_cnt[rid]
        se["subs"].add(scode)

    by_subject=[]
    active_sems={s["semester_number"] for s in sections}
    all_report_codes=sorted(set(sub_agg)|{code for code,sub in subjects.items() if sub.get("status","Active")=="Active" and sub.get("subject_type")=="NSS" and sub.get("semester_number") in active_sems})
    for scode in all_report_codes:
        sub=subjects.get(scode,{})
        is_nss=sub.get("subject_type")=="NSS"
        if is_nss:
            qual_names=[f["faculty_name"] for f in data["faculty"] if f.get("status","Active")=="Active" and any(q==scode or q.startswith(f"{scode}:") for q in (f.get("qualified_subjects") or []))]
            by_subject.append({
                "subject_code":scode,"subject_name":sub.get("subject_name",scode),"subject_type":"NSS (Legend only)","credits":sub.get("credits",0),
                "sections_count":len(sections),"section_names":", ".join(sorted(s["section_name"] for s in sections)),
                "instructors":", ".join(qual_names) or "—","weekly_hours":0.0,"scheduled_sessions":0,"completed_sessions":0,
                "scheduled_hours":0.0,"required_hours":0.0,"completed_hours":0.0,"shortage_hours":0.0,"coverage_percent":None,"legend_only":True,
            })
            continue
        sa=sub_agg[scode]
        req_m=sa["req_min"]; sch_m=sa["sched_min"]; cmp_m=sa["comp_min"]
        by_subject.append({
            "subject_code":scode,"subject_name":sub.get("subject_name",scode),"subject_type":sub.get("subject_type","Theory"),"credits":sub.get("credits"),
            "sections_count":len(sa["secs"]),"section_names":", ".join(sorted(sa["secs"])),
            "instructors":", ".join(sorted(sa["facs"])) or "—",
            "weekly_hours":round(sa["weekly_min"]/60,2),"scheduled_sessions":sa["sched_cnt"],"completed_sessions":sa["comp_cnt"],
            "scheduled_hours":round(sch_m/60,2),"required_hours":round(req_m/60,2),"completed_hours":round(cmp_m/60,2),
            "shortage_hours":round(max(0,req_m-sch_m)/60,2),"coverage_percent":round(100*sch_m/req_m,1) if req_m else 100.0,"legend_only":False,
        })

    by_section=[]
    for sid in sorted(sec_ids,key=lambda k:sec_map[k]["section_name"]):
        sec=sec_map[sid]; se=sec_agg[sid]
        req_m=se["req_min"]; sch_m=se["sched_min"]; cmp_m=se["comp_min"]
        rm_id=sec.get("preferred_room_id") or ""
        by_section.append({
            "section_id":sid,"section_name":sec["section_name"],"semester_number":sec["semester_number"],
            "preferred_room":room_map.get(rm_id,{}).get("room_name",rm_id or "—"),
            "working_days":sec_working_days.get(sid,0),"subjects_count":len(se["subs"]),
            "scheduled_sessions":se["sched_cnt"],"completed_sessions":se["comp_cnt"],
            "scheduled_hours":round(sch_m/60,2),"required_hours":round(req_m/60,2),"completed_hours":round(cmp_m/60,2),
            "shortage_hours":round(max(0,req_m-sch_m)/60,2),"coverage_percent":round(100*sch_m/req_m,1) if req_m else 100.0,
        })

    by_faculty=[]
    active_fids=sorted(set(fac_weekly_min)|set(fac_sched_min),key=lambda fid:fac_map.get(fid,{}).get("faculty_name",fid))
    for fid in active_fids:
        f=fac_map.get(fid,{})
        w_min=fac_weekly_min[fid]
        cap=f.get("max_weekly_minutes") or 0
        by_faculty.append({
            "faculty_id":fid,"faculty_name":f.get("faculty_name",fid),"designation":f.get("designation") or "Faculty",
            "email":f.get("email") or "—","subjects":", ".join(sorted(fac_subs[fid])) or "—","sections":", ".join(sorted(fac_secs[fid])) or "—",
            "weekly_hours":round(w_min/60,2),"scheduled_sessions":fac_sched_cnt[fid],"scheduled_hours":round(fac_sched_min[fid]/60,2),
            "completed_hours":round(fac_comp_min[fid]/60,2),"max_weekly_hours":round(cap/60,2) if cap else None,
            "utilization_percent":round(100*w_min/cap,1) if cap else None,
        })

    tot_req_m=sum(sa["req_min"] for sa in sub_agg.values())
    tot_sch_m=sum(sa["sched_min"] for sa in sub_agg.values())
    tot_cmp_m=sum(sa["comp_min"] for sa in sub_agg.values())
    tot_sched_cnt=sum(sa["sched_cnt"] for sa in sub_agg.values())
    tot_comp_cnt=sum(sa["comp_cnt"] for sa in sub_agg.values())
    avg_wd=round(sum(sec_working_days.values())/len(sec_working_days)) if sec_working_days else 0
    summary={
        "version_id":v["id"],"revision":v["revision"],"mode":v["mode"],"status":v["status"],"algorithm":v["algorithm"],
        "academic_term_id":term_id,"academic_year":term_rec.get("academic_year",""),"designation":term_rec.get("designation",""),
        "first_day":f_day,"last_day":l_day,"working_days":avg_wd,"holiday_days":len(holiday_dates),"exam_days":len(exam_dates),
        "sections_count":len(by_section),"subjects_count":len(sub_agg),"nss_count":len(by_subject)-len(sub_agg),
        "faculty_count":len(by_faculty),"total_sessions":tot_sched_cnt,"completed_sessions":tot_comp_cnt,
        "scheduled_hours":round(tot_sch_m/60,2),"required_hours":round(tot_req_m/60,2),"completed_hours":round(tot_cmp_m/60,2),
        "shortage_hours":round(max(0,tot_req_m-tot_sch_m)/60,2),"coverage_percent":round(100*tot_sch_m/tot_req_m,1) if tot_req_m else 100.0,
        "hard_violations":(v.get("metrics") or {}).get("hard_violations",0),
    }
    return {"summary":summary,"by_subject":by_subject,"by_section":by_section,"by_faculty":by_faculty,"by_requirement":by_requirement}


@api.get("/planning/timetable-report")
def get_timetable_report(version_id:str,sem:int|None=None):
    with engine.connect() as c:
        return build_timetable_report(c,version_id,sem)
