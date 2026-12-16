from datetime import date, timedelta


def minute(value):
    h,m=map(int,value[:5].split(":"))
    return h*60+m


def dates(first,last):
    current=date.fromisoformat(first)
    end=date.fromisoformat(last)
    while current<=end:
        yield current
        current+=timedelta(days=1)


def intersects(start,end,other_start,other_end):
    return start<other_end and other_start<end


def covered(ids,resource):
    return resource in (ids or []) or "ALL" in (ids or [])


class Calendar:
    def __init__(self,data,weekly=False):
        self.data=data
        self.term=data["academic-terms"][0]
        self.weekly=weekly
        self.rules={r["weekday"]:r for r in data["working-days"]}
        self.periods={}
        for p in data["period-timings"]:
            if p["teaching_allowed"]:
                self.periods.setdefault(p["timing_template_id"],[]).append((minute(p["start_time"]),minute(p["end_time"])))
        for periods in self.periods.values():
            periods.sort()
        self.events=[e for e in data["calendar/events"] if e["approval"]=="Approved" and e["blocks_regular_classes"] and e["category"] in ("Holiday","Examination","Faculty-leave")]

    def days(self):
        first=date.fromisoformat(self.term["first_day"])
        if self.weekly:
            monday=first-timedelta(days=first.weekday())
            return [monday+timedelta(days=i) for i in range(7)]
        last=self.term["last_day"] or self.term["teaching_cutoff"]
        if not last:
            raise ValueError("Confirm a last instructional day or enter a teaching cutoff.")
        return list(dates(first.isoformat(),last))

    def pattern(self,day,section):
        rule=self.rules.get(day.weekday())
        if not self.weekly:
            overrides=[r for r in self.data["day-overrides"] if r["date"]==day.isoformat() and covered(r["affected_section_ids"],section)]
            if len(overrides)>1:
                raise ValueError(f"Resolve conflicting working-day overrides for {section} on {day}.")
            if overrides:
                r=overrides[0]
                return (r["timing_template_id"],r["follows_weekday_pattern"]) if r["is_working_day"] else (None,None)
            if rule and rule["pattern"]=="Alternate" and (day-date.fromisoformat(rule["reference_date"])).days%14:
                return None,None
        return (rule["timing_template_id"],day.weekday()) if rule else (None,None)

    def blocks(self,day,section,duration):
        template,_=self.pattern(day,section)
        periods=self.periods.get(template,[])
        for i,(start,end) in enumerate(periods):
            j=i+1
            while end-start<duration and j<len(periods) and periods[j][0]==end:
                end=periods[j][1]
                j+=1
            if end-start==duration:
                yield start,end

    def event_blocks(self,day,start,end,section,faculty=(),room=None):
        if self.weekly:
            return False
        for e in self.events:
            if not e["start_date"]<=day<=e["end_date"]:
                continue
            if not e["all_day"] and not intersects(start,end,minute(e["start_time"]),minute(e["end_time"])):
                continue
            if covered(e["affected_section_ids"],section) or room in (e["reserved_room_ids"] or []) or set(faculty).intersection(e["affected_faculty_ids"] or []):
                return True
        return False

    def has_preference(self,person,day):
        for rule in self.data["faculty-availability"]:
            if rule["faculty_id"]!=person or rule["availability_type"]!="PREFERRED":
                continue
            if rule["specific_date"] and (self.weekly or rule["specific_date"]!=day.isoformat()):
                continue
            if self.weekly and (rule["effective_start_date"] or rule["effective_end_date"]) and rule["weekday"] is None:
                continue
            if not self.weekly and (rule["effective_start_date"] and day.isoformat()<rule["effective_start_date"] or rule["effective_end_date"] and day.isoformat()>rule["effective_end_date"]):
                continue
            return True
        return False

    def faculty_rules(self,person,day,start,end):
        for a in self.data["faculty-availability"]:
            if a["faculty_id"]!=person or not intersects(start,end,minute(a["start_time"] or "00:00"),minute(a["end_time"] or "23:59")):
                continue
            if a["specific_date"]:
                if self.weekly or a["specific_date"]!=day.isoformat():
                    continue
            elif a["weekday"] is not None:
                if a["weekday"]!=day.weekday():
                    continue
            elif self.weekly:
                continue
            if not self.weekly and (a["effective_start_date"] and day.isoformat()<a["effective_start_date"] or a["effective_end_date"] and day.isoformat()>a["effective_end_date"]):
                continue
            yield a["availability_type"]

    def statistics(self):
        result={}
        for sec in self.data["sections"]:
            section=sec["section_id"]
            days=[]
            for d in self.days():
                template,_=self.pattern(d,section)
                periods=self.periods.get(template,[])
                available=[(a,b) for a,b in periods if not self.event_blocks(d.isoformat(),a,b,section)]
                days.append({"date":d.isoformat(),"working":bool(template) and (not periods or bool(available)),"periods":len(available),"minutes":sum(b-a for a,b in available)})
            result[section]=days
        return result
