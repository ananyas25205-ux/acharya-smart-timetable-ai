from copy import deepcopy
from datetime import date
import pytest
from app.db import DEFAULTS
from app.scripts.seed_demo import dataset
from app.calendar_engine import Calendar,dates
from app.problem import Problem,validate
from app.solvers import run,cp_sat
from app.records import normalize


@pytest.fixture
def data():
    return dataset()|{"weights":DEFAULTS["weights"]}


@pytest.mark.parametrize("algo",["Genetic","Memetic","CP-SAT"])
@pytest.mark.parametrize("mode",["weekly","semester","adjusted"])
def test_required_coverage(data,algo,mode):
    sessions,m=run(data,mode,algo,12 if algo=="CP-SAT" else 2,17)
    assert m["valid"],m
    assert len(sessions)==(20 if mode=="weekly" else 80)
    assert m["scheduled_minutes"]==m["required_minutes"]
    assert validate(Problem(data,mode),sessions)["valid"]
    assert m["seed"]==17


def test_infeasible_capacity(data):
    for room in data["rooms"]:
        room["capacity"]=4
    assert Problem(data).errors
    _,report=run(data,"weekly","CP-SAT",1,0)
    assert not report["valid"]


def test_native_infeasible(data):
    for f in data["faculty"]:
        f["max_daily_minutes"]=1
    _,status,_=cp_sat(Problem(data,"weekly"),2,5)
    assert status=="INFEASIBLE"


def test_duplicate_and_locked(data):
    p=Problem(data,"weekly")
    c=next(iter(p.lookup.values()))
    s=c.session(1)
    errors=validate(p,[s,s|{"session_id":"other"}],False)["errors"]
    assert any("room:" in e for e in errors) and any("faculty:" in e for e in errors) and any("group:" in e for e in errors)
    locked=s|{"locked":True}
    for algo in ("Genetic","Memetic","CP-SAT"):
        result,m=run(data,"weekly",algo,8 if algo=="CP-SAT" else 1,13,[locked])
        assert locked in result and m["valid"]


@pytest.mark.parametrize("field,value",[("end_min",110),("room_id","unknown"),("faculty_ids",["F99"]),("day","2027-03-09")])
def test_illegal_edit(data,field,value):
    p=Problem(data)
    c=next(iter(p.lookup.values()))
    assert not validate(p,[c.session(1)|{field:value}],False)["valid"]


def test_calendar(data):
    cal=Calendar(data)
    days=cal.statistics()["CSE-4A"]
    bydate={d["date"]:d for d in days}
    assert bydate["2027-02-08"]["minutes"]==0
    assert bydate["2027-02-13"]["working"]
    assert bydate["2027-02-17"]["minutes"]==180
    assert not bydate["2027-02-07"]["working"]
    assert days[-1]["date"]=="2027-02-26"
    assert date(2028,2,29) in dates("2028-02-28","2028-03-01")
    data["calendar/events"].extend(deepcopy(data["calendar/events"]))
    assert Calendar(data).statistics()["CSE-4A"]==days


def test_availability_and_labs(data):
    p=Problem(data)
    for c in p.lookup.values():
        assert not (c.day=="2027-02-16" and "F02" in c.team)
        if "F01" in c.team and date.fromisoformat(c.day).weekday()==1:
            assert c.start>=660
        if p.reqs[c.req]["session_type"]=="Laboratory":
            assert c.end-c.start==120 and c.start in (540,680)
    # College-event (E3 on 2027-02-19) must not block classes; Holiday (2027-02-08) must block.
    assert any(c.day=="2027-02-19" for c in p.lookup.values())
    assert not any(c.day=="2027-02-08" for c in p.lookup.values())


def test_alternate_and_conflicting_overrides(data):
    data["working-days"].append(dict(weekday=5,pattern="Alternate",reference_date="2027-02-06",timing_template_id="Standard"))
    data["day-overrides"]=[]
    cal=Calendar(data)
    assert cal.pattern(date(2027,2,6),"CSE-4A")[0]=="Standard"
    assert cal.pattern(date(2027,2,13),"CSE-4A")[0] is None
    override=dataset()["day-overrides"][0]
    data["day-overrides"]=[override,override]
    with pytest.raises(ValueError,match="conflicting"):
        cal.pattern(date(2027,2,13),"CSE-4A")


def test_disjoint_batches_and_lecture(data):
    p=Problem(data)
    r=next(iter(p.reqs.values()))
    sec=r["section_id"]
    left=r|{"student_group_id":sec+"-1"}
    right=r|{"student_group_id":sec+"-2"}
    assert set(p.group_keys(left)).isdisjoint(p.group_keys(right))
    assert set(p.group_keys(r)).intersection(p.group_keys(right))
    data["group-conflicts"].append({"group_id":sec+"-1","conflicted_group_id":sec+"-2"})
    assert set(p.group_keys(left)).intersection(p.group_keys(right))


def test_partial_event_scope(data):
    cal=Calendar(data)
    assert cal.event_blocks("2027-02-17",540,600,"CSE-4A")
    assert not cal.event_blocks("2027-02-17",660,720,"CSE-4A")
    assert not cal.event_blocks("2027-02-17",540,600,"CSE-4B")


def test_bad_requirements(data):
    row=data["teaching-requirements"][0]
    with pytest.raises(ValueError,match="multiple"):
        normalize("teaching-requirements",row|{"semester_required_minutes":1})


def test_long_week_full_day_leave(data):
    term=data["academic-terms"][0]["academic_term_id"]
    fid="F01"
    leave=normalize("faculty-availability",{
        "availability_id":"LEAVE-WEEK-1",
        "academic_term_id":term,
        "faculty_id":fid,
        "effective_start_date":"2027-02-01",
        "effective_end_date":"2027-02-07",
        "availability_type":"UNAVAILABLE",
        "remarks":"Week-long leave",
    })
    assert leave["start_time"]=="00:00" and leave["end_time"]=="23:59"
    assert leave["weekday"] is None and leave["specific_date"] is None
    data["faculty-availability"].append(leave)
    p=Problem(data,"adjusted")
    leave_choices=[c for cs in p.domains.values() for c in cs if fid in c.team and "2027-02-01"<=c.day<="2027-02-07"]
    other_choices=[c for cs in p.domains.values() for c in cs if fid in c.team and c.day>"2027-02-07"]
    assert leave_choices==[]
    assert len(other_choices)>0


def test_adjusted_weekly_projection_skips_holidays_and_leaves(data):
    from app.solvers import run
    data=data|{"solver":DEFAULTS["solver"]|{"enforce_semester_hours":False}}
    term=data["academic-terms"][0]["academic_term_id"]
    data["calendar/events"].append(normalize("calendar/events",{
        "event_id":"HOL-WEEK",
        "academic_term_id":term,
        "event_name":"College Fest Week",
        "category":"Holiday",
        "start_date":"2027-02-08",
        "end_date":"2027-02-12",
        "all_day":True,
        "affected_section_ids":["ALL"],
        "blocks_regular_classes":True,
        "approval":"Approved",
    }))
    data["faculty-availability"].append(normalize("faculty-availability",{
        "availability_id":"F01-LEAVE",
        "academic_term_id":term,
        "faculty_id":"F01",
        "effective_start_date":"2027-02-15",
        "effective_end_date":"2027-02-19",
        "availability_type":"UNAVAILABLE",
    }))
    sessions,metrics=run(data,"adjusted","CP-SAT",5,42)
    assert metrics["valid"]
    assert metrics["hard_violations"]==0
    assert not any("2027-02-08"<=s["day"]<="2027-02-12" for s in sessions)
    assert not any("F01" in s["faculty_ids"] and "2027-02-15"<=s["day"]<="2027-02-19" for s in sessions)
    assert not any(s["recovery"] for s in sessions)


def test_college_events_ignored_and_remaining_days_classes_scheduled(data):
    from app.solvers import run
    term=data["academic-terms"][0]["academic_term_id"]
    for r in data["teaching-requirements"]:
        r["semester_required_minutes"]=10*r["session_duration_minutes"]
    data["calendar/events"].append(normalize("calendar/events",{
        "event_id":"FEST-IGNORED",
        "academic_term_id":term,
        "event_name":"Annual Fest",
        "category":"College-event",
        "start_date":"2027-02-09",
        "end_date":"2027-02-13",
        "all_day":True,
        "affected_section_ids":["ALL"],
        "blocks_regular_classes":True,
        "approval":"Approved",
    }))
    sessions,metrics=run(data,"adjusted","CP-SAT",8,42)
    assert metrics["valid"],metrics
    assert len(sessions)==len(data["teaching-requirements"])*10
    assert any("2027-02-09"<=s["day"]<="2027-02-13" for s in sessions)
    assert not any(s["day"]=="2027-02-08" for s in sessions)
