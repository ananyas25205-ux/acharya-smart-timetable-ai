import io
import zipfile
from typing import Literal
from datetime import date,datetime,time
from openpyxl import Workbook,load_workbook
from fastapi import APIRouter,Depends,File,UploadFile,HTTPException
from app.auth import require_roles
from app.db import engine,tables,identifier,serialize_writes,snapshot,fingerprint,audit
from app.jobs import one,create_version,current_protected
from app.problem import Problem,validate
from app.calendar_engine import minute
from app.workbooks import pack,style,safe,attachment,MIME
from app.records import parse_field

api=APIRouter(prefix="/manual-timetables",dependencies=[Depends(require_roles("admin"))])
COLUMNS=["session_id","requirement_id","day","start_time","end_time","room_id","faculty_ids","locked","completed"]


def workbook(sessions=()):
    book=Workbook()
    sheet=book.active
    sheet.title="Existing_Timetable"
    sheet.append(COLUMNS)
    for s in sessions:
        def clock(n):
            return time(n//60,n%60)
        sheet.append([safe(s["session_id"]),safe(s["requirement_id"]),date.fromisoformat(s["day"]),clock(s["start_min"]),
            clock(s["end_min"]),safe(s["room_id"]),safe(s["faculty_ids"]),s["locked"],s["completed"]])
    style(sheet)
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width=max(18,len(str(column[0].value))+2)
    instructions=book.create_sheet("Instructions")
    instructions.append(["Manual timetable","1.0"])
    instructions.append(["day","Use the real date. For a normal week, use the Monday-through-Sunday week containing first_day."])
    instructions.append(["faculty_ids","Separate multiple eligible team members with semicolons."])
    instructions.column_dimensions["A"].width=25
    instructions.column_dimensions["B"].width=100
    return pack(book)


@api.get("/template")
def template():
    return attachment(workbook(),"Existing_Timetable.xlsx",MIME)


def decode(buf):
    try:
        with zipfile.ZipFile(io.BytesIO(buf)) as archive:
            if sum(x.file_size for x in archive.infolist())>32_000_000 or len(archive.infolist())>100:
                raise ValueError("Workbook exceeds the expanded size limit.")
        book=load_workbook(io.BytesIO(buf),read_only=True,data_only=False,keep_links=False)
    except (zipfile.BadZipFile,OSError,KeyError):
        raise ValueError("Invalid XLSX file.")
    if "Existing_Timetable" not in book or "Instructions" not in book or book["Instructions"]["B1"].value!="1.0":
        raise ValueError("Download the current Existing_Timetable workbook.")
    sheet=book["Existing_Timetable"]
    if sheet.max_column!=len(COLUMNS) or sheet.max_row>10001:
        raise ValueError("Unexpected columns or more than 10,000 sessions.")
    lines=sheet.iter_rows()
    if [c.value for c in next(lines)]!=COLUMNS:
        raise ValueError("Invalid Existing_Timetable headers.")
    result=[]
    for i,line in enumerate(lines,2):
        if not any(c.value is not None for c in line):
            continue
        if i>10001 or any(c.data_type=="f" for c in line):
            raise ValueError(f"Existing_Timetable row {i}: row limit or formula error.")
        r={key:c.value for key,c in zip(COLUMNS,line)}
        def field(key,kind):
            return parse_field({"name":key,"type":kind},r[key])
        try:
            result.append(dict(session_id=field("session_id","id"),requirement_id=field("requirement_id","id"),day=field("day","date"),
                start_min=minute(field("start_time","time")),end_min=minute(field("end_time","time")),room_id=field("room_id","id"),
                faculty_ids=field("faculty_ids","list"),locked=field("locked","bool"),completed=field("completed","bool"),recovery=False))
        except ValueError as e:
            raise ValueError(f"Existing_Timetable row {i}: {e}") from e
    book.close()
    return result


@api.post("/preview")
async def preview(term:str,mode:Literal["weekly","semester"],file:UploadFile=File(...),user=Depends(require_roles("admin"))):
    buf=await file.read(5_000_001)
    if len(buf)>5_000_000 or not (file.filename or "").lower().endswith(".xlsx"):
        raise ValueError("Choose an XLSX workbook up to 5 MB.")
    sessions=decode(buf)
    with engine.begin() as c:
        data=snapshot(c,term)
        p=Problem(data,mode,current_protected(c,term,mode))
        report=validate(p,sessions)
        id=identifier()
        payload={"term":term,"mode":mode,"sessions":sessions}
        c.execute(tables()["imports"].insert().values(id=id,owner=user["username"],payload=payload,errors=report["errors"],mode="manual"))
    return {"id":id,"count":len(sessions),"errors":report["errors"],"preview":sessions[:30]}


@api.post("/{id}/confirm")
def confirm(id:str,user=Depends(require_roles("admin"))):
    with engine.begin() as c:
        serialize_writes(c)
        item=one(c,"imports",id)
        if item["mode"]!="manual" or item["owner"]!=user["username"] or item["errors"]:
            raise HTTPException(409,"This preview cannot be confirmed.")
        payload=item["payload"]
        if item["confirmed"]:
            return {"id":payload["version"]}
        term,mode=payload["term"],payload["mode"]
        data=snapshot(c,term)
        protected=current_protected(c,term,mode)
        report=validate(Problem(data,mode,protected),payload["sessions"])
        if not report["valid"]:
            raise HTTPException(409,report["errors"])
        opts={"mode":mode,"pinned":protected,"reference":[]}
        j={"id":identifier(),"academic_term_id":term,"settings":opts}
        report.update(native_status="MANUAL_VALIDATED",convergence=[],seed=None,seconds=None)
        c.execute(tables()["generation_jobs"].insert().values(**j,owner=user["username"],status="COMPLETED_WITH_VALID_SOLUTION",snapshot=data,input_hash=fingerprint(data)))
        vid=create_version(c,j,"Manual",payload["sessions"],report)
        t=tables()["imports"]
        c.execute(t.update().where(t.c.id==id).values(confirmed=True,payload=payload|{"version":vid}))
        audit(c,user["username"],"imported manual timetable",vid)
        return {"id":vid}
