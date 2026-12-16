"""Round-trip a local synthetic database into a newly created scratch database."""
import os
import uuid
import json
from pathlib import Path
from sqlalchemy import create_engine,text,inspect,MetaData,select,func
from app.backups import create_backup
from app.db import engine,ROOT,snapshot
from app.scripts.restore import restore
from app.problem import Problem,validate


def counts(db):
    meta=MetaData()
    meta.reflect(db)
    with db.connect() as c:
        return {t.name:c.scalar(select(func.count()).select_from(t)) for t in meta.tables.values()}


if __name__=="__main__":
    if os.getenv("APP_ENV")!="development" or engine.url.host!="127.0.0.1":
        raise SystemExit("Restore drill requires an isolated loopback development database.")
    target="acharya_drill_"+uuid.uuid4().hex
    folder=ROOT/".runtime"/"backups"
    source_counts=counts(engine)
    record=create_backup(folder)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("CREATE DATABASE "+target))
    dest=create_engine(engine.url.set(database=target))
    try:
        restore(folder/record["name"],target)
        restored=counts(dest)
        with dest.connect() as c:
            migration=c.scalar(text("SELECT version_num FROM alembic_version"))
        assert restored==source_counts,"Restored row counts differ; run drill with writes paused."
        with dest.connect() as c:
            snap=snapshot(c,"DEMO-2027")
            p=Problem(snap)
            assert not p.errors
            from app.solvers import run
            _,metrics=run(snap,"weekly","CP-SAT",4,31)
            assert metrics["valid"]
        report={"tables_verified":len(restored),"rows_verified":sum(restored.values()),"migration":migration,"restored_sections":len(snap["sections"]),
                "restored_schedule_valid":metrics["valid"],"restored_schedule_sessions":metrics["scheduled_sessions"]}
        (ROOT/"docs"/"restore-drill.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(report)
    finally:
        dest.dispose()
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            c.execute(text("DROP DATABASE "+target))
