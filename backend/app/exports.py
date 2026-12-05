import io
from datetime import date,datetime,time,timedelta,timezone
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo
from icalendar import Calendar,Event
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4,landscape
from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Spacer,Paragraph,Image
from reportlab.lib.styles import ParagraphStyle
from xml.sax.saxutils import escape
from openpyxl.utils import get_column_letter
from fastapi import APIRouter,Depends,HTTPException
from app.auth import identity
from app.db import engine,settings
from app.jobs import one,entries
from app.workbooks import pack,style,safe,attachment,MIME

api=APIRouter(dependencies=[Depends(identity)])


def clock(minutes):
    return f"{minutes//60:02}:{minutes%60:02}"


@api.get("/exports/timetable/{format}")
def export(format:str,version_id:str,section:str="",faculty:str="",room:str=""):
    with engine.connect() as c:
        v=one(c,"timetable_versions",version_id)
        s=entries(c,version_id)
        data=one(c,"generation_jobs",v["job_id"])["snapshot"]
        config=settings(c)
    req={r["requirement_id"]:r for r in data["teaching-requirements"]}
    s=[a for a in s if (not section or req[a["requirement_id"]]["section_id"]==section)
       and (not faculty or faculty in a["faculty_ids"]) and (not room or room==a["room_id"])]
    headers=["Date","Start","End","Section","Subject","Faculty","Room"]
    lines=[[a["day"],clock(a["start_min"]),clock(a["end_min"]),req[a["requirement_id"]]["section_id"],req[a["requirement_id"]]["subject_code"],", ".join(a["faculty_ids"]),a["room_id"]] for a in s]
    term=data["academic-terms"][0]
    title=f"{term['academic_year']} / {term['designation']} / {v['mode']} / Revision {v['revision']} / {v['status']}"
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
    if format=="pdf":
        output=io.BytesIO()
        doc=SimpleDocTemplate(output,pagesize=landscape(A4),leftMargin=36,rightMargin=36,topMargin=32,bottomMargin=36,title="Smart Timetable AI")
        normal=ParagraphStyle("detail",fontName="Helvetica",fontSize=9,leading=12,textColor=colors.HexColor("#172B4D"))
        heading=ParagraphStyle("heading",parent=normal,fontName="Helvetica-Bold",fontSize=18,leading=22,textColor=colors.HexColor("#003B71"))
        cells=[[Paragraph(escape(str(x)),normal) for x in line] for line in lines]
        tab=Table([headers]+cells,colWidths=[85,54,54,118,132,205,115],repeatRows=1,hAlign="LEFT")
        tab.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#003B71")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#EAF2FA")]),("FONTSIZE",(0,0),(-1,-1),9)]))
        logo=Path(__file__).resolve().parents[2]/"frontend"/"public"/"branding"/"acharya-logo.png"
        content=[]
        if logo.is_file():
            content.append(Image(str(logo),width=75,height=42,kind="proportional"))
        content.extend([Paragraph(escape(config["institution"]),heading),Paragraph(escape(config["department"]),normal),Spacer(1,8),
            Paragraph(escape(title),normal),Paragraph("Instructional period "+term["first_day"]+" to "+str(term["last_day"] or term["teaching_cutoff"]),normal),
            Paragraph("Generated "+datetime.now(ZoneInfo(config["timezone"])).strftime("%Y-%m-%d %H:%M %Z")+" · "+
                ("Published "+v["published_at"][:10] if v["published_at"] else "Draft for review"),normal),Spacer(1,10),tab,Spacer(1,18),Paragraph("HOD signature ______________________",normal)])
        def footer(canvas,document):
            canvas.setFillColor(colors.HexColor("#005A9C"))
            canvas.setFont("Helvetica",8)
            canvas.drawString(36,16,"Smart Timetable AI")
            canvas.drawRightString(805,16,"Revision "+str(v["revision"])+"  |  Page "+str(document.page))
        doc.build(content,onFirstPage=footer,onLaterPages=footer)
        return attachment(output.getvalue(),"timetable.pdf","application/pdf")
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
