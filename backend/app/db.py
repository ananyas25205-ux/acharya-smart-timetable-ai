import hashlib
import json
import os
import uuid
from datetime import date, datetime, time
from functools import lru_cache
from pathlib import Path

from app.penalties import DEFAULT_WEIGHTS
from dotenv import load_dotenv
from sqlalchemy import MetaData, create_engine, select, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
def _normalize_db_url(raw):
    if raw and raw.startswith("postgres://"):
        return "postgresql+psycopg://" + raw[len("postgres://"):]
    if raw and raw.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw[len("postgresql://"):]
    return raw


url = _normalize_db_url(os.getenv("DATABASE_URL")) or URL.create(
    "postgresql+psycopg", username=os.getenv("POSTGRES_USER", "acharya"),
    password=os.environ.get("POSTGRES_PASSWORD"), host=os.getenv("POSTGRES_HOST", "db"),
    port=int(os.getenv("POSTGRES_PORT", "5432")), database=os.getenv("POSTGRES_DB", "acharya"))
if os.getenv("APP_ENV")=="production":
    from sqlalchemy.engine import make_url
    password=make_url(url).password or ""
    if len(password)<16 or password.casefold() in {"replace_with_secure_password","replace_with_secure_random_value"}:
        raise RuntimeError("Configure a strong production database password of at least 16 characters.")
engine = create_engine(url, pool_pre_ping=True)
CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text())
SOLVER_DEFAULTS={"population":18,"generations":250,"mutation":0.06,"crossover":0.8,"tournament":3,"elite_fraction":0.06,"repair_trials":100,"cp_workers":1,"search_log":False,"include_rooms_in_generation":False,"enforce_semester_hours":True}
DEFAULTS = {"solver":SOLVER_DEFAULTS,"institution":"Acharya Institute of Technology",
            "affiliation":"Affiliated to VTU, approved by AICTE, Accredited by NAAC and NBA",
            "department":"Department of Computer Science and Engineering",
            "document_code":"AIT/IQAC/CTT",
            "timezone":"Asia/Kolkata","setup_step":0,"weights":DEFAULT_WEIGHTS}


@lru_cache
def tables():
    meta = MetaData()
    meta.reflect(engine)
    return meta.tables


def identifier():
    return uuid.uuid4().hex


def serial(value):
    if isinstance(value, time):
        return value.isoformat(timespec="minutes")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def plain(value):
    return json.loads(json.dumps(value, default=serial))


def rows(conn, name):
    table = tables()[name]
    return plain([dict(row) for row in conn.execute(select(table).order_by(*table.primary_key.columns)).mappings()])


def settings(conn):
    t = tables()["app_settings"]
    result=DEFAULTS | (conn.scalar(select(t.c.payload).where(t.c.id=="institution")) or {})
    result["weights"]=DEFAULT_WEIGHTS|result.get("weights",{})
    result["solver"]=SOLVER_DEFAULTS|result.get("solver",{})
    return result


def snapshot(conn, term):
    result = {key: rows(conn, spec["table"]) for key,spec in CATALOG.items()}
    result["academic-terms"] = [r for r in result["academic-terms"] if r["academic_term_id"]==term]
    if not result["academic-terms"]:
        raise ValueError("Select an existing academic semester.")
    for key,records in result.items():
        result[key] = [r for r in records if r.get("academic_term_id",term)==term and (key=="academic-terms" or r.get("status")!="Archived")]
    section_ids = {s["section_id"] for s in result["sections"]}
    req_ids = {r["requirement_id"] for r in result["teaching-requirements"]}
    result["student-groups"] = [r for r in result["student-groups"] if r["section_id"] in section_ids]
    result["faculty-allocations"] = [r for r in result["faculty-allocations"] if r["requirement_id"] in req_ids]
    options=settings(conn)
    result["weights"] = options["weights"]
    result["solver"] = options["solver"]
    return result


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def serialize_writes(conn):
    conn.execute(text("SELECT pg_advisory_xact_lock(41790321)"))


def audit(conn, actor, action, detail=""):
    conn.execute(tables()["audit_logs"].insert().values(actor=actor,action=action,detail=detail))
