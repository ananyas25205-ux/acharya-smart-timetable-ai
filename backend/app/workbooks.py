import io
import re
import zipfile
from datetime import date, time
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from fastapi import APIRouter,Depends,File,UploadFile,HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from typing import Literal
from app.auth import identity,require_roles
from app.db import CATALOG,engine,rows,tables,identifier,audit,serialize_writes
from app.records import save,normalize
from app.jobs import one
from app.scripts.seed_demo import dataset

api=APIRouter(dependencies=[Depends(identity)])
MIME="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EVENTS={"Holidays":"Holiday","Examinations":"Examination","College_Events":"College-event","Faculty_Leave":"Faculty-leave","Room_Availability":"Room-closure","External_Reservations":"External-reservation"}
ALIASES={
    "Holidays":{"event_id":"holiday_id","event_name":"holiday_name","event_type":"holiday_type"},
    "Examinations":{"event_id":"examination_id","event_name":"examination_name","event_type":"examination_type","affected_faculty_ids":"assigned_faculty_ids"},
}
SHEETS={s["sheet"]:key for key,s in CATALOG.items() if key!="calendar/events"}|dict.fromkeys(EVENTS,"calendar/events")
ACTIVE_TERM_SENTINEL="__ACTIVE_TERM__"

# Streamlined single-sheet column layouts (hides auto-IDs, booleans, and redundant metadata)
SIMPLE_SHEETS={
    "Faculty":["faculty_id","faculty_name","designation","email","qualified_subjects","max_weekly_hours","department_code","status"],
    "Rooms_and_Labs":["room_name","room_type","building","floor","capacity","equipment","status"],
    "Sections":["section_name","semester_number","student_strength","preferred_room","status"],
    "Subjects":["subject_code","subject_name","semester_number","subject_type","credits","status"],
    "Holidays":["holiday_name","start_date","end_date","holiday_type"],
    "Examinations":["examination_name","start_date","end_date","sections","examination_type"],
}
SIMPLE_FIELD_META={
    "max_weekly_hours":{"type":"positive","optional":True,"desc":"Weekly teaching hour limit (e.g. 18)"},
    "preferred_room":{"type":"text","optional":True,"desc":"Classroom name (optional)"},
    "sections":{"type":"text","optional":True,"desc":"ALL or section names separated by semicolons"},
}


def _slug(value,prefix="ID"):
    s=re.sub(r"[^A-Za-z0-9.-]+","-",str(value or "").strip()).strip("-")
    return (s or prefix)[:72]


def _hours_from_minutes(mins):
    if mins in (None,""):
        return None
    h=round(float(mins)/60,2)
    return int(h) if h.is_integer() else h


def safe(value):
    if isinstance(value,bool):
        return "Yes" if value else "No"
    if isinstance(value,list):
        value=";".join(value)
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):
        return "'"+value
    return value


def attachment(content,name,media):
    return Response(content,media_type=media,headers={"Content-Disposition":f'attachment; filename="{name}"',"Cache-Control":"no-store"})


def style(sheet):
    for cell in sheet[1]:
        cell.font=Font(color="FFFFFF",bold=True)
        cell.fill=PatternFill("solid",fgColor="003B71")
    sheet.freeze_panes="A2"
    sheet.auto_filter.ref=sheet.dimensions


def pack(book):
    out=io.BytesIO()
    book.save(out)
    return out.getvalue()


def _simple_field_spec(key,col):
    if col in SIMPLE_FIELD_META:
        return SIMPLE_FIELD_META[col]
    inv={v:k for k,v in ALIASES.get(CATALOG[key]["sheet"],{}).items()}
    inv.update({"holiday_name":"event_name","holiday_type":"event_type","examination_name":"event_name","examination_type":"event_type"})
    real=inv.get(col,col)
    for f in CATALOG[key]["fields"]:
        if f["name"]==real:
            if col in ("end_date",):
                return f|{"optional":True}
            return f
    return {"name":col,"type":"text","optional":True}


def _export_simple_value(name,col,r,room_names,sec_names):
    if col=="max_weekly_hours":
        return _hours_from_minutes(r.get("max_weekly_minutes"))
    if col=="preferred_room":
        rid=r.get("preferred_room_id")
        return room_names.get(rid,rid) if rid else ""
    if col=="sections":
        ids=r.get("affected_section_ids") or ["ALL"]
        return ";".join("ALL" if v=="ALL" else sec_names.get(v,v) for v in ids)
    if col in ("holiday_name","examination_name"):
        return r.get("event_name")
    if col in ("holiday_type","examination_type"):
        return r.get("event_type")
    return r.get(col)


def _normalize_simple_row(sheet_title,key,raw):
    if sheet_title=="Faculty":
        out=dict(raw)
        hrs=out.pop("max_weekly_hours",None)
        if hrs not in (None,""):
            try:
                val=float(hrs)
                if val<=0:
                    raise ValueError
            except ValueError:
                raise ValueError("max_weekly_hours requires a positive number.")
            out["max_weekly_minutes"]=int(round(val*60))
        return normalize(key,out),{}
    if sheet_title=="Rooms_and_Labs":
        rname=str(raw.get("room_name") or "").strip()
        out=dict(raw)
        out["room_id"]=_slug(rname,"ROOM") if rname else ""
        out.setdefault("department_code","CSE")
        out.setdefault("shared_resource",False)
        return normalize(key,out),{"match_room_name":rname}
    if sheet_title=="Sections":
        sname=str(raw.get("section_name") or "").strip()
        pref=str(raw.get("preferred_room") or "").strip()
        out={
            "section_id":_slug(sname,"SEC") if sname else "",
            "academic_term_id":ACTIVE_TERM_SENTINEL,
            "department_code":"CSE",
            "semester_number":raw.get("semester_number"),
            "section_name":sname,
            "student_strength":raw.get("student_strength"),
            "preferred_room_id":None,
            "status":raw.get("status") or "Active",
        }
        return normalize(key,out),{"match_section_name":sname,"lookup_room":pref}
    if sheet_title=="Subjects":
        out=dict(raw)
        out.setdefault("department_code","CSE")
        return normalize(key,out),{}
    if sheet_title in ("Holidays","Examinations"):
        is_hol=sheet_title=="Holidays"
        name=str(raw.get("holiday_name" if is_hol else "examination_name") or "").strip()
        st=raw.get("start_date")
        en=raw.get("end_date")
        if en in (None,""):
            en=st
        sec_raw=raw.get("sections") if not is_hol else "ALL"
        secs=["ALL"] if sec_raw in (None,"") else [s.strip() for s in str(sec_raw).replace(",",";").split(";") if s.strip()]
        st_str=st.date().isoformat() if hasattr(st,"date") else str(st or "").strip()
        eid=_slug(f"{'HOL' if is_hol else 'EXM'}-{st_str}-{name}","EV")
        out={
            "event_id":eid,
            "academic_term_id":ACTIVE_TERM_SENTINEL,
            "event_name":name,
            "category":"Holiday" if is_hol else "Examination",
            "start_date":st,
            "end_date":en,
            "all_day":True,
            "affected_section_ids":["ALL"] if is_hol else secs,
            "blocks_regular_classes":True,
            "approval":"Approved",
            "event_type":raw.get("holiday_type" if is_hol else "examination_type") or ("Public Holiday" if is_hol else "Examination"),
        }
        return normalize(key,out),{"resolve_sections":not is_hol}
    return normalize(key,raw),{}


def workbook(which="master",data=None):
    if which not in SHEETS and which!="master":
        raise ValueError("Unknown template.")
    book=Workbook()
    instructions=book.active
    instructions.title="Instructions"
    instructions.append(["Acharya Smart Timetable AI","1.0"])
    instructions.append(["Dates","Use yyyy-mm-dd (e.g. 2026-09-14). End date can be left blank for single-day holidays or exams."])
    instructions.append(["Yes / No","Use Yes or No instead of true/false. Single-sheet uploads link automatically to the Active semester."])
    instructions.append(["Scope","List items separated by semicolons (;). Leave Sections blank or type ALL to apply to every section."])
    instructions.append(["Import","Upload under Excel import center -> Validate workbook -> Confirm import."])
    guide=book.create_sheet("Field_Guide")
    guide.append(["Sheet","Column","Type","Required","Allowed values or reference"])
    room_names={r["room_id"]:r["room_name"] for r in (data or {}).get("rooms",[])}
    sec_names={s["section_id"]:s["section_name"] for s in (data or {}).get("sections",[])}
    for name,key in SHEETS.items():
        if which not in ("master",name):
            continue
        sheet=book.create_sheet(name)
        simple_cols=SIMPLE_SHEETS.get(name) if which!="master" else None
        if simple_cols:
            sheet.append(simple_cols)
            for i,col in enumerate(simple_cols,1):
                spec=_simple_field_spec(key,col)
                letter=get_column_letter(i)
                sheet.column_dimensions[letter].width=max(20,len(col)+4)
                guide.append([name,col,spec["type"],not spec.get("optional") and "default" not in spec and col not in ("end_date",),spec.get("desc") or ", ".join(spec.get("options",[])) or spec.get("ref","")])
                values=spec.get("options",["Yes","No"] if spec["type"]=="bool" else [])
                if values:
                    rule=DataValidation(type="list",formula1='"'+",".join(values)+'"',allow_blank=bool(spec.get("optional")))
                    sheet.add_data_validation(rule)
                    rule.add(f"{letter}2:{letter}5001")
            for r in (data or {}).get(key,[]):
                if name in EVENTS and r["category"]!=EVENTS[name]:
                    continue
                line=[]
                for col in simple_cols:
                    spec=_simple_field_spec(key,col)
                    value=_export_simple_value(name,col,r,room_names,sec_names)
                    if value and spec["type"]=="date":
                        value=date.fromisoformat(str(value)[:10])
                    if value and spec["type"]=="time":
                        value=time.fromisoformat(str(value))
                    line.append(safe(value))
                sheet.append(line)
        else:
            fields=CATALOG[key]["fields"]
            aliases=ALIASES.get(name,{})
            sheet.append([aliases.get(f["name"],f["name"]) for f in fields])
            for i,f in enumerate(fields,1):
                letter=get_column_letter(i)
                sheet.column_dimensions[letter].width=max(18,len(f["name"])+2)
                guide.append([name,aliases.get(f["name"],f["name"]),f["type"],not f.get("optional") and "default" not in f,", ".join(f.get("options",[])) or f.get("ref")])
                values=f.get("options",["Yes","No"] if f["type"]=="bool" else [])
                if values:
                    rule=DataValidation(type="list",formula1='"'+",".join(values)+'"',allow_blank=bool(f.get("optional")))
                    sheet.add_data_validation(rule)
                    rule.add(f"{letter}2:{letter}5001")
            for r in (data or {}).get(key,[]):
                if name in EVENTS and r["category"]!=EVENTS[name]:
                    continue
                line=[]
                for f in fields:
                    value=r.get(f["name"])
                    if value and f["type"]=="date":
                        value=date.fromisoformat(value)
                    if value and f["type"]=="time":
                        value=time.fromisoformat(value)
                    line.append(safe(value))
                sheet.append(line)
        style(sheet)
    style(guide)
    for col,width in zip("ABCDE",(24,34,18,14,64)):
        guide.column_dimensions[col].width=width
    instructions.column_dimensions["A"].width=30
    instructions.column_dimensions["B"].width=110
    style(instructions)
    return pack(book)


def parse(content):
    errors=[]
    result=[]
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if len(archive.infolist())>300 or sum(i.file_size for i in archive.infolist())>32_000_000 or any("vbaproject" in i.filename.lower() for i in archive.infolist()):
                raise ValueError("Workbook exceeds limits or contains macros.")
        book=load_workbook(io.BytesIO(content),read_only=True,keep_links=False,data_only=False)
    except (zipfile.BadZipFile,KeyError,OSError):
        raise ValueError("Upload a valid XLSX workbook.")
    if "Instructions" not in book or book["Instructions"]["B1"].value!="1.0":
        raise ValueError("Template version is missing or unsupported.")
    seen=set()
    for sheet in book:
        if sheet.title in ("Instructions","Field_Guide"):
            continue
        key=SHEETS.get(sheet.title)
        if not key:
            errors.append(f"{sheet.title}: unknown sheet.")
            continue
        if sheet.max_column and sheet.max_column>80 or sheet.max_row and sheet.max_row>5001:
            raise ValueError("Maximum 5,000 rows and 80 columns per sheet.")
        records=sheet.iter_rows()
        headers=[c.value for c in next(records,())]
        expected=[f["name"] for f in CATALOG[key]["fields"]]
        aliases=ALIASES.get(sheet.title,{})
        inverse={label:field for field,label in aliases.items()}
        mapped=[inverse.get(h,h) for h in headers]
        older=[f for f in expected if f not in ("event_type","source_timezone","external_id","min_teaching_days")]
        simple=SIMPLE_SHEETS.get(sheet.title)
        is_simple=bool(simple and headers==simple)
        if not is_simple and mapped!=expected and mapped!=older:
            errors.append(f"{sheet.title}, row 1: expected columns "+", ".join(simple or expected))
            continue
        active_headers=headers if is_simple else mapped
        for num,line in enumerate(records,2):
            if num>5001 or len(result)>=10000:
                raise ValueError("Workbook exceeds the row limit.")
            if all(c.value is None for c in line):
                continue
            try:
                if any(c.data_type=="f" for c in line):
                    raise ValueError("Formulas are prohibited.")
                raw={h:c.value for h,c in zip(active_headers,line)}
                meta={}
                if is_simple:
                    r,meta=_normalize_simple_row(sheet.title,key,raw)
                else:
                    if sheet.title in EVENTS:
                        if raw.get("category") not in (None,EVENTS[sheet.title]):
                            raise ValueError("category conflicts with the sheet.")
                        raw["category"]=EVENTS[sheet.title]
                    r=normalize(key,raw)
                pk=(key,r[CATALOG[key]["pk"]])
                if pk in seen:
                    raise ValueError(f"Duplicate {pk[1]}.")
                seen.add(pk)
                item={"sheet":sheet.title,"row":num,"key":key,"data":r}
                if meta:
                    item["meta"]=meta
                result.append(item)
                if len(result)>10000:
                    raise ValueError("Workbook exceeds 10,000 records.")
            except ValueError as e:
                errors.append(f"{sheet.title}, row {num}: {e}")
                if len(errors)>=200:
                    return result,errors
    book.close()
    order=list(CATALOG)
    result.sort(key=lambda item:order.index(item["key"]))
    return result,errors


def _resolve_import_refs(c,records):
    terms=rows(c,"academic_terms")
    active_term=next((t["academic_term_id"] for t in terms if t["status"]=="Active"),terms[0]["academic_term_id"] if terms else None)
    room_by_name={r["room_name"].strip().lower():r["room_id"] for r in rows(c,"rooms")}
    room_by_id={r["room_id"] for r in rows(c,"rooms")}
    secs_in_term=[s for s in rows(c,"sections") if not active_term or s["academic_term_id"]==active_term]
    sec_by_name={s["section_name"].strip().lower():s["section_id"] for s in secs_in_term}
    sec_by_id={s["section_id"] for s in secs_in_term}
    resolved=[]
    for item in records:
        d=dict(item["data"])
        meta=item.get("meta") or {}
        if d.get("academic_term_id")==ACTIVE_TERM_SENTINEL:
            if not active_term:
                raise ValueError("No academic semester exists yet. Create an Academic semester first.")
            d["academic_term_id"]=active_term
        if item["key"]=="rooms":
            m_name=meta.get("match_room_name")
            if m_name and m_name.lower() in room_by_name:
                d["room_id"]=room_by_name[m_name.lower()]
            else:
                room_by_name[d["room_name"].strip().lower()]=d["room_id"]
                room_by_id.add(d["room_id"])
        if item["key"]=="sections":
            m_sec=meta.get("match_section_name")
            if m_sec and m_sec.lower() in sec_by_name:
                d["section_id"]=sec_by_name[m_sec.lower()]
            else:
                sec_by_name[d["section_name"].strip().lower()]=d["section_id"]
                sec_by_id.add(d["section_id"])
            pref=meta.get("lookup_room")
            if pref:
                rid=pref if pref in room_by_id else room_by_name.get(pref.lower())
                if not rid:
                    raise ValueError(f"preferred_room: unknown classroom '{pref}'.")
                d["preferred_room_id"]=rid
        if item["key"]=="calendar/events" and meta.get("resolve_sections"):
            mapped_secs=[]
            for tok in d.get("affected_section_ids") or ["ALL"]:
                if tok=="ALL" or tok in sec_by_id:
                    mapped_secs.append(tok)
                elif tok.lower() in sec_by_name:
                    mapped_secs.append(sec_by_name[tok.lower()])
                else:
                    raise ValueError(f"sections: unknown section '{tok}'.")
            d["affected_section_ids"]=mapped_secs
        resolved.append({"sheet":item["sheet"],"row":item["row"],"key":item["key"],"data":d})
    return resolved


@api.get("/templates")
def templates():
    return list(SHEETS)


@api.get("/templates/{name}/download")
def download(name:str,kind:Literal["blank","sample","current"]="blank"):
    with engine.connect() as c:
        data=dataset() if kind=="sample" else {k:rows(c,s["table"]) for k,s in CATALOG.items()} if kind=="current" else {}
    return attachment(workbook(name,data),("Acharya_Smart_Timetable_Master_Input" if name=="master" else name)+".xlsx",MIME)


@api.post("/imports/validate")
async def preview(file:UploadFile=File(...),mode:Literal["add","update","upsert"]="upsert",user=Depends(require_roles("admin"))):
    buf=await file.read(5_000_001)
    if len(buf)>5_000_000 or not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422,"Upload an XLSX workbook under 5 MB.")
    records,errors=parse(buf)
    if not records and not errors:
        errors.append("No records found.")
    with engine.begin() as c:
        serialize_writes(c)
        try:
            records=_resolve_import_refs(c,records)
        except ValueError as e:
            errors.append(str(e))
        trial=c.begin_nested()
        if not errors:
            for item in records:
                try:
                    with c.begin_nested():
                        save(c,item["key"],item["data"],mode)
                except (ValueError,IntegrityError) as e:
                    errors.append(f"{item['sheet']}, row {item['row']}: "+(str(e) if isinstance(e,ValueError) else "Duplicate or invalid relationship."))
                    if len(errors)>=200:
                        break
        trial.rollback()
        id=identifier()
        c.execute(tables()["imports"].insert().values(id=id,owner=user["username"],payload=records,errors=errors,mode=mode))
        return {"id":id,"count":len(records),"errors":errors,"preview":records[:50]}


@api.post("/imports/{id}/confirm")
def confirm(id:str,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        r=one(c,"imports",id)
        if r["owner"]!=user["username"] or r["errors"] or r["mode"]=="manual":
            raise HTTPException(409,"This import cannot be confirmed.")
        if not r["confirmed"]:
            for item in r["payload"]:
                save(c,item["key"],item["data"],r["mode"])
            t=tables()["imports"]
            c.execute(t.update().where(t.c.id==id).values(confirmed=True))
            audit(c,user["username"],"confirmed import",id)
        return {"count":len(r["payload"]),"confirmed":True}


@api.get("/imports/{id}/errors")
def error_report(id:str,user=Depends(identity)):
    with engine.connect() as c:
        r=one(c,"imports",id)
        if r["owner"]!=user["username"]:
            raise HTTPException(403)
        return attachment("\n".join(r["errors"]).encode(),"import-errors.txt","text/plain")
