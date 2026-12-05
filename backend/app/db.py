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
url = os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg", username=os.getenv("POSTGRES_USER", "acharya"),
    password=os.environ.get("POSTGRES_PASSWORD"), host=os.getenv("POSTGRES_HOST", "db"),
    port=int(os.getenv("POSTGRES_PORT", "5432")), database=os.getenv("POSTGRES_DB", "acharya"))
engine = create_engine(url, pool_pre_ping=True)
CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text())
DEFAULTS = {"institution":"Acharya Institute of Technology","department":"Department of Computer Science and Engineering",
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
    result["weights"] = settings(conn)["weights"]
    return result


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def serialize_writes(conn):
    conn.execute(text("SELECT pg_advisory_xact_lock(41790321)"))


def audit(conn, actor, action, detail=""):
    conn.execute(tables()["audit_logs"].insert().values(actor=actor,action=action,detail=detail))
