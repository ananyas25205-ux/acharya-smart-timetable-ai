from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from math import ceil
from app.penalties import extra_counts, DEFAULT_WEIGHTS

from app.calendar_engine import Calendar, intersects, minute


@dataclass(frozen=True,slots=True)
class Choice:
    req:str
    day:str
    start:int
    end:int
    room:str
    team:tuple
    resources:tuple
    cost:int
    week:str
    penalties:tuple=()

    def key(self):
        return self.req,self.day,self.start,self.end,self.room,self.team

    def session(self,number):
        return dict(requirement_id=self.req,session_id=f"{self.req}.{number}",day=self.day,start_min=self.start,
                    end_min=self.end,room_id=self.room,faculty_ids=list(self.team),locked=False,completed=False,recovery=False)


def session_key(s):
    return s["requirement_id"],s["day"],s["start_min"],s["end_min"],s["room_id"],tuple(sorted(s["faculty_ids"]))


class Problem:
    def __init__(self,data,mode="semester",pinned=(),preferences=None,reference=()):
        self.data=data|{"weights":DEFAULT_WEIGHTS|data["weights"]}
        self.reference_keys={session_key(s) for s in reference}
        self.reference_requirements={s["requirement_id"] for s in reference}
        self.mode=mode
        self.include_rooms=bool(data.get("solver",{}).get("include_rooms_in_generation",True))
        self.enforce_semester_hours=bool(data.get("solver",{}).get("enforce_semester_hours",True)) if mode=="adjusted" else True
        self.calendar=Calendar(data,mode=="weekly")
        self.faculty={r["faculty_id"]:r for r in data["faculty"]}
        self.sections={r["section_id"]:r for r in data["sections"]}
        self.groups={r["group_id"]:r for r in data["student-groups"]}
        nss_codes={r["subject_code"] for r in data["subjects"] if r.get("subject_type")=="NSS"}
        self.subjects={r["subject_code"] for r in data["subjects"]}
        self.reqs={r["requirement_id"]:r for r in data["teaching-requirements"] if r["subject_code"] not in nss_codes}
        self.target={}
        self.domains={}
        self.lookup={}
        unique_pins={s["session_id"]:s for s in pinned}
        self.pinned=list(unique_pins.values())
        self.preferences=preferences or {}
        self.errors=[f"Conflicting lock for {s['session_id']}." for s in pinned if session_key(s)!=session_key(unique_pins[s["session_id"]])]
        known={s["session_id"]:s for s in self.pinned}
        for fixed in data.get("fixed-sessions",[]):
            rid=fixed["requirement_id"]
            if rid not in self.reqs:
                self.errors.append(f"Fixed session {fixed['fixed_id']} refers to an inactive requirement.")
                continue
            found=False
            for day in self.calendar.days():
                if fixed["mode"]=="Dated":
                    if mode=="weekly" or fixed["specific_date"]!=day.isoformat():
                        continue
                elif self.calendar.pattern(day,self.reqs[rid]["section_id"])[1]!=fixed["weekday"]:
                    continue
                found=True
                sid="fixed."+fixed["fixed_id"]+"."+day.isoformat()
                start=minute(fixed["start_time"])
                fixed_row=dict(session_id=sid,requirement_id=rid,room_id=fixed["room_id"],day=day.isoformat(),start_min=start,
                    end_min=start+self.reqs[rid]["session_duration_minutes"],faculty_ids=sorted(fixed["faculty_ids"]),locked=True,completed=False,recovery=False)
                if sid not in known:
                    self.pinned.append(fixed_row)
                    known[sid]=fixed_row
                elif session_key(known[sid])!=session_key(fixed_row):
                    self.errors.append(f"Published and configured locks disagree for {sid}.")
            if not found and fixed["mode"]=="Dated" and mode!="weekly":
                self.errors.append(f"Fixed date {fixed['specific_date']} is outside the instructional range.")
        self.teaching_starts=sorted({a for periods in self.calendar.periods.values() for a,b in periods})
        self.contiguous={(a,b) for periods in self.calendar.periods.values() for a,b in periods}
        self.section_quota={}
        self.week_quota={}
        if not self.sections:
            self.errors.append("Add active sections to this term.")
        for sec in self.sections:
            if not any(r["section_id"]==sec for r in self.reqs.values()):
                self.errors.append(f"{sec} has no teaching requirements.")
        for rid,r in self.reqs.items():
            self.target[rid]=r["sessions_per_week"] if mode=="weekly" else r["semester_required_minutes"]//r["session_duration_minutes"]
            self.domains[rid]=list(self.choices(r))
            required_starts=r["sessions_per_week"] if not self.enforce_semester_hours else self.target[rid]
            if len({(c.day,c.start) for c in self.domains[rid]})<required_starts:
                self.errors.append(f"{rid} needs {required_starts} sessions and has insufficient eligible starts. Check faculty, room, calendar and duration.")
            self.lookup.update({c.key():c for c in self.domains[rid]})
            if self.enforce_semester_hours and sum(1 for s in self.pinned if s["requirement_id"]==rid)>self.target[rid]:
                self.errors.append(f"{rid}: protected sessions exceed required coverage.")
        for sec in self.sections:
            eligible_days={c.day for rid,cs in self.domains.items() if self.reqs[rid]["section_id"]==sec for c in cs}
            demand=sum(self.target[rid] for rid in self.target if self.reqs[rid]["section_id"]==sec)
            self.section_quota[sec]=ceil(demand/max(1,len(eligible_days)))
        for rid,cs in self.domains.items():
            self.week_quota[rid]=ceil(self.target[rid]/max(1,len({c.week for c in cs})))
        for rid,r in self.reqs.items():
            minimum=r.get("min_teaching_days") or 0
            if minimum>min(self.target[rid],len({c.day for c in self.domains[rid]})):
                self.errors.append(f"{rid} cannot meet its minimum number of teaching days.")
        occupied=Occupancy(self)
        for pin in self.pinned:
            choice=self.lookup.get(session_key(pin))
            if choice and not occupied.fits(choice):
                self.errors.append(f"Protected session {pin['session_id']} conflicts with another lock or workload bound.")
            if choice:
                occupied.add(choice)
        for p in self.pinned:
            if session_key(p) not in self.lookup:
                self.errors.append(f"Locked or completed session {p['session_id']} is no longer eligible.")

    def is_off_template(self,c):
        section=self.reqs[c.req]["section_id"]
        weekday=self.calendar.pattern(date.fromisoformat(c.day),section)[1]
        return (weekday,c.start,c.room,c.team) not in self.preferences.get(c.req,set())

    def group_keys(self,r):
        section=r["section_id"]
        gid=r["student_group_id"]
        groups=[g for g in self.groups.values() if g["section_id"]==section]
        if not groups:
            return ["section:"+section]
        keys={"group:"+g["group_id"] for g in groups if not gid or g["group_id"]==gid}
        explicit={frozenset((p["group_id"],p["conflicted_group_id"])) for p in self.data["group-conflicts"]}
        for a,b in combinations(groups,2):
            pair=frozenset((a["group_id"],b["group_id"]))
            if gid and gid not in pair:
                continue
            if pair in explicit or a["partition_id"]!=b["partition_id"] or "Elective" in (a["group_type"],b["group_type"]):
                keys.add("overlap:"+"/".join(sorted(pair)))
        return sorted(keys)

    def choices(self,r):
        sec=self.sections.get(r["section_id"])
        if not sec or r["subject_code"] not in self.subjects:
            return
        gid=r["student_group_id"]
        if gid and (gid not in self.groups or self.groups[gid]["section_id"]!=r["section_id"]):
            return
        size=self.groups[gid]["batch_strength"] if gid else sec["student_strength"]
        if self.include_rooms:
            rooms=[room for room in self.data["rooms"] if room["capacity"]>=size and room["room_type"]==r["required_room_type"]
                   and set(r["required_equipment"] or []).issubset(room["equipment"] or [])]
        else:
            all_rooms=self.data["rooms"]
            pref_room=next((rm for rm in all_rooms if rm["room_id"]==sec.get("preferred_room_id")),None)
            typed_room=next((rm for rm in all_rooms if rm["room_type"]==r["required_room_type"]),None)
            chosen_room=pref_room or typed_room or (all_rooms[0] if all_rooms else None)
            rooms=[chosen_room] if chosen_room else []
        allocation=[a for a in self.data["faculty-allocations"] if a["requirement_id"]==r["requirement_id"]]
        group_keys=self.group_keys(r)
        w=self.data["weights"]
        for d in self.calendar.days():
            day=d.isoformat()
            alloc=[a for a in allocation if self.mode=="weekly" or
                   (not a["effective_start_date"] or a["effective_start_date"]<=day) and (not a["effective_end_date"] or day<=a["effective_end_date"])]
            if r["session_type"]=="Laboratory":
                team={a["faculty_id"] for a in alloc if a["assignment_role"] in ("Team","Primary")}
                options=[{a["faculty_id"]} for a in alloc if a["assignment_role"] not in ("Team","Primary")] or ([set()] if team else [])
            else:
                team={a["faculty_id"] for a in alloc if a["assignment_role"]=="Team"}
                options=[{a["faculty_id"]} for a in alloc if a["assignment_role"]!="Team"] or ([set()] if team else [])
            for start,end in self.calendar.blocks(d,r["section_id"],r["session_duration_minutes"]):
                for option in options:
                    people=tuple(sorted(team|option))
                    if not set(people).issubset(self.faculty):
                        continue
                    rules=[rule for person in people for rule in self.calendar.faculty_rules(person,d,start,end)]
                    if "UNAVAILABLE" in rules:
                        continue
                    for room in rooms:
                        room_id=room["room_id"]
                        if self.calendar.event_blocks(day,start,end,r["section_id"],people,room_id if self.include_rooms else ""):
                            continue
                        units={"avoid":rules.count("AVOID")}
                        prefer=sum(1 for f in people if self.calendar.has_preference(f,d) and "PREFERRED" not in self.calendar.faculty_rules(f,d,start,end))
                        units["preferred_time"]=prefer
                        units["lab_time"]=int(bool(prefer) and r["session_type"]=="Laboratory")
                        if self.include_rooms and sec["preferred_room_id"] and room_id!=sec["preferred_room_id"]:
                            units["preferred_room"]=1
                        pref=self.preferences.get(r["requirement_id"])
                        if pref and (self.calendar.pattern(d,r["section_id"])[1],start,room_id,people) not in pref:
                            units["weekly_consistency"]=1
                        if r["requirement_id"] in self.reference_requirements and (r["requirement_id"],day,start,end,room_id,people) not in self.reference_keys:
                            units["disruption"]=1
                        cost=sum(w[k]*n for k,n in units.items())
                        room_keys=(["room:"+room_id] if self.include_rooms else [])
                        resources=tuple(group_keys+room_keys+["faculty:"+p for p in people])
                        yield Choice(r["requirement_id"],day,start,end,room_id,people,resources,cost,d.strftime("%G-%V"),tuple((k,n) for k,n in units.items() if n))

    def limits(self,c):
        r=self.reqs[c.req]
        if r["daily_limit_mandatory"] and r["max_sessions_per_day"]:
            yield ("requirement",c.req,c.day),1,r["max_sessions_per_day"]
        for f in c.team:
            person=self.faculty[f]
            for key,field in [(c.day,"max_daily_minutes"),(c.week,"max_weekly_minutes")]:
                if person[field]:
                    yield (field,f,key),c.end-c.start,person[field]


class Occupancy:
    def __init__(self,problem):
        self.problem=problem
        self.usage=defaultdict(list)
        self.loads=Counter()
        self.days=Counter()

    def fits(self,c):
        return not any(intersects(c.start,c.end,a,b) for resource in c.resources for a,b in self.usage[(resource,c.day)]) and all(
            self.loads[key]+units<=bound for key,units,bound in self.problem.limits(c))

    def add(self,c):
        for resource in c.resources:
            self.usage[(resource,c.day)].append((c.start,c.end))
        for key,units,_ in self.problem.limits(c):
            self.loads[key]+=units
        self.days[(c.req,c.day)]+=1


def validate(problem,sessions,complete=True):
    errors=list(problem.errors) if complete else []
    buckets=defaultdict(list)
    loads=Counter()
    counts=Counter()
    day_counts=Counter()
    penalty=0
    units=Counter()
    chosen=[]
    ids=set()
    for s in sessions:
        sid=s["session_id"]
        if sid in ids:
            errors.append(f"Duplicate session ID {sid}.")
        ids.add(sid)
        c=problem.lookup.get(session_key(s))
        if not c:
            errors.append(f"{sid}: ineligible time, section, faculty or room.")
            continue
        chosen.append((c,1))
        units.update(dict(c.penalties))
        counts[c.req]+=1
        penalty+=c.cost
        day_counts[c.req,c.day]+=1
        for resource in c.resources:
            buckets[c.day,resource].append((c.start,c.end,sid))
        for key,load_units,limit in problem.limits(c):
            loads[key]+=load_units
            if loads[key]>limit:
                errors.append(f"{sid}: {key} exceeds {limit}.")
    for (day,resource),intervals in buckets.items():
        latest=-1
        for a,b,sid in sorted(intervals):
            if a<latest:
                errors.append(f"{sid}: {resource} overlaps on {day}.")
            latest=max(b,latest)
    missing={}
    for rid,required in problem.target.items():
        if complete and len({d for (r,d),n in day_counts.items() if r==rid and n})<(problem.reqs[rid].get("min_teaching_days") or 0):
            errors.append(f"{rid}: minimum teaching days are unmet.")
        diff=required-counts[rid]
        missing[rid]=max(diff,0)*problem.reqs[rid]["session_duration_minutes"]
        if problem.enforce_semester_hours:
            if diff<0 or complete and diff>0:
                errors.append(f"{rid}: scheduled {counts[rid]} of {required} sessions.")
        elif complete and counts[rid]==0 and problem.domains[rid]:
            errors.append(f"{rid}: no sessions scheduled.")
    by_id={s["session_id"]:session_key(s) for s in sessions}
    for p in problem.pinned:
        if by_id.get(p["session_id"])!=session_key(p):
            errors.append(f"Protected session {p['session_id']} changed.")
    units["repeat_day"]=sum(max(n-1,0) for n in day_counts.values())
    units.update(extra_counts(problem,chosen))
    breakdown={k:n*problem.data["weights"].get(k,0) for k,n in units.items()}
    penalty=sum(breakdown.values())
    return {"valid":not errors,"errors":errors,"hard_violations":len(errors),"soft_penalty":penalty,
            "penalty_breakdown":breakdown,"missing_minutes":missing,"scheduled_sessions":len(sessions),"scheduled_minutes":sum(s["end_min"]-s["start_min"] for s in sessions),
            "required_minutes":sum(problem.target[r]*problem.reqs[r]["session_duration_minutes"] for r in problem.target)}
