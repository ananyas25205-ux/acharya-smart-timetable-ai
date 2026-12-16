"""Integer preference counts for independent scoring and the CP objective."""
from collections import defaultdict
from math import ceil

DEFAULT_WEIGHTS={
    "avoid":20,"preferred_room":10,"repeat_day":25,"preferred_time":20,"lab_time":10,
    "faculty_balance":0,"student_gaps":25,"faculty_gaps":15,"student_balance":20,
    "weekly_consistency":30,"disruption":30,"room_changes":0,"recovery_distribution":0,
    "semester_distribution":0,"consecutive_theory":10}
DESCRIPTIONS={
    "avoid":"One assigned faculty avoid interval.",
    "preferred_room":"One session outside its section’s preferred room.",
    "repeat_day":"One additional meeting of a requirement on the same date.",
    "preferred_time":"One faculty assignment outside its applicable preferred intervals.",
    "lab_time":"One laboratory assignment outside the team’s preferred intervals.",
    "faculty_balance":"One teaching minute above an entered preferred daily load.",
    "student_gaps":"One empty instructional start between occupied starts for a student group.",
    "faculty_gaps":"One empty instructional start between occupied starts for a faculty member.",
    "student_balance":"One section session above its average daily quota, rounded up.",
    "weekly_consistency":"One session differing from the weekly weekday, time, room or team.",
    "disruption":"One session placed outside the previous timetable’s assignments.",
    "room_changes":"One additional distinct room used by a section on one day.",
    "recovery_distribution":"One additional off-template session on a section day.",
    "semester_distribution":"One occurrence over the evenly distributed weekly quota.",
    "consecutive_theory":"One overlapping run of four consecutive occupied theory slots."}


def extra_counts(p,items,model=None):
    weights=p.data["weights"]
    optional=("faculty_balance","student_gaps","faculty_gaps","student_balance","room_changes",
              "recovery_distribution","semester_distribution","consecutive_theory")
    enabled={k for k in optional if weights.get(k,0)}
    if not enabled:
        return {}
    groups=defaultdict(lambda:defaultdict(list))
    result=defaultdict(int)
    def positive(expr, ub=10**6):
        if model is None or isinstance(expr,int):
            return max(0,expr)
        v=model.new_bool_var("") if ub==1 else model.new_int_var(0,ub,"")
        model.add(v>=expr)
        return v
    def present(xs):
        if not xs:
            return 0
        if model is None:
            return int(any(xs))
        if len(xs)==1:
            return xs[0]
        v=model.new_bool_var("")
        model.add_max_equality(v,xs)
        return v
    def combine_or(a,b):
        if (isinstance(a,int) and a==1) or (isinstance(b,int) and b==1):
            return 1
        if isinstance(a,int) and a==0:
            return b
        if isinstance(b,int) and b==0:
            return a
        if model is None:
            return int(bool(a or b))
        v=model.new_bool_var("")
        model.add(v>=a)
        model.add(v>=b)
        model.add(v<=a+b)
        return v
    for c,x in items:
        req=p.reqs[c.req]
        sec=req["section_id"]
        if "faculty_balance" in enabled:
            for f in c.team:
                groups["faculty_balance"][f,c.day].append((c.end-c.start)*x)
        if "student_balance" in enabled:
            groups["student_balance"][sec,c.day].append(x)
        if "room_changes" in enabled:
            groups["rooms"][sec,c.day,c.room].append(x)
        if "semester_distribution" in enabled:
            groups["semester_distribution"][c.req,c.week].append(x)
        if "recovery_distribution" in enabled and p.preferences.get(c.req):
            if p.is_off_template(c):
                groups["recovery_distribution"][sec,c.day].append(x)
        if enabled.intersection(("student_gaps","faculty_gaps","consecutive_theory")):
            for start in p.teaching_starts:
                if not c.start<=start<c.end:
                    continue
                for f in c.team:
                    if "faculty_gaps" in enabled:
                        groups["faculty_gaps"][f,c.day,start].append(x)
                students=[k for k in c.resources if k.startswith(("group:","section:"))]
                for group in students:
                    if "student_gaps" in enabled:
                        groups["student_gaps"][group,c.day,start].append(x)
                    if "consecutive_theory" in enabled and req["session_type"]=="Theory":
                        groups["consecutive_theory"][group,c.day,start].append(x)
    for (f,_),values in groups["faculty_balance"].items():
        pref=p.faculty[f]["preferred_daily_minutes"]
        if pref:
            result["faculty_balance"]+=positive(sum(values)-pref)
    for (sec,_),values in groups["student_balance"].items():
        result["student_balance"]+=positive(sum(values)-p.section_quota[sec])
    for (rid,_),values in groups["semester_distribution"].items():
        result["semester_distribution"]+=positive(sum(values)-p.week_quota[rid])
    for values in groups["recovery_distribution"].values():
        result["recovery_distribution"]+=positive(sum(values)-1)
    rooms=defaultdict(list)
    for (sec,day,room),values in groups["rooms"].items():
        rooms[sec,day].append(present(values))
    for values in rooms.values():
        result["room_changes"]+=positive(sum(values)-1)
    for metric in ("student_gaps","faculty_gaps","consecutive_theory"):
        by_day=defaultdict(dict)
        for (resource,day,start),values in groups[metric].items():
            by_day[resource,day][start]=present(values) if model is None else sum(values)
        for slots in by_day.values():
            occupancy=[slots.get(t,0) for t in p.teaching_starts]
            if metric=="consecutive_theory":
                for i in range(len(occupancy)-3):
                    run=p.teaching_starts[i:i+4]
                    if all((a,b) in p.contiguous for a,b in zip(run,run[1:])):
                        result[metric]+=positive(sum(occupancy[i:i+4])-3, ub=1)
            else:
                n=len(occupancy)
                if n<3:
                    continue
                before=[0]*n
                after=[0]*n
                for i in range(1,n):
                    before[i]=combine_or(before[i-1],occupancy[i-1])
                for i in range(n-2,-1,-1):
                    after[i]=combine_or(after[i+1],occupancy[i+1])
                for i in range(1,n-1):
                    if not (isinstance(before[i],int) and before[i]==0) and not (isinstance(after[i],int) and after[i]==0) and not (isinstance(occupancy[i],int) and occupancy[i]==1):
                        result[metric]+=positive(before[i]+after[i]-occupancy[i]-1, ub=1)
    return dict(result)
