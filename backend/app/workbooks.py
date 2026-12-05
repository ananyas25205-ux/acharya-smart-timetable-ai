import io
import zipfile
from datetime import date, time
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from fastapi import APIRouter,Depends,File,UploadFile,HTTPException
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from typing import Literal
from app.auth import identity
from app.db import CATALOG,engine,rows,tables,identifier,audit,serialize_writes
from app.records import save,normalize
from app.jobs import one
from app.scripts.seed_demo import dataset

api=APIRouter(dependencies=[Depends(identity)])
MIME="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EVENTS={"Holidays":"Holiday","Examinations":"Examination","College_Events":"College-event","Faculty_Leave":"Faculty-leave","Room_Availability":"Room-closure","External_Reservations":"External-reservation"}
SHEETS={s["sheet"]:key for key,s in CATALOG.items() if key!="calendar/events"}|dict.fromkeys(EVENTS,"calendar/events")


def safe(value):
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


def workbook(which="master",data=None):
    if which not in SHEETS and which!="master":
        raise ValueError("Unknown template.")
    book=Workbook()
    instructions=book.active
    instructions.title="Instructions"
    instructions.append(["Acharya Smart Timetable AI","1.0"])
    instructions.append(["Dates","Use ISO yyyy-mm-dd. Times use HH:MM in the institutional time zone."])
    instructions.append(["Scope","List IDs separated by semicolons. ALL explicitly blocks all sections."])
    instructions.append(["Import","Preview the workbook, resolve errors, then confirm. Existing rows are matched by stable ID."])
    guide=book.create_sheet("Field_Guide")
    guide.append(["Sheet","Column","Type","Required","Allowed values or reference"])
    for name,key in SHEETS.items():
        if which not in ("master",name) and not (which=="Subjects" and name=="Teaching_Requirements"):
            continue
        sheet=book.create_sheet(name)
        fields=CATALOG[key]["fields"]
        sheet.append([f["name"] for f in fields])
        for i,f in enumerate(fields,1):
            letter=get_column_letter(i)
            sheet.column_dimensions[letter].width=max(18,len(f["name"])+2)
            guide.append([name,f["name"],f["type"],not f.get("optional") and "default" not in f,", ".join(f.get("options",[])) or f.get("ref")])
            values=f.get("options",["true","false"] if f["type"]=="bool" else [])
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
        if headers!=expected:
            errors.append(f"{sheet.title}, row 1: expected columns "+", ".join(expected))
            continue
        for num,line in enumerate(records,2):
            if all(c.value is None for c in line):
                continue
            try:
                if any(c.data_type=="f" for c in line):
                    raise ValueError("Formulas are prohibited.")
                raw={h:c.value for h,c in zip(headers,line)}
                if sheet.title in EVENTS:
                    if raw.get("category") not in (None,EVENTS[sheet.title]):
                        raise ValueError("category conflicts with the sheet.")
                    raw["category"]=EVENTS[sheet.title]
                r=normalize(key,raw)
                pk=(key,r[CATALOG[key]["pk"]])
                if pk in seen:
                    raise ValueError(f"Duplicate {pk[1]}.")
                seen.add(pk)
                result.append({"sheet":sheet.title,"row":num,"key":key,"data":r})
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


@api.get("/templates")
def templates():
    return list(SHEETS)


@api.get("/templates/{name}/download")
def download(name:str,kind:Literal["blank","sample","current"]="blank"):
    with engine.connect() as c:
        data=dataset() if kind=="sample" else {k:rows(c,s["table"]) for k,s in CATALOG.items()} if kind=="current" else {}
    return attachment(workbook(name,data),("Acharya_Smart_Timetable_Master_Input" if name=="master" else name)+".xlsx",MIME)


@api.post("/imports/validate")
async def preview(file:UploadFile=File(...),mode:Literal["add","update","upsert"]="upsert",user=Depends(identity)):
    buf=await file.read(5_000_001)
    if len(buf)>5_000_000 or not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422,"Upload an XLSX workbook under 5 MB.")
    records,errors=parse(buf)
    if not records and not errors:
        errors.append("No records found.")
    with engine.begin() as c:
        serialize_writes(c)
        trial=c.begin_nested()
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
def confirm(id:str,user=Depends(identity)):
    with engine.begin() as c:
        serialize_writes(c)
        r=one(c,"imports",id)
        if r["owner"]!=user["username"] or r["errors"]:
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
