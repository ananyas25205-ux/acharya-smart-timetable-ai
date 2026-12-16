"""One field contract for forms, spreadsheets and database writes."""
import re
from datetime import date, datetime, time
from sqlalchemy import select
from app.db import CATALOG, tables, plain


def parse_field(field, value):
    kind = field["type"]
    name = field["name"]
    if value is None or value == "":
        if "default" in field:
            return field["default"]
        if field.get("optional"):
            return None
        raise ValueError(f"{name} is required.")
    if kind in ("positive", "nonnegative", "weekday"):
        if isinstance(value, bool) or not re.fullmatch(r"-?\d+",str(value)):
            raise ValueError(f"{name} requires a whole number.")
        n = int(value)
        if not (int(kind=="positive") <= n <= (6 if kind=="weekday" else 1000000)):
            raise ValueError(f"{name} is out of range.")
        return n
    if kind=="bool":
        v=str(value).strip().lower()
        if v not in ("true","false","1","0","yes","no","y","n"):
            raise ValueError(f"{name} requires Yes or No.")
        return v in ("true","1","yes","y")
    if kind=="list":
        items = value if isinstance(value,list) else str(value).split(";")
        items = list(dict.fromkeys(str(v).strip() for v in items if str(v).strip()))
        if len(items)>256 or any(len(v)>80 for v in items):
            raise ValueError(f"{name} contains too many or oversized values.")
        return items
    if kind=="date":
        try:
            return date.fromisoformat(str(value.date() if isinstance(value,datetime) else value)).isoformat()
        except ValueError:
            raise ValueError(f"{name} requires YYYY-MM-DD.")
    if kind=="time":
        try:
            t = time.fromisoformat(str(value))
            if t.second or t.microsecond or t.tzinfo:
                raise ValueError
            return t.isoformat(timespec="minutes")
        except ValueError:
            raise ValueError(f"{name} requires HH:MM.")
    value = str(value).strip()
    if not value or len(value)>500:
        raise ValueError(f"{name} needs 1 to 500 characters.")
    if kind in ("id","ref") and not re.fullmatch(r"[\w.-]{1,80}",value):
        raise ValueError(f"{name} must be a stable ID using letters, digits, dots, hyphens or underscores.")
    if kind=="enum" and value not in field["options"]:
        raise ValueError(f"{name} must be one of {', '.join(field['options'])}.")
    if kind=="email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",value):
        raise ValueError(f"{name} requires a valid email address.")
    return value


def normalize(key, raw):
    fields=CATALOG[key]["fields"]
    unknown=set(raw)-{f["name"] for f in fields}
    if unknown:
        raise ValueError("Unknown columns: "+", ".join(sorted(unknown)))
    r={f["name"]:parse_field(f,raw.get(f["name"])) for f in fields}
    for start,end in [("start_date","end_date"),("start_time","end_time"),("effective_start_date","effective_end_date")]:
        if r.get(start) and r.get(end) and (r[start]>r[end] or start=="start_time" and r[start]==r[end]):
            raise ValueError(f"{end} must follow {start}.")
    if key=="academic-terms":
        last=r["last_day"] or r["teaching_cutoff"] or r["end_date"]
        if not r["commencement"]<=r["first_day"]<=last<=r["end_date"]:
            raise ValueError("Instructional dates must fit within the semester.")
        if (date.fromisoformat(r["end_date"])-date.fromisoformat(r["commencement"])).days>730:
            raise ValueError("A semester may span at most two years.")
    if key=="working-days" and r["pattern"]=="Alternate":
        if not r["reference_date"] or date.fromisoformat(r["reference_date"]).weekday()!=r["weekday"]:
            raise ValueError("reference_date must be a working occurrence of this weekday.")
    if key=="teaching-requirements" and r["semester_required_minutes"]%r["session_duration_minutes"]:
        raise ValueError("semester_required_minutes must be a multiple of session_duration_minutes.")
    if key=="calendar/events":
        if not any(r.get(c) for c in ("affected_section_ids","reserved_room_ids","affected_faculty_ids")):
            raise ValueError("Select at least one affected resource. Use ALL explicitly for all sections.")
        if not r["all_day"] and not (r["start_time"] and r["end_time"]):
            raise ValueError("Partial-day events require both times.")
    if key=="faculty-availability":
        if (r["start_time"] is None)!=(r["end_time"] is None):
            raise ValueError("Provide both start and end times, or leave both blank for a full day off.")
        if r["start_time"] is None and r["end_time"] is None:
            r["start_time"]="00:00"
            r["end_time"]="23:59"
        if r["specific_date"] is None and r["weekday"] is None and not (r["effective_start_date"] and r["effective_end_date"]):
            raise ValueError("Select a weekday, a specific date, or both leave start and end dates.")
    return r


def get_record(conn,key,pk):
    s=CATALOG[key]
    t=tables()[s["table"]]
    row=conn.execute(select(t).where(t.c[s["pk"]]==pk)).mappings().first()
    return plain(dict(row)) if row else None


def is_qualified_for(faculty_row,requirement_row):
    qualified=faculty_row.get("qualified_subjects") or []
    if not qualified:
        return True
    code=requirement_row["subject_code"]
    stype=requirement_row.get("session_type") or "Theory"
    return code in qualified or f"{code}:{stype}" in qualified


def target_semesters(data,sem=None):
    if sem and 1<=int(sem)<=8:
        return {int(sem)}
    sec_sems={s.get("semester_number") for s in data.get("sections",[]) if s.get("status","Active")=="Active" and s.get("semester_number")}
    if sec_sems:
        return sec_sems
    term=(data.get("academic-terms") or [{}])[0]
    m=re.search(r"(?:^|[^0-9])([1-8])\s*SEM",term.get("academic_term_id",""),re.IGNORECASE)
    if m:
        return {int(m.group(1))}
    parity=1 if term.get("designation")=="Odd" else 0
    return {n for n in range(1,9) if n%2==parity}


def faculty_matches_sem(fac,sem_codes,active_fids=()):
    if fac["faculty_id"] in active_fids:
        return True
    return any(str(q).split(":")[0] in sem_codes for q in (fac.get("qualified_subjects") or []))


def save(conn,key,raw,mode="upsert"):
    r=normalize(key,raw)
    spec=CATALOG[key]
    t=tables()[spec["table"]]
    pk=spec["pk"]
    old=get_record(conn,key,r[pk])
    if mode=="add" and old or mode=="update" and not old:
        raise ValueError(f"{pk}: record {'already exists' if old else 'does not exist'}.")
    for field in spec["fields"]:
        name=field["name"]
        if field.get("ref") and r[name] and not get_record(conn,field["ref"],r[name]):
            raise ValueError(f"{name}: unknown ID {r[name]}.")
    for name,resource in [("affected_section_ids","sections"),("affected_faculty_ids","faculty"),("reserved_room_ids","rooms")]:
        for rid in r.get(name) or []:
            if rid=="ALL" and name=="affected_section_ids" and len(r[name])==1:
                continue
            target=get_record(conn,resource,rid)
            if not target or target.get("academic_term_id",r.get("academic_term_id"))!=r.get("academic_term_id"):
                raise ValueError(f"{name}: invalid reference {rid}.")
    if key in ("student-groups","teaching-requirements"):
        sec=get_record(conn,"sections",r["section_id"])
        if key=="student-groups" and r["batch_strength"]>sec["student_strength"]:
            raise ValueError("batch_strength exceeds section strength.")
        if key=="teaching-requirements":
            if sec["academic_term_id"]!=r["academic_term_id"] or get_record(conn,"subjects",r["subject_code"])["semester_number"]!=sec["semester_number"]:
                raise ValueError("Section, subject and requirement must belong to the applicable semester.")
            if r["student_group_id"] and get_record(conn,"student-groups",r["student_group_id"])["section_id"]!=sec["section_id"]:
                raise ValueError("student_group_id belongs to another section.")
    if key=="fixed-sessions":
        requirement=get_record(conn,"teaching-requirements",r["requirement_id"])
        if requirement["academic_term_id"]!=r["academic_term_id"] or not r["faculty_ids"]:
            raise ValueError("Provide a requirement in this term and the assigned teaching team.")
        if not all(get_record(conn,"faculty",f) for f in r["faculty_ids"]):
            raise ValueError("faculty_ids contains an unknown reference.")
        if (r["mode"]=="Dated")!=(r["specific_date"] is not None) or (r["mode"]=="Weekly")!=(r["weekday"] is not None):
            raise ValueError("Choose an actual date for Dated or a weekday for Weekly.")
    if key=="period-timings":
        overlap=select(t.c.period_id).where(t.c.period_id!=r[pk],t.c.academic_term_id==r["academic_term_id"],
            t.c.timing_template_id==r["timing_template_id"],t.c.start_time<time.fromisoformat(r["end_time"]),t.c.end_time>time.fromisoformat(r["start_time"]))
        if conn.scalar(overlap):
            raise ValueError("Period overlaps another interval in the timing template.")
    if key=="faculty-allocations":
        fac=get_record(conn,"faculty",r["faculty_id"])
        req=get_record(conn,"teaching-requirements",r["requirement_id"])
        if r.get("status","Active")=="Active" and not is_qualified_for(fac,req):
            qualified=fac.get("qualified_subjects") or []
            raise ValueError(f"{fac['faculty_name']} only handles {', '.join(qualified)} and cannot be assigned to {req['subject_code']} ({req['session_type']}).")
    if key=="academic-terms" and r["status"]=="Active":
        conn.execute(t.update().where(t.c.status=="Active",t.c[pk]!=r[pk]).values(status="Draft"))
    if old:
        from sqlalchemy import func
        changes=r|({"updated_at":func.now()} if key=="calendar/events" else {})
        conn.execute(t.update().where(t.c[pk]==r[pk]).values(**changes))
    else:
        conn.execute(t.insert().values(**r))
    return r


def rename_faculty_id(conn,old_id,raw):
    r=normalize("faculty",raw)
    new_id=r["faculty_id"]
    if new_id==old_id:
        return save(conn,"faculty",r,"update")
    if get_record(conn,"faculty",new_id):
        raise ValueError(f"faculty_id: record {new_id} already exists.")
    ft=tables()["faculty"]
    conn.execute(ft.insert().values(**r))
    for tbl_name,col in [("sections","class_incharge_id"),("faculty_allocations","faculty_id"),("faculty_availability","faculty_id"),("users","faculty_id")]:
        tbl=tables()[tbl_name]
        conn.execute(tbl.update().where(tbl.c[col]==old_id).values(**{col:new_id}))
    for tbl_name,col in [("fixed_sessions","faculty_ids"),("calendar_events","affected_faculty_ids"),("teaching_sessions","faculty_ids")]:
        tbl=tables()[tbl_name]
        for row in conn.execute(select(tbl)).mappings():
            vals=row[col]
            if isinstance(vals,list) and old_id in vals:
                updated=[new_id if v==old_id else v for v in vals]
                if tbl_name=="teaching_sessions":
                    conn.execute(tbl.update().where(tbl.c.version_id==row["version_id"],tbl.c.session_id==row["session_id"]).values(**{col:updated}))
                else:
                    pk_col=tbl_name=="fixed_sessions" and "fixed_id" or "event_id"
                    conn.execute(tbl.update().where(tbl.c[pk_col]==row[pk_col]).values(**{col:updated}))
    conn.execute(ft.delete().where(ft.c.faculty_id==old_id))
    return r
