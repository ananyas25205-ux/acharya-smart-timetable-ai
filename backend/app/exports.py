import io
from datetime import date,datetime,time,timedelta,timezone
from collections import Counter,defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo
from icalendar import Calendar,Event
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER,TA_LEFT,TA_RIGHT
from reportlab.lib.pagesizes import A4,landscape
from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Spacer,Paragraph,Image,PageBreak
from reportlab.lib.styles import ParagraphStyle
from xml.sax.saxutils import escape
from openpyxl.utils import get_column_letter
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from app.auth import identity
from app.calendar_engine import Calendar as ScheduleCalendar
from app.db import engine,settings,tables,snapshot
from app.jobs import one,entries
from app.workbooks import pack,style,safe,attachment,MIME

api=APIRouter(dependencies=[Depends(identity)])
DAYS=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]


def clock(minutes):
    return f"{minutes//60:02}:{minutes%60:02}"


def clock12(minutes):
    h=minutes//60
    m=minutes%60
    if h>12:
        h-=12
    return f"{h}:{m:02}"


def fmt_date(iso):
    if not iso:
        return "—"
    d=date.fromisoformat(iso[:10])
    return d.strftime("%d/%m/%Y")


def _minute(val):
    h,m=map(int,val[:5].split(":"))
    return h*60+m


def _iso_week(iso):
    d=date.fromisoformat(iso)
    return (d-timedelta(days=d.weekday())).isoformat()


def _pick_week_sessions(sessions,mode,week=""):
    if mode=="weekly" or not sessions:
        return sessions
    by_week=defaultdict(list)
    for s in sessions:
        by_week[_iso_week(s["day"])].append(s)
    if week and week in by_week:
        return by_week[week]
    # Pick the week with the fullest regular schedule (earliest tie-breaker)
    best_week=max(sorted(by_week),key=lambda w:len(by_week[w]))
    return by_week[best_week]


def _master_week_sessions(v,sessions,req_map,week=""):
    wp=(v.get("metrics") or {}).get("weekly_preferences") or {}
    if not week and v.get("mode")!="weekly" and not v.get("parent_id") and wp:
        built=[]
        seq=0
        base_mon=date(2026,1,5)  # Monday anchor used solely for weekday mapping
        for rid,slots in wp.items():
            req=req_map.get(rid)
            if not req:
                continue
            dur=int(req.get("session_duration_minutes") or 55)
            for wd,start_min,room_id,fids in slots:
                seq+=1
                built.append({
                    "session_id":f"master-{rid}-{seq}",
                    "requirement_id":rid,
                    "day":(base_mon+timedelta(days=int(wd))).isoformat(),
                    "start_min":int(start_min),
                    "end_min":int(start_min)+dur,
                    "room_id":room_id,
                    "faculty_ids":list(fids or []),
                    "locked":False,
                    "completed":False,
                    "recovery":False,
                })
        if built:
            return built
    return _pick_week_sessions(sessions,v["mode"],week)


def _slots_for_pdf(data,sessions):
    periods=[p for p in data.get("period-timings",[]) if p.get("timing_template_id","Standard")=="Standard"]
    if not periods:
        periods=data.get("period-timings",[])
    if periods:
        out=[]
        for p in sorted(periods,key=lambda x:x["start_time"]):
            out.append({
                "start":_minute(p["start_time"]),
                "end":_minute(p["end_time"]),
                "name":p["period_name"],
                "teaching":bool(p["teaching_allowed"]),
            })
        return out
    intervals=sorted({(s["start_min"],s["end_min"]) for s in sessions})
    return [{"start":a,"end":b,"name":f"{clock12(a)}-{clock12(b)}","teaching":True} for a,b in intervals]


_COMMON_SHORTS={
    "software engineering":"SE",
    "theory of computation":"TOC",
    "environmental studies":"EVS",
    "research methodology":"RMIPR",
    "web technology":"WEB LAB",
    "mini project":"MINI PROJECT",
    "soft skill":"SOFT SKILL",
    "forum":"FORUM",
}


def _short_subject(sub,session_type=""):
    name=(sub["subject_name"] if sub else "").strip()
    if not name:
        return ""
    lower=name.lower()
    suffix=" (Online)" if "(online)" in lower else " (Offline)" if "(offline)" in lower else ""
    base=name.replace("(Online)","").replace("(Offline)","").replace("(online)","").replace("(offline)","").strip()
    base_lower=base.lower()
    if "(" in base and ")" in base:
        inner=base[base.rfind("(")+1:base.rfind(")")].strip()
        if 2<=len(inner)<=8:
            short=inner.upper()
            if session_type=="Laboratory" and "LAB" not in short:
                short=f"{short} LAB"
            return f"{short}{suffix}"
    for prefix,label in _COMMON_SHORTS.items():
        if prefix in base_lower:
            short=label
            if session_type=="Laboratory" and "LAB" not in short:
                short=f"{short} LAB"
            return f"{short}{suffix}"
    words=[w for w in base.replace("&"," ").split() if len(w)>2 or w.isupper()]
    is_lab="lab" in base_lower or session_type=="Laboratory"
    if len(base)<=14:
        short=base.upper() if len(base)<=8 else base
    elif len(words)>=2:
        core=[w for w in words if w.lower() not in ("lab","laboratory","training","activity")]
        short="".join(w[0].upper() for w in (core[:4] or words[:4]))
    else:
        short=sub["subject_code"]
    if is_lab and "LAB" not in short.upper():
        short=f"{short} LAB"
    return f"{short}{suffix}"


def _schedule_rows(data,term):
    rows=[["Commencement of semester",fmt_date(term.get("commencement") or term.get("first_day"))]]
    exams=[e for e in data.get("calendar/events",[]) if e.get("category")=="Examination" and e.get("approval")=="Approved"]
    for e in sorted(exams,key=lambda x:x["start_date"])[:4]:
        rows.append([e["event_name"],fmt_date(e["start_date"])])
    rows.append(["Last working day",fmt_date(term.get("last_day") or term.get("teaching_cutoff") or term.get("end_date"))])
    return rows


def _build_official_pdf(data,v,sessions,config,section="",faculty="",week=""):
    output=io.BytesIO()
    doc=SimpleDocTemplate(output,pagesize=landscape(A4),leftMargin=24,rightMargin=24,topMargin=20,bottomMargin=32,title="Acharya Smart Timetable AI")
    ink=colors.HexColor("#172B4D")
    blue=colors.HexColor("#003B71")
    muted=colors.HexColor("#475569")
    border_c=colors.HexColor("#1E293B")

    s_title=ParagraphStyle("t",fontName="Helvetica-Bold",fontSize=11.5,leading=14,alignment=TA_CENTER,textColor=ink)
    s_sub=ParagraphStyle("sub",fontName="Helvetica",fontSize=8,leading=10.5,alignment=TA_CENTER,textColor=muted)
    s_dept=ParagraphStyle("dept",fontName="Helvetica-Bold",fontSize=9.5,leading=12,alignment=TA_CENTER,textColor=blue)
    s_class=ParagraphStyle("cls",fontName="Helvetica",fontSize=9,leading=12,alignment=TA_CENTER,textColor=ink)
    s_right=ParagraphStyle("rt",fontName="Helvetica",fontSize=8,leading=11,alignment=TA_RIGHT,textColor=ink)
    s_meta_l=ParagraphStyle("ml",fontName="Helvetica-Bold",fontSize=8.5,leading=11,alignment=TA_LEFT,textColor=ink)
    s_meta_c=ParagraphStyle("mc",fontName="Helvetica-Bold",fontSize=8.5,leading=11,alignment=TA_CENTER,textColor=ink)
    s_meta_r=ParagraphStyle("mr",fontName="Helvetica-Bold",fontSize=8.5,leading=11,alignment=TA_RIGHT,textColor=ink)
    s_cell=ParagraphStyle("cell",fontName="Helvetica",fontSize=7.5,leading=9.5,alignment=TA_CENTER,textColor=ink)
    s_cell_b=ParagraphStyle("cellb",fontName="Helvetica-Bold",fontSize=7.5,leading=9.5,alignment=TA_CENTER,textColor=ink)
    s_tbl=ParagraphStyle("tbl",fontName="Helvetica",fontSize=7.2,leading=9.2,alignment=TA_LEFT,textColor=ink)
    s_tbl_c=ParagraphStyle("tblc",fontName="Helvetica",fontSize=7.2,leading=9.2,alignment=TA_CENTER,textColor=ink)
    s_tbl_h=ParagraphStyle("tblh",fontName="Helvetica-Bold",fontSize=7.4,leading=9.5,alignment=TA_CENTER,textColor=ink)
    s_logo=ParagraphStyle("logo",fontName="Helvetica-Bold",fontSize=13,leading=15,alignment=TA_CENTER,textColor=blue)

    term=data["academic-terms"][0]
    req_map={r["requirement_id"]:r for r in data["teaching-requirements"]}
    sec_map={s["section_id"]:s for s in data["sections"]}
    sub_map={sub["subject_code"]:sub for sub in data["subjects"]}
    fac_map={f["faculty_id"]:f for f in data["faculty"]}
    room_map={r["room_id"]:r for r in data["rooms"]}
    grp_map={g["group_id"]:g for g in data["student-groups"]}
    alloc_by_req=defaultdict(list)
    for a in data["faculty-allocations"]:
        if a.get("status","Active")=="Active":
            alloc_by_req[a["requirement_id"]].append(a)

    week_sessions=_master_week_sessions(v,sessions,req_map,week)
    slots=_slots_for_pdf(data,week_sessions)
    weekdays=sorted({r["weekday"] for r in data.get("working-days",[]) if r["weekday"]<6}) or [0,1,2,3,4]
    for s in week_sessions:
        wd=date.fromisoformat(s["day"]).weekday()
        if wd not in weekdays:
            weekdays.append(wd)
    weekdays=sorted(weekdays)

    logo_png=Path(__file__).resolve().parents[2]/"frontend"/"public"/"branding"/"acharya-logo.png"
    logo_cell=Image(str(logo_png),width=58,height=38,kind="proportional") if logo_png.is_file() else Paragraph("ACHARYA",s_logo)

    sched_rows=_schedule_rows(data,term)
    eff_date=fmt_date(term.get("first_day") or term.get("commencement"))
    doc_ref=f"{config.get('document_code','AIT/IQAC/CTT')}/{term['academic_year']}/V{v['revision']}"
    status_line=f"Approved by: {v['approved_by']}" if v.get("approved_by") else f"Status: {v['status']}"

    def make_header(subtitle_line):
        ht=Table([
            [logo_cell,
             [Paragraph(escape(config["institution"].upper()),s_title),
              Paragraph(escape(config.get("affiliation","")),s_sub),
              Paragraph(escape(config["department"].upper()),s_dept),
              Paragraph(escape(subtitle_line),s_class)],
             [Paragraph(escape(doc_ref),s_right),Paragraph(escape(status_line),s_right),Spacer(1,8),Paragraph(f"<b>With Effect From: {escape(eff_date)}</b>",s_right)]]
        ],colWidths=[88,526,180])
        ht.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),2),("RIGHTPADDING",(0,0),(-1,-1),2)]))
        return ht

    def make_grid(entity_sessions,is_faculty,home_room_id=""):
        # Column widths: total 794pt
        day_col=62
        break_cols=sum(1 for sl in slots if not sl["teaching"])
        teach_cols=max(1,len(slots)-break_cols)
        break_w=38
        teach_w=(794-day_col-break_cols*break_w)/teach_cols
        col_widths=[day_col]+[teach_w if sl["teaching"] else break_w for sl in slots]

        header_row=[Paragraph("<b>Time / Day</b>",s_cell_b)]+[Paragraph(f"<b>{clock12(sl['start'])}-{clock12(sl['end'])}</b>",s_cell_b) for sl in slots]
        grid=[header_row]
        spans=[]

        # Vertical spans for Tea/Lunch break columns
        for ci,sl in enumerate(slots,1):
            if not sl["teaching"] and len(weekdays)>1:
                spans.append(("SPAN",(ci,1),(ci,len(weekdays))))

        for ri,wd in enumerate(weekdays,1):
            day_sess=[s for s in entity_sessions if date.fromisoformat(s["day"]).weekday()==wd]
            row=[Paragraph(f"<b>{DAYS[wd]}</b>",s_cell_b)]
            ci=0
            while ci<len(slots):
                sl=slots[ci]
                col_idx=ci+1
                if not sl["teaching"]:
                    row.append(Paragraph(escape(sl["name"]) if ri==1 else "",s_cell_b))
                    ci+=1
                    continue
                starting=[s for s in day_sess if s["start_min"]==sl["start"]]
                if not starting:
                    # Check if covered by an overlapping session
                    row.append(Paragraph("",s_cell))
                    ci+=1
                    continue
                max_end=max(s["end_min"] for s in starting)
                span_cnt=1
                while ci+span_cnt<len(slots) and slots[ci+span_cnt]["teaching"] and slots[ci+span_cnt]["end"]<=max_end:
                    span_cnt+=1
                lines_txt=[]
                for s in starting:
                    req=req_map.get(s["requirement_id"],{})
                    scode=req.get("subject_code","")
                    sub=sub_map.get(scode)
                    short=_short_subject(sub,req.get("session_type","")) or scode
                    grp=grp_map.get(req.get("student_group_id",""))
                    rm=room_map.get(s["room_id"],{}).get("room_name",s["room_id"])
                    if is_faculty:
                        sec_name=sec_map.get(req.get("section_id",""),{}).get("section_name",req.get("section_id",""))
                        prefix=f"{sec_name} · "
                        if grp:
                            prefix+=f"{grp['batch_name']} "
                        lbl=f"{prefix}{short} ({rm})"
                    else:
                        lbl=f"{grp['batch_name']+' ' if grp else ''}{short}"
                        if s["room_id"] and s["room_id"]!=home_room_id:
                            lbl+=f" ({rm})"
                    if span_cnt>1:
                        lbl=f"&lt;--- {escape(lbl)} ---&gt;"
                    else:
                        lbl=escape(lbl)
                    lines_txt.append(lbl)
                row.append(Paragraph("<br/>".join(lines_txt),s_cell_b if span_cnt>1 else s_cell))
                if span_cnt>1:
                    spans.append(("SPAN",(col_idx,ri),(col_idx+span_cnt-1,ri)))
                    for _ in range(span_cnt-1):
                        row.append("")
                ci+=span_cnt
            grid.append(row)

        gt=Table(grid,colWidths=col_widths,repeatRows=1)
        style_cmds=[
            ("GRID",(0,0),(-1,-1),0.7,border_c),
            ("BOX",(0,0),(-1,-1),1.2,border_c),
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#EAF2FA")),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
            ("ALIGN",(0,0),(-1,-1),"CENTER"),
            ("TOPPADDING",(0,0),(-1,-1),3.5),
            ("BOTTOMPADDING",(0,0),(-1,-1),3.5),
            ("LEFTPADDING",(0,0),(-1,-1),2),
            ("RIGHTPADDING",(0,0),(-1,-1),2),
        ]
        for ci,sl in enumerate(slots,1):
            if not sl["teaching"]:
                style_cmds.append(("BACKGROUND",(ci,1),(ci,len(weekdays)),colors.HexColor("#F8FAFC")))
        style_cmds.extend(spans)
        gt.setStyle(TableStyle(style_cmds))
        return gt

    def make_bottom(left_table):
        sched_data=[[Paragraph("<b>Schedule</b>",s_tbl_h),Paragraph("<b>Date</b>",s_tbl_h)]]+[[Paragraph(escape(k),s_tbl),Paragraph(escape(dt),s_tbl_c)] for k,dt in sched_rows]
        rt=Table(sched_data,colWidths=[116,74],repeatRows=1)
        rt.setStyle(TableStyle([
            ("GRID",(0,0),(-1,-1),0.6,border_c),
            ("BOX",(0,0),(-1,-1),1.0,border_c),
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#EAF2FA")),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
            ("TOPPADDING",(0,0),(-1,-1),2.5),
            ("BOTTOMPADDING",(0,0),(-1,-1),2.5),
        ]))
        wrap=Table([[left_table,"",rt]],colWidths=[594,10,190])
        wrap.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0),("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),0)]))
        return wrap

    story=[]
    if faculty:
        # Teacher timetable PDF (single teacher or all active teachers)
        target_faculty=[f for f in data["faculty"] if f.get("status","Active")=="Active" and (faculty=="ALL" or f["faculty_id"]==faculty)]
        for idx,fac in enumerate(target_faculty):
            if idx>0:
                story.append(PageBreak())
            fid=fac["faculty_id"]
            f_sess=[s for s in week_sessions if fid in s["faculty_ids"]]
            total_hrs=round(sum(s["end_min"]-s["start_min"] for s in f_sess)/60,1)
            story.append(make_header(f"Faculty Timetable for AY {term['academic_year']} ({term['designation']} Semester)"))
            story.append(Spacer(1,4))
            meta=Table([[
                Paragraph(f"Faculty: {escape(fac['faculty_name'])}",s_meta_l),
                Paragraph(f"Designation: {escape(fac.get('designation') or 'Faculty')} · {escape(fac.get('department_code','CSE'))}",s_meta_c),
                Paragraph(f"Weekly Load: {total_hrs} hrs · {escape(fac.get('email') or '—')}",s_meta_r),
            ]],colWidths=[250,274,270])
            meta.setStyle(TableStyle([("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0),("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
            story.append(meta)
            story.append(make_grid(f_sess,is_faculty=True))
            story.append(Spacer(1,8))

            # Subjects & Classes table for this teacher
            by_pair=defaultdict(list)
            for s in f_sess:
                r=req_map.get(s["requirement_id"],{})
                by_pair[r.get("subject_code",""),r.get("section_id","")].append(s)
            # Also include allocated requirements even if 0 sessions in week
            for rid,allocs in alloc_by_req.items():
                if any(a["faculty_id"]==fid for a in allocs) and rid in req_map:
                    r=req_map[rid]
                    by_pair.setdefault((r["subject_code"],r["section_id"]),[])

            lt_rows=[[Paragraph(f"<b>{h}</b>",s_tbl_h) for h in ("S.N.","Course Code","Course Title","Class / Section","Type","Room(s)","Weekly Hrs")]]
            for sn,(scode,sec_id) in enumerate(sorted(by_pair),1):
                sub=sub_map.get(scode,{})
                pair_sess=by_pair[(scode,sec_id)]
                rooms_used=sorted({room_map.get(s["room_id"],{}).get("room_name",s["room_id"]) for s in pair_sess})
                hrs=round(sum(s["end_min"]-s["start_min"] for s in pair_sess)/60,1)
                lt_rows.append([
                    Paragraph(str(sn),s_tbl_c),
                    Paragraph(escape(scode),s_tbl_c),
                    Paragraph(escape(sub.get("subject_name",scode)),s_tbl),
                    Paragraph(escape(sec_map.get(sec_id,{}).get("section_name",sec_id)),s_tbl_c),
                    Paragraph(escape(sub.get("subject_type","Theory")),s_tbl_c),
                    Paragraph(escape(", ".join(rooms_used) or "—"),s_tbl),
                    Paragraph(f"{hrs}h",s_tbl_c),
                ])
            if len(lt_rows)==1:
                lt_rows.append([Paragraph("—",s_tbl_c),Paragraph("—",s_tbl_c),Paragraph("No classes assigned",s_tbl),Paragraph("—",s_tbl_c),Paragraph("—",s_tbl_c),Paragraph("—",s_tbl),Paragraph("0h",s_tbl_c)])
            lt=Table(lt_rows,colWidths=[28,68,186,82,66,110,54],repeatRows=1)
            lt.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.6,border_c),("BOX",(0,0),(-1,-1),1.0,border_c),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#EAF2FA")),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),2.5),("BOTTOMPADDING",(0,0),(-1,-1),2.5)]))
            story.append(make_bottom(lt))
    else:
        # Student / Class timetable PDF (one page per section)
        target_sections=[sec for sec in data["sections"] if sec.get("status","Active")=="Active" and (not section or sec["section_id"]==section)]
        for idx,sec in enumerate(target_sections):
            if idx>0:
                story.append(PageBreak())
            sid=sec["section_id"]
            s_sess=[s for s in week_sessions if req_map.get(s["requirement_id"],{}).get("section_id")==sid]
            coord=fac_map.get(sec.get("class_incharge_id") or "",{}).get("faculty_name","—")
            home_room_id=sec.get("preferred_room_id") or ""
            home_room=room_map.get(home_room_id,{}).get("room_name",home_room_id or "—")
            story.append(make_header(f"Class Timetable for AY {term['academic_year']} ({term['designation']} Semester)"))
            story.append(Spacer(1,4))
            meta=Table([[
                Paragraph(f"Sem &amp; Section: {escape(sec['section_name'])}",s_meta_l),
                Paragraph(f"Class Coordinator: {escape(coord)}",s_meta_c),
                Paragraph(f"Room Number: {escape(home_room)}",s_meta_r),
            ]],colWidths=[240,314,240])
            meta.setStyle(TableStyle([("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0),("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
            story.append(meta)
            story.append(make_grid(s_sess,is_faculty=False,home_room_id=home_room_id))
            story.append(Spacer(1,8))

            # Course Legend table for this section
            sec_reqs=[r for r in data["teaching-requirements"] if r["section_id"]==sid and sub_map.get(r["subject_code"],{}).get("subject_type")!="NSS"]
            by_sub=defaultdict(list)
            for r in sec_reqs:
                by_sub[r["subject_code"]].append(r)

            lt_rows=[[Paragraph(f"<b>{h}</b>",s_tbl_h) for h in ("S.N.","Course Code","Course Title","L-T-P","Credits","Course Instructor","Email Address")]]
            sorted_subs=sorted(by_sub)
            for sn,scode in enumerate(sorted_subs,1):
                sub=sub_map.get(scode,{})
                reqs_list=by_sub[scode]
                l_cnt=sum(r["sessions_per_week"] for r in reqs_list if r["session_type"]=="Theory")
                t_cnt=sum(r["sessions_per_week"] for r in reqs_list if r["session_type"]=="Tutorial")
                p_cnt=sum((r["sessions_per_week"]*r["session_duration_minutes"])//55 for r in reqs_list if r["session_type"]=="Laboratory")
                ltp=f"{l_cnt}+{t_cnt}+{p_cnt}"
                inst_lines=[]
                emails=[]
                for r in reqs_list:
                    allocs=alloc_by_req.get(r["requirement_id"],[])
                    names=[]
                    for a in allocs:
                        f=fac_map.get(a["faculty_id"],{})
                        if f.get("faculty_name"):
                            names.append(f["faculty_name"])
                        if f.get("email") and f["email"] not in emails:
                            emails.append(f["email"])
                    if names:
                        if r.get("student_group_id"):
                            grp_n=grp_map.get(r["student_group_id"],{}).get("batch_name",r["student_group_id"])
                            inst_lines.append(f"{grp_n}: {', '.join(names)}")
                        elif r["session_type"]=="Laboratory" and len(reqs_list)>1:
                            inst_lines.append(f"Lab: {', '.join(names)}")
                        else:
                            inst_lines.append(", ".join(names))
                lt_rows.append([
                    Paragraph(str(sn),s_tbl_c),
                    Paragraph(escape(scode),s_tbl_c),
                    Paragraph(escape(sub.get("subject_name",scode)),s_tbl),
                    Paragraph(ltp,s_tbl_c),
                    Paragraph(str(sub.get("credits") if sub.get("credits") is not None else "—"),s_tbl_c),
                    Paragraph("<br/>".join(escape(x) for x in dict.fromkeys(inst_lines)) or "—",s_tbl),
                    Paragraph("<br/>".join(escape(e) for e in emails) or "—",s_tbl),
                ])
            nss_subs=sorted(
                (s for s in data["subjects"] if s.get("status","Active")=="Active" and s.get("semester_number")==sec.get("semester_number") and s.get("subject_type")=="NSS" and s["subject_code"] not in by_sub),
                key=lambda s:s["subject_code"],
            )
            for offset,sub in enumerate(nss_subs,len(sorted_subs)+1):
                scode=sub["subject_code"]
                qual_fac=[f for f in data["faculty"] if f.get("status","Active")=="Active" and any(q==scode or q.startswith(f"{scode}:") for q in (f.get("qualified_subjects") or []))]
                lt_rows.append([
                    Paragraph(str(offset),s_tbl_c),
                    Paragraph(escape(scode),s_tbl_c),
                    Paragraph(escape(sub.get("subject_name",scode)),s_tbl),
                    Paragraph("0+0+2",s_tbl_c),
                    Paragraph(str(sub.get("credits") if sub.get("credits") is not None else 0),s_tbl_c),
                    Paragraph("<br/>".join(escape(f["faculty_name"]) for f in qual_fac) or "—",s_tbl),
                    Paragraph("<br/>".join(escape(f["email"]) for f in qual_fac if f.get("email")) or "—",s_tbl),
                ])
            lt=Table(lt_rows,colWidths=[24,58,150,42,38,152,130],repeatRows=1)
            lt.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.6,border_c),("BOX",(0,0),(-1,-1),1.0,border_c),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#EAF2FA")),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),2.5),("BOTTOMPADDING",(0,0),(-1,-1),2.5)]))
            story.append(make_bottom(lt))

    def footer(canvas,document):
        canvas.saveState()
        canvas.setFillColor(ink)
        canvas.setFont("Helvetica-Bold",8.5)
        canvas.drawString(48,14,"TTO")
        canvas.drawString(245,14,"HOD")
        canvas.drawString(465,14,"DEAN-ACADEMICS")
        canvas.drawRightString(795,14,"PRINCIPAL")
        canvas.restoreState()

    if not story:
        story.append(Paragraph("No timetable sessions match this filter.",s_class))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()


@api.get("/exports/timetable/{format}")
def export(format:str,version_id:str,section:str="",faculty:str="",room:str="",view:str="",week:str=""):
    with engine.connect() as c:
        v=one(c,"timetable_versions",version_id)
        s=entries(c,version_id)
        data=one(c,"generation_jobs",v["job_id"])["snapshot"]
        config=settings(c)
    req={r["requirement_id"]:r for r in data["teaching-requirements"]}
    if format=="pdf":
        target_fac="ALL" if view=="faculty" and not faculty else faculty
        pdf_bytes=_build_official_pdf(data,v,s,config,section=section,faculty=target_fac,week=week)
        fname="faculty-timetable.pdf" if target_fac else "class-timetable.pdf"
        return attachment(pdf_bytes,fname,"application/pdf")
    sec_names={s["section_id"]:s.get("section_name") or s["section_id"] for s in data.get("sections",[])}
    fac_names={f["faculty_id"]:f.get("faculty_name") or f["faculty_id"] for f in data.get("faculty",[])}
    room_names={rm["room_id"]:rm.get("room_name") or rm["room_id"] for rm in data.get("rooms",[])}
    s=[a for a in s if (not section or req[a["requirement_id"]]["section_id"]==section)
       and (not faculty or faculty in a["faculty_ids"]) and (not room or room==a["room_id"])]
    headers=["Date","Start","End","Section","Subject","Faculty","Room"]
    lines=[[a["day"],clock(a["start_min"]),clock(a["end_min"]),sec_names.get(req[a["requirement_id"]]["section_id"],req[a["requirement_id"]]["section_id"]),req[a["requirement_id"]]["subject_code"],", ".join(fac_names.get(fid,fid) for fid in a["faculty_ids"]),room_names.get(a["room_id"],a["room_id"])] for a in s]
    term=data["academic-terms"][0]
    if format=="excel":
        book=Workbook()
        book.remove(book.active)
        for name,col in [("Section timetable",3),("Faculty timetable",5),("Room timetable",6)]:
            sh=book.create_sheet(name)
            sh.append(headers)
            for line in sorted(lines,key=lambda row:(row[col],row[0],row[1])):
                sh.append([safe(x) for x in line])
            style(sh)
        sh=book.create_sheet("Teaching coverage")
        sh.append(["Requirement","Required minutes","Scheduled minutes"])
        for rid,r in req.items():
            sh.append([safe(rid),r["sessions_per_week"]*r["session_duration_minutes"] if v["mode"]=="weekly" else r["semester_required_minutes"],sum(a["end_min"]-a["start_min"] for a in s if a["requirement_id"]==rid)])
        style(sh)
        sh=book.create_sheet("Academic calendar")
        sh.append(["Event","Category","From","Through","Approval"])
        for e in data["calendar/events"]:
            sh.append([safe(e[k]) for k in ("event_name","category","start_date","end_date","approval")])
        style(sh)
        for title_name,headers_extra,records in [
            ("Laboratories",headers,[l for a,l in zip(s,lines) if next((r["room_type"] for r in data["rooms"] if r["room_id"]==a["room_id"]),"")=="Laboratory"]),
            ("Recovery classes",headers,[l for a,l in zip(s,lines) if a["recovery"]]),
            ("Faculty workload",["Faculty","Teaching minutes"],[(f["faculty_id"],sum(a["end_min"]-a["start_min"] for a in s if f["faculty_id"] in a["faculty_ids"])) for f in data["faculty"]]),
            ("Solver results",["Algorithm","Native status","Wall seconds","Hard violations","Soft penalty","Seed"],[(v["algorithm"],v["metrics"].get("native_status"),v["metrics"].get("seconds"),v["metrics"]["hard_violations"],v["metrics"]["soft_penalty"],v["metrics"].get("seed"))])]:
            sh=book.create_sheet(title_name)
            sh.append(headers_extra)
            for line in records:
                sh.append([safe(value) for value in line])
            style(sh)
        for sh in book:
            for i,column in enumerate(sh.columns,1):
                sh.column_dimensions[get_column_letter(i)].width=min(60,max(14,max((len(str(cell.value or "")) for cell in column),default=0)+3))
        return attachment(pack(book),"timetable.xlsx",MIME)
    if format!="ics":
        raise HTTPException(404)
    if v["mode"]=="weekly":
        raise ValueError("Export a dated semester timetable for ICS.")
    cal=Calendar()
    cal.add("prodid","-//Acharya Smart Timetable//EN")
    cal.add("version","2.0")
    tz=ZoneInfo(config["timezone"])
    stamp=datetime.fromisoformat(v["created_at"])
    def event(uid,title,start,end,location=""):
        obj=Event()
        for k,val in [("uid",uid+"@acharya-timetable.local"),("summary",title),("dtstart",start),("dtend",end),("dtstamp",stamp),("sequence",v["revision"]),("location",location)]:
            obj.add(k,val)
        cal.add_component(obj)
    for a,line in zip(s,lines):
        midnight=datetime.combine(date.fromisoformat(a["day"]),time.min,tzinfo=tz)
        event(v["academic_term_id"]+"-"+a["session_id"],line[3]+" · "+line[4],midnight+timedelta(minutes=a["start_min"]),midnight+timedelta(minutes=a["end_min"]),a["room_id"])
    for e in data["calendar/events"]:
        scopes=e["affected_section_ids"] or []
        if e["approval"]!="Approved" or section and not set(scopes).intersection({"ALL",section}) or faculty and faculty not in (e["affected_faculty_ids"] or []) and "ALL" not in scopes or room and room not in (e["reserved_room_ids"] or []) and "ALL" not in scopes:
            continue
        start=date.fromisoformat(e["start_date"])
        end=date.fromisoformat(e["end_date"])
        if e["all_day"]:
            event(e["event_id"],e["event_name"],start,end+timedelta(days=1))
        else:
            while start<=end:
                event(e["event_id"]+"-"+start.isoformat(),e["event_name"],datetime.combine(start,time.fromisoformat(e["start_time"]),tzinfo=tz),
                      datetime.combine(start,time.fromisoformat(e["end_time"]),tzinfo=tz))
                start+=timedelta(days=1)
    return attachment(cal.to_ical(),"timetable.ics","text/calendar")


def _build_excel(sheets):
    book=Workbook()
    book.remove(book.active)
    for name,headers,rows_data in sheets:
        sh=book.create_sheet(name)
        sh.append(headers)
        for line in rows_data:
            sh.append([safe(x) for x in line])
        style(sh)
        for i,col in enumerate(sh.columns,1):
            sh.column_dimensions[get_column_letter(i)].width=min(60,max(14,max((len(str(cell.value or "")) for cell in col),default=0)+3))
    return pack(book)


@api.get("/exports/workload")
def export_workload(version_id:str,format:str="excel"):
    with engine.connect() as c:
        v=one(c,"timetable_versions",version_id)
        s=entries(c,version_id)
        data=one(c,"generation_jobs",v["job_id"])["snapshot"]
    alloc_mins,sched_mins,comp_mins=Counter(),Counter(),Counter()
    req={r["requirement_id"]:r for r in data["teaching-requirements"]}
    for a in data["faculty-allocations"]:
        if a["requirement_id"] in req:
            r=req[a["requirement_id"]]
            alloc_mins[a["faculty_id"]]+=r["sessions_per_week"]*r["session_duration_minutes"]
    for sess in s:
        dur=sess["end_min"]-sess["start_min"]
        for fid in sess["faculty_ids"]:
            sched_mins[fid]+=dur
            if sess["completed"]:
                comp_mins[fid]+=dur
    items=[]
    for f in data["faculty"]:
        fid=f["faculty_id"]
        items.append({"faculty_id":fid,"faculty_name":f["faculty_name"],"department":f["department_code"],
            "allocated_weekly_minutes":alloc_mins[fid],"scheduled_minutes":sched_mins[fid],"completed_minutes":comp_mins[fid],
            "max_daily_minutes":f.get("max_daily_minutes"),"max_weekly_minutes":f.get("max_weekly_minutes")})
    if format=="json":
        return items
    headers=["Faculty ID","Name","Department","Allocated Weekly Min","Scheduled Min","Completed Min","Max Daily Min","Max Weekly Min"]
    rows_data=[[r["faculty_id"],r["faculty_name"],r["department"],r["allocated_weekly_minutes"],r["scheduled_minutes"],r["completed_minutes"],r["max_daily_minutes"] or "",r["max_weekly_minutes"] or ""] for r in items]
    return attachment(_build_excel([("Faculty workload",headers,rows_data)]),"faculty-workload.xlsx",MIME)


@api.get("/exports/teaching-coverage")
def export_coverage(version_id:str,format:str="excel"):
    with engine.connect() as c:
        v=one(c,"timetable_versions",version_id)
        s=entries(c,version_id)
        data=one(c,"generation_jobs",v["job_id"])["snapshot"]
    subjects={sub["subject_code"]:sub for sub in data["subjects"]}
    section_working_days={sec:sum(1 for d in days if d["working"]) for sec,days in ScheduleCalendar(data).statistics().items()}
    sched,comp,rec,sched_cnt,comp_cnt=Counter(),Counter(),Counter(),Counter(),Counter()
    for sess in s:
        dur=sess["end_min"]-sess["start_min"]
        sched[sess["requirement_id"]]+=dur
        sched_cnt[sess["requirement_id"]]+=1
        if sess["completed"]:
            comp[sess["requirement_id"]]+=dur
            comp_cnt[sess["requirement_id"]]+=1
        if sess["recovery"]:
            rec[sess["requirement_id"]]+=1
    items=[]
    nss_codes={code for code,sub in subjects.items() if sub.get("subject_type")=="NSS"}
    for r in data["teaching-requirements"]:
        if r["subject_code"] in nss_codes:
            continue
        rid=r["requirement_id"]
        dur=r["session_duration_minutes"]
        req_min=r["sessions_per_week"]*dur if v["mode"]=="weekly" else r["semester_required_minutes"]
        items.append({"requirement_id":rid,"section_id":r["section_id"],"subject_code":r["subject_code"],
            "subject_name":subjects.get(r["subject_code"],{}).get("subject_name",r["subject_code"]),
            "working_days":section_working_days.get(r["section_id"],0),
            "weekly_sessions":r["sessions_per_week"],
            "scheduled_sessions":sched_cnt[rid],"completed_sessions":comp_cnt[rid],
            "required_minutes":req_min,"scheduled_minutes":sched[rid],"completed_minutes":comp[rid],
            "shortage_minutes":max(0,req_min-sched[rid]),"recovery_sessions":rec[rid]})
    if format=="json":
        return items
    headers=["Requirement","Section","Working Days (Sem)","Subject Code","Subject Name","Weekly Sessions","Scheduled Classes (Attendance Basis)","Scheduled Hours","Completed Classes","Completed Hours","VTU Ref Hours","Shortage Min","Recovery Sessions"]
    rows_data=[[r["requirement_id"],r["section_id"],r["working_days"],r["subject_code"],r["subject_name"],r["weekly_sessions"],r["scheduled_sessions"],round(r["scheduled_minutes"]/60,2),r["completed_sessions"],round(r["completed_minutes"]/60,2),round(r["required_minutes"]/60,2),r["shortage_minutes"],r["recovery_sessions"]] for r in items]
    return attachment(_build_excel([("Attendance & coverage",headers,rows_data)]),"teaching-coverage.xlsx",MIME)


@api.get("/exports/solver-comparison")
def export_comparison(term:str,job_id:str="",format:str="excel"):
    v_tbl=tables()["timetable_versions"]
    with engine.connect() as c:
        q=select(v_tbl).where(v_tbl.c.academic_term_id==term,v_tbl.c.parent_id.is_(None)).order_by(v_tbl.c.revision.desc())
        if job_id:
            q=q.where(v_tbl.c.job_id==job_id)
        versions=[dict(r) for r in c.execute(q.limit(200)).mappings()]
    items=[{"revision":v["revision"],"job_id":v["job_id"],"mode":v["mode"],"algorithm":v["algorithm"],"status":v["status"],
        "native_status":v["metrics"].get("native_status"),"valid":v["metrics"].get("valid"),
        "hard_violations":v["metrics"].get("hard_violations"),"soft_penalty":v["metrics"].get("soft_penalty"),
        "runtime_seconds":v["metrics"].get("seconds"),"scheduled_sessions":v["metrics"].get("scheduled_sessions"),
        "scheduled_minutes":v["metrics"].get("scheduled_minutes"),"seed":v["metrics"].get("seed")} for v in versions]
    if format=="json":
        return items
    headers=["Revision","Job ID","Mode","Algorithm","Status","Native Status","Valid","Hard Violations","Soft Penalty","Runtime (s)","Scheduled Sessions","Scheduled Min","Seed"]
    rows_data=[[r["revision"],r["job_id"],r["mode"],r["algorithm"],r["status"],r["native_status"],r["valid"],r["hard_violations"],r["soft_penalty"],r["runtime_seconds"],r["scheduled_sessions"],r["scheduled_minutes"],r["seed"]] for r in items]
    return attachment(_build_excel([("Solver comparison",headers,rows_data)]),"solver-comparison.xlsx",MIME)


def _weekly_allotment_hours(req):
    dur=int(req.get("session_duration_minutes") or 55)
    spw=int(req.get("sessions_per_week") or 1)
    if 45<=dur<=60:
        return spw
    if 100<=dur<=125:
        return 2*spw
    if 150<=dur<=185:
        return 3*spw
    val=round(dur*spw/60,1)
    return int(val) if float(val).is_integer() else val


def _collapse_allotment_slots(entries_list,limit=3):
    slots=[(e["label"],e["hours"]) for e in entries_list[:limit]]
    if len(entries_list)>limit:
        rest=entries_list[limit-1:]
        slots[limit-1]=(", ".join(x["label"] for x in rest),sum(x["hours"] for x in rest))
    while len(slots)<limit:
        slots.append(("",""))
    return slots


def build_course_allotment(data,config=None,sem=None):
    from app.records import target_semesters,faculty_matches_sem
    config=config or {}
    term=(data.get("academic-terms") or [{}])[0]
    sems=target_semesters(data,sem)
    subs={s["subject_code"]:s for s in data.get("subjects",[])}
    sem_codes={s["subject_code"] for s in data.get("subjects",[]) if s.get("semester_number") in sems}
    secs={s["section_id"]:s for s in data.get("sections",[])}
    reqs={r["requirement_id"]:r for r in data.get("teaching-requirements",[]) if (not sem_codes or r["subject_code"] in sem_codes or secs.get(r["section_id"],{}).get("semester_number") in sems)}
    incharge=defaultdict(list)
    for s in data.get("sections",[]):
        if s.get("status","Active")=="Active" and s.get("class_incharge_id") and (not sems or s.get("semester_number") in sems):
            incharge[s["class_incharge_id"]].append(s.get("section_name") or s["section_id"])
    allocs_by_fac=defaultdict(list)
    allocated_reqs=set()
    allocated_fids=set()
    for a in data.get("faculty-allocations",[]):
        if a.get("status","Active")!="Active" or a["requirement_id"] not in reqs:
            continue
        allocated_reqs.add(a["requirement_id"])
        allocated_fids.add(a["faculty_id"])
        allocs_by_fac[a["faculty_id"]].append(reqs[a["requirement_id"]])

    rows_out=[]
    active_fac=[f for f in data.get("faculty",[]) if f.get("status","Active")=="Active"]
    if any(f.get("qualified_subjects") for f in active_fac) and sem_codes:
        active_fac=[f for f in active_fac if faculty_matches_sem(f,sem_codes,allocated_fids|set(incharge.keys()))]
    for idx,fac in enumerate(active_fac,1):
        fid=fac["faculty_id"]
        fac_reqs=allocs_by_fac.get(fid,[])
        seen_rids=set()
        courses=[]
        lab_by_sec=defaultdict(lambda:{"label":"","hours":0,"subject_code":"","section":""})
        for r in fac_reqs:
            rid=r["requirement_id"]
            if rid in seen_rids:
                continue
            seen_rids.add(rid)
            sub=subs.get(r["subject_code"],{})
            short=_short_subject(sub,r.get("session_type","")) or r["subject_code"]
            hrs=_weekly_allotment_hours(r)
            sec=secs.get(r["section_id"],{}).get("section_name") or r["section_id"]
            if r.get("session_type")=="Laboratory":
                key=(r["subject_code"],sec)
                item=lab_by_sec[key]
                item["label"]=f"{short} ({sec})"
                item["hours"]+=hrs
                item["subject_code"]=r["subject_code"]
                item["section"]=sec
            else:
                courses.append({"label":f"{short} ({sec})","hours":hrs,"section":sec})

        labs=list(lab_by_sec.values())
        if len(labs)>3:
            merged=defaultdict(lambda:{"label":"","hours":0,"sections":[]})
            for item in labs:
                m=merged[item["subject_code"]]
                base=item["label"].split(" (")[0]
                m["sections"].append(item["section"])
                m["label"]=f"{base} ({', '.join(m['sections'])})"
                m["hours"]+=item["hours"]
            labs=list(merged.values())

        c_slots=_collapse_allotment_slots(courses,3)
        l_slots=_collapse_allotment_slots(labs,3)
        total_hrs=sum(x["hours"] for x in courses)+sum(x["hours"] for x in labs)
        rows_out.append({
            "sl_no":idx,
            "faculty_id":fid,
            "faculty_name":fac["faculty_name"],
            "department_code":fac.get("department_code","CSE"),
            "courses":[{"name":n,"hours":h} for n,h in c_slots],
            "labs":[{"name":n,"hours":h} for n,h in l_slots],
            "class_teacher":", ".join(incharge.get(fid,[])),
            "teaching_hours":total_hrs,
        })

    pending=[]
    for rid,r in sorted(reqs.items()):
        if rid not in allocated_reqs:
            sub=subs.get(r["subject_code"],{})
            pending.append({
                "requirement_id":rid,
                "section_id":r["section_id"],
                "section_name":secs.get(r["section_id"],{}).get("section_name",r["section_id"]),
                "subject_code":r["subject_code"],
                "short_name":_short_subject(sub,r.get("session_type","")) or r["subject_code"],
                "session_type":r.get("session_type","Theory"),
                "hours":_weekly_allotment_hours(r),
            })

    return {
        "term_id":term.get("academic_term_id",""),
        "academic_year":term.get("academic_year",""),
        "designation":term.get("designation",""),
        "institution":config.get("institution","Acharya Institute of Technology"),
        "department":config.get("department","Department of Computer Science and Engineering"),
        "date":date.today().strftime("%d/%m/%Y"),
        "rows":rows_out,
        "pending":pending,
    }


def _build_course_allotment_pdf(allotment):
    buf=io.BytesIO()
    doc=SimpleDocTemplate(buf,pagesize=landscape(A4),leftMargin=18,rightMargin=18,topMargin=18,bottomMargin=18)
    navy=colors.HexColor("#003B71")
    border_c=colors.HexColor("#1e293b")
    head_bg=colors.HexColor("#EAF2FA")
    orange_bg=colors.HexColor("#FFF4EA")
    s_inst=ParagraphStyle("ai_i",fontSize=12,leading=14,alignment=TA_CENTER,fontName="Helvetica-Bold",textColor=navy)
    s_dept=ParagraphStyle("ai_d",fontSize=10,leading=12,alignment=TA_CENTER,fontName="Helvetica-Bold",textColor=navy)
    s_sub=ParagraphStyle("ai_s",fontSize=9.5,leading=12,alignment=TA_CENTER,fontName="Helvetica-Bold")
    s_date=ParagraphStyle("ai_dt",fontSize=8.5,leading=11,alignment=TA_RIGHT,fontName="Helvetica-Bold")
    s_th=ParagraphStyle("ai_th",fontSize=7.2,leading=8.5,alignment=TA_CENTER,fontName="Helvetica-Bold")
    s_td=ParagraphStyle("ai_td",fontSize=7.2,leading=8.8,alignment=TA_LEFT)
    s_td_c=ParagraphStyle("ai_tdc",fontSize=7.2,leading=8.8,alignment=TA_CENTER)
    s_td_b=ParagraphStyle("ai_tdb",fontSize=7.4,leading=8.8,alignment=TA_CENTER,fontName="Helvetica-Bold")

    logo_path=Path(__file__).resolve().parents[2]/"frontend"/"public"/"branding"/"acharya-logo.png"
    logo_cell=""
    if logo_path.exists():
        try:
            logo_cell=Image(str(logo_path),width=46,height=42)
        except Exception:
            logo_cell=""

    title_line=f"Course Allotment for {allotment['designation']} Semester - {allotment['academic_year']}"
    title_block=[
        Paragraph(escape(allotment["institution"]),s_inst),
        Paragraph(escape(allotment["department"]),s_dept),
        Paragraph(escape(title_line),s_sub),
    ]
    hdr=Table([[logo_cell,title_block,Paragraph(f"DATE: {escape(allotment['date'])}",s_date)]],colWidths=[65,640,101])
    hdr.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),2),("RIGHTPADDING",(0,0),(-1,-1),2)]))

    headers=["Sl.\nNo.","Name of the Staff","Course 1","No of\nHours","Course 2","No of\nHours","Course 3","Hours",
             "Lab-1","Hours","Lab-2","Hours","Lab-3","Hours","Class\nTeacher","Teaching\nHours","Signature"]
    table_data=[[Paragraph(escape(h).replace("\n","<br/>"),s_th) for h in headers]]
    for r in allotment["rows"]:
        c0,c1,c2=r["courses"]
        l0,l1,l2=r["labs"]
        table_data.append([
            Paragraph(str(r["sl_no"]),s_td_c),
            Paragraph(escape(r["faculty_name"]),s_td),
            Paragraph(escape(c0["name"]),s_td_c),Paragraph(str(c0["hours"]),s_td_c),
            Paragraph(escape(c1["name"]),s_td_c),Paragraph(str(c1["hours"]),s_td_c),
            Paragraph(escape(c2["name"]),s_td_c),Paragraph(str(c2["hours"]),s_td_c),
            Paragraph(escape(l0["name"]),s_td_c),Paragraph(str(l0["hours"]),s_td_c),
            Paragraph(escape(l1["name"]),s_td_c),Paragraph(str(l1["hours"]),s_td_c),
            Paragraph(escape(l2["name"]),s_td_c),Paragraph(str(l2["hours"]),s_td_c),
            Paragraph(escape(r["class_teacher"]),s_td_c),
            Paragraph(str(r["teaching_hours"]),s_td_b),
            Paragraph("",s_td_c),
        ])

    col_w=[24,132,64,28,64,28,64,28,66,28,66,28,66,28,40,38,44]
    grid=Table(table_data,colWidths=col_w,repeatRows=1)
    grid.setStyle(TableStyle([
        ("GRID",(0,0),(-1,-1),0.55,border_c),
        ("BOX",(0,0),(-1,-1),1.0,border_c),
        ("BACKGROUND",(0,0),(-1,0),head_bg),
        ("BACKGROUND",(15,1),(15,-1),orange_bg),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("TOPPADDING",(0,0),(-1,-1),2.5),
        ("BOTTOMPADDING",(0,0),(-1,-1),2.5),
        ("LEFTPADDING",(0,0),(-1,-1),2.5),
        ("RIGHTPADDING",(0,0),(-1,-1),2.5),
    ]))

    story=[hdr,Spacer(1,6),grid]
    if allotment["pending"]:
        pending_txt=", ".join(f"{p.get('section_name') or p['section_id']} {p['short_name']} ({p['hours']}h)" for p in allotment["pending"])
        story.append(Spacer(1,6))
        story.append(Paragraph(f"<b>Pending Courses (Unassigned):</b> {escape(pending_txt)}",s_td))
    else:
        story.append(Spacer(1,6))
        story.append(Paragraph("<b>Pending Courses:</b> None (all courses allotted)",s_td))
    story.append(Spacer(1,16))
    sig=Table([[Paragraph("<b>TTO</b>",s_td_c),Paragraph("<b>HOD</b>",s_td_c),Paragraph("<b>DEAN-ACADEMICS</b>",s_td_c),Paragraph("<b>PRINCIPAL</b>",s_td_c)]],colWidths=[200,200,200,206])
    story.append(sig)
    doc.build(story)
    return buf.getvalue()


@api.get("/exports/course-allotment/{format}")
def export_course_allotment(format:str,term:str="",sem:int|None=None):
    with engine.connect() as c:
        if not term:
            t_tbl=tables()["academic_terms"]
            term=c.scalar(select(t_tbl.c.academic_term_id).where(t_tbl.c.status=="Active")) or c.scalar(select(t_tbl.c.academic_term_id).limit(1)) or ""
        if not term:
            raise HTTPException(404,"No academic term configured.")
        data=snapshot(c,term)
        config=settings(c)
    allotment=build_course_allotment(data,config,sem)
    if format=="pdf":
        return attachment(_build_course_allotment_pdf(allotment),f"course-allotment-{term}.pdf","application/pdf")
    if format in ("excel","xlsx"):
        headers=["Sl. No.","Faculty ID","Name of the Staff","Course 1","No of Hours","Course 2","No of Hours","Course 3","Hours",
                 "Lab-1","Hours","Lab-2","Hours","Lab-3","Hours","Class Teacher","Teaching Hours","Signature"]
        rows_data=[[r["sl_no"],r["faculty_id"],r["faculty_name"],
                    r["courses"][0]["name"],r["courses"][0]["hours"],
                    r["courses"][1]["name"],r["courses"][1]["hours"],
                    r["courses"][2]["name"],r["courses"][2]["hours"],
                    r["labs"][0]["name"],r["labs"][0]["hours"],
                    r["labs"][1]["name"],r["labs"][1]["hours"],
                    r["labs"][2]["name"],r["labs"][2]["hours"],
                    r["class_teacher"],r["teaching_hours"],""] for r in allotment["rows"]]
        sheets=[("Course Allotment",headers,rows_data)]
        if allotment["pending"]:
            sheets.append(("Pending Courses",["Requirement ID","Section","Subject Code","Course","Type","Hours"],
                           [[p["requirement_id"],p["section_id"],p["subject_code"],p["short_name"],p["session_type"],p["hours"]] for p in allotment["pending"]]))
        return attachment(_build_excel(sheets),f"course-allotment-{term}.xlsx",MIME)
    raise HTTPException(400,"Unsupported course allotment format.")


@api.get("/exports/timetable-report")
def export_timetable_report(version_id:str,sem:int|None=None):
    from app.planning import build_timetable_report
    with engine.connect() as c:
        report=build_timetable_report(c,version_id,sem)
    sm=report["summary"]
    summary_rows=[
        ["Academic Term",f"{sm['academic_year']} ({sm['designation']} Semester)"],
        ["Timetable Revision",f"Revision {sm['revision']} ({sm['mode']} · {sm['status']} · {sm['algorithm']})"],
        ["Instructional Window",f"{sm['first_day']} to {sm['last_day']}"],
        ["Remaining Working Days",sm["working_days"]],
        ["Approved Holidays",sm["holiday_days"]],
        ["Approved Examinations",sm["exam_days"]],
        ["Active Sections",sm["sections_count"]],
        ["Scheduled Subjects (+ NSS Legend-Only)",f"{sm['subjects_count']} (+ {sm['nss_count']} NSS)"],
        ["Active Faculty",sm["faculty_count"]],
        ["Total Scheduled Classes",sm["total_sessions"]],
        ["Total Scheduled Hours",sm["scheduled_hours"]],
        ["Total Required Hours",sm["required_hours"]],
        ["Total Completed Hours",sm["completed_hours"]],
        ["Shortage Hours",sm["shortage_hours"]],
        ["Overall Coverage %",f"{sm['coverage_percent']}%"],
        ["Hard Constraint Violations",sm["hard_violations"]],
    ]
    sub_headers=["Subject Code","Subject Name","Type","Credits","Sections","Instructors","Weekly Hrs (Total)","Scheduled Classes","Scheduled Hrs","Required Hrs","Completed Hrs","Shortage Hrs","Coverage %"]
    sub_rows=[[r["subject_code"],r["subject_name"],r["subject_type"],r["credits"] if r["credits"] is not None else "",r["section_names"],r["instructors"],r["weekly_hours"],r["scheduled_sessions"],r["scheduled_hours"],r["required_hours"],r["completed_hours"],r["shortage_hours"],f"{r['coverage_percent']}%" if r["coverage_percent"] is not None else "Legend only"] for r in report["by_subject"]]
    sec_headers=["Section ID","Section","Sem","Home Room","Working Days","Subjects","Scheduled Classes","Scheduled Hrs","Required Hrs","Completed Hrs","Shortage Hrs","Coverage %"]
    sec_rows=[[r["section_id"],r["section_name"],r["semester_number"],r["preferred_room"],r["working_days"],r["subjects_count"],r["scheduled_sessions"],r["scheduled_hours"],r["required_hours"],r["completed_hours"],r["shortage_hours"],f"{r['coverage_percent']}%"] for r in report["by_section"]]
    fac_headers=["Faculty ID","Faculty Name","Designation","Email","Subjects","Sections","Weekly Hrs","Scheduled Classes","Total Semester Hrs","Completed Hrs","Max Weekly Hrs","Weekly Utilization %"]
    fac_rows=[[r["faculty_id"],r["faculty_name"],r["designation"],r["email"],r["subjects"],r["sections"],r["weekly_hours"],r["scheduled_sessions"],r["scheduled_hours"],r["completed_hours"],r["max_weekly_hours"] or "",f"{r['utilization_percent']}%" if r["utilization_percent"] is not None else ""] for r in report["by_faculty"]]
    req_headers=["Requirement ID","Section","Batch","Subject Code","Subject Name","Session Type","Instructors","Weekly Sessions","Scheduled Classes","Scheduled Hrs","Required Hrs","Shortage Hrs","Coverage %"]
    req_rows=[[r["requirement_id"],r["section_name"],r["student_group"],r["subject_code"],r["subject_name"],r["session_type"],r["instructors"],r["weekly_sessions"],r["scheduled_sessions"],r["scheduled_hours"],r["required_hours"],r["shortage_hours"],f"{r['coverage_percent']}%"] for r in report["by_requirement"]]
    return attachment(_build_excel([
        ("Summary",["Metric","Value"],summary_rows),
        ("Hours by Subject",sub_headers,sub_rows),
        ("Coverage by Section",sec_headers,sec_rows),
        ("Faculty Workload",fac_headers,fac_rows),
        ("Detailed Breakdown",req_headers,req_rows),
    ]),f"timetable-report-rev{sm['revision']}.xlsx",MIME)
