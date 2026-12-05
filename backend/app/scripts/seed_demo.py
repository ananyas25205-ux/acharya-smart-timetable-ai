"""Fictional records for a four-week teaching period. Refuses to overwrite data."""
import json
from pathlib import Path
from app.db import CATALOG, ROOT, engine, serialize_writes, rows
from app.records import normalize, save


def dataset(infeasible=False):
    result={k:[] for k in CATALOG}
    term="DEMO-2027"
    def add(key,**values):
        fields=CATALOG[key]["fields"]
        if any(f["name"]=="academic_term_id" for f in fields):
            values.setdefault("academic_term_id",term)
        result[key].append(normalize(key,values))
    add("academic-terms",academic_year="2026–27 · Synthetic",designation="Even",commencement="2027-02-01",first_day="2027-02-01",
        last_day="2027-02-26",end_date="2027-03-05",status="Active")
    for i,name in enumerate(["Mira Vale","Tara North","Ravi Glen","Nila Ray","Ira Brook","Samar West","Dev Lake","Zoya Hale","Arun Moss","Rhea Lane","Omar Pine","Asha Reed"],1):
        add("faculty",faculty_id=f"F{i:02}",faculty_name=name,max_daily_minutes=300,max_weekly_minutes=900)
    for i in range(1,8):
        lab=i>4
        add("rooms",room_id=f"R{i}",room_name=f"Systems lab {i-4}" if lab else f"Classroom {200+i}",
            room_type="Laboratory" if lab else "Classroom",capacity=(8 if infeasible else 64) if lab else 72,
            equipment=["Linux"] if lab else [])
    for i in range(4):
        sem=4 if i<2 else 6
        sec=f"CSE-{sem}{'A' if i%2==0 else 'B'}"
        add("sections",section_id=sec,semester_number=sem,section_name=sec,student_strength=60,preferred_room_id=f"R{i+1}")
        for group in (1,2):
            add("student-groups",group_id=f"{sec}-{group}",section_id=sec,batch_name=f"Batch {group}",batch_strength=30,partition_id=sec)
        for j,name in enumerate((("Algorithms","Database systems","Programming lab") if sem==4 else ("Networks","Distributed systems","Systems lab"))):
            subject=f"CS{sem}0{j+1}"
            typ="Laboratory" if j==2 else "Theory"
            if i%2==0:
                add("subjects",subject_code=subject,subject_name=name,semester_number=sem,subject_type=typ)
            rid=f"{sec}-{subject}"
            duration=120 if j==2 else 60
            count=1 if j==2 else 2
            add("teaching-requirements",requirement_id=rid,section_id=sec,subject_code=subject,session_type=typ,
                sessions_per_week=count,session_duration_minutes=duration,semester_required_minutes=4*duration*count,
                required_room_type="Laboratory" if j==2 else "Classroom",required_equipment=["Linux"] if j==2 else [],
                max_sessions_per_day=1)
            add("faculty-allocations",allocation_id=f"A-{rid}",requirement_id=rid,faculty_id=f"F{(i*2+j)%12+1:02}",assignment_role="Primary")
    for i in range(5):
        add("working-days",rule_id=f"W{i}",weekday=i)
    for i,(start,end) in enumerate([("09:00","10:00"),("10:00","11:00"),("11:00","11:20"),("11:20","12:20"),("12:20","13:20"),("14:00","15:00")]):
        add("period-timings",period_id=f"P{i}",period_name="Break" if i==2 else f"Period {i+1}",start_time=start,end_time=end,teaching_allowed=i!=2)
    add("day-overrides",override_id="SAT-1",date="2027-02-13",is_working_day=True,follows_weekday_pattern=0,affected_section_ids=["ALL"],reason="Synthetic replacement Monday")
    for eid,name,category,day,scope in [
        ("E1","Sample department holiday","Holiday","2027-02-08",{"affected_section_ids":["ALL"]}),
        ("E2","Mock internal assessment","Examination","2027-02-17",{"affected_section_ids":["CSE-4A"],"all_day":False,"start_time":"09:00","end_time":"11:00"}),
        ("E3","Sample systems workshop","College-event","2027-02-19",{"reserved_room_ids":["R5"]}),
        ("E4","Sample faculty leave","Faculty-leave","2027-02-16",{"affected_faculty_ids":["F02"]})]:
        add("calendar/events",event_id=eid,event_name=name,category=category,start_date=day,end_date=day,approval="Approved",**scope)
    add("faculty-availability",availability_id="AV1",faculty_id="F01",weekday=1,start_time="09:00",end_time="11:00",availability_type="UNAVAILABLE")
    return result


if __name__=="__main__":
    data=dataset()
    with engine.begin() as conn:
        serialize_writes(conn)
        if any(rows(conn,CATALOG[k]["table"]) for k in CATALOG):
            raise SystemExit("Seed requires empty academic tables.")
        for key,records in data.items():
            for r in records:
                save(conn,key,r,"add")
    print("Loaded fictional four-section term.")
