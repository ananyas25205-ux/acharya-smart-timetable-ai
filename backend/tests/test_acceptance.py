from datetime import date,timedelta
from collections import Counter
import pytest
from app.db import DEFAULTS
from app.scripts.seed_demo import dataset
from app.problem import Problem,validate,session_key
from app.solvers import run,cp_sat
from app.manual_import import workbook,decode
from app.records import normalize


def sample():
    return dataset()|{"weights":DEFAULTS["weights"]}


def test_known_assignment_import_and_protection():
    data=sample()
    rows,m=run(data,"weekly","Genetic",1,31)
    assert m["valid"]
    imported=decode(workbook(rows))
    assert validate(Problem(data,"weekly"),imported)["valid"]
    s=rows[0]
    data["fixed-sessions"]=[{"fixed_id":"FIX01","academic_term_id":"DEMO-2027","requirement_id":s["requirement_id"],
        "room_id":s["room_id"],"mode":"Weekly","weekday":date.fromisoformat(s["day"]).weekday(),"specific_date":None,
        "start_time":f"{s['start_min']//60:02}:{s['start_min']%60:02}","faculty_ids":s["faculty_ids"]}]
    p=Problem(data,"weekly")
    assert len(p.pinned)==1
    result,m=run(data,"weekly","Memetic",1,31)
    assert m["valid"] and any(session_key(x)==session_key(s) and x["locked"] for x in result)


def test_recovery_moves_only_affected_sessions():
    data=sample()
    before,m=run(data,"semester","Genetic",1,23)
    assert m["valid"]
    affected=before[0]
    faculty=affected["faculty_ids"][0]
    day=affected["day"]
    data["calendar/events"].append(normalize("calendar/events",dict(academic_term_id="DEMO-2027",event_id="NEWLEAVE",event_name="Synthetic leave",
        category="Faculty-leave",start_date=day,end_date=day,affected_faculty_ids=[faculty],approval="Approved")))
    expected={s["session_id"] for s in before if faculty in s["faculty_ids"] and s["day"]==day}
    after,m=run(data,"semester","Genetic",2,23,reference=before)
    assert m["valid"]
    assert not any(s["day"]==day and faculty in s["faculty_ids"] for s in after)
    assert {c["session"] for c in m["changes"]}==expected
    assert {c["session_id"]:session_key(c) for c in before if c["session_id"] not in expected}=={
        c["session_id"]:session_key(c) for c in after if c["session_id"] not in expected}
    assert Problem(data,"semester",[affected|{"locked":True}]).errors


def test_weights_and_min_days():
    data=sample()
    data["weights"]={k:1 for k in DEFAULTS["weights"]}
    r=data["teaching-requirements"][0]
    r["min_teaching_days"]=2
    p=Problem(data,"weekly")
    rows,m=run(data,"weekly","Genetic",1,18)
    assert m["valid"]
    assert len({s["day"] for s in rows if s["requirement_id"]==r["requirement_id"]})>=2
    result=validate(p,rows)
    assert sum(result["penalty_breakdown"].values())==m["soft_penalty"]
    assert m["convergence"][-1]["penalty"]==m["soft_penalty"]


def test_native_timeout_is_not_infeasibility():
    _,status,_=cp_sat(Problem(sample(),"semester"),0.000001,1)
    assert status=="UNKNOWN"


def test_required_team_and_equipment():
    data=sample()
    r=data["teaching-requirements"][0]
    data["faculty-allocations"].append(normalize("faculty-allocations",dict(allocation_id="TEAM",requirement_id=r["requirement_id"],faculty_id="F12",assignment_role="Team")))
    assert all("F12" in c.team and len(c.team)==2 for c in Problem(data,"weekly").domains[r["requirement_id"]])
    r["required_equipment"]=["Unavailable equipment"]
    assert not Problem(data,"weekly").domains[r["requirement_id"]]
