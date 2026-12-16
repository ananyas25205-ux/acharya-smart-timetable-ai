import logging
import multiprocessing as mp
import time
from datetime import datetime,timezone
from sqlalchemy import select,text
from app.db import engine,tables,serialize_writes
from app.jobs import create_version
from app.solvers import run,cp_sat
from app.problem import Problem

log=logging.getLogger("worker")


def execute(j):
    opts=j["settings"]
    algorithms=["CP-SAT","Memetic","Genetic"] if opts["algorithm"] in ("Compare","Auto") else [opts["algorithm"]]
    runs=[]
    reference=None
    if opts["algorithm"]=="Compare" and len(algorithms)>1 and opts["mode"]=="adjusted":
        p=Problem(j["snapshot"],"weekly")
        reference=cp_sat(p,opts["seconds"]*.3,opts["seed"]) if not p.errors else ([],"PRECHECK_FAILED",[])
    for a in algorithms:
        sessions,metrics=run(j["snapshot"],opts["mode"],a,opts["seconds"],opts["seed"],opts["pinned"],opts["reference"],reference)
        metrics["comparison_group"]=opts.get("comparison_group")
        runs.append((a,sessions,metrics))
        if opts["algorithm"]=="Auto" and metrics["valid"]:
            break
    if opts["algorithm"]=="Auto" and runs:
        best=max(runs,key=lambda item:(
            bool(item[2]["valid"]),
            item[2]["scheduled_minutes"],
            -item[2]["hard_violations"],
            -item[2]["soft_penalty"],
        ))
        runs=[best]
    with engine.begin() as c:
        serialize_writes(c)
        t=tables()["generation_jobs"]
        if c.scalar(select(t.c.status).where(t.c.id==j["id"]))!="RUNNING":
            return
        summaries=[]
        for a,sessions,metrics in runs:
            vid=create_version(c,j,a,sessions,metrics,opts["parent"])
            summaries.append({"algorithm":a,"version":vid,"valid":metrics["valid"],"errors":metrics["errors"][:10],"native_status":metrics["native_status"]})
        if any(r["valid"] for r in summaries):
            status="COMPLETED_WITH_VALID_SOLUTION"
        elif any(r["native_status"]=="INFEASIBLE" for r in summaries):
            status="INFEASIBLE"
        elif any(r["native_status"]=="UNKNOWN" for r in summaries):
            status="TIMED_OUT"
        else:
            status="NO_VALID_SOLUTION_FOUND"
        c.execute(t.update().where(t.c.id==j["id"]).values(status=status,diagnostics=summaries,finished_at=datetime.now(timezone.utc)))


def cycle():
    t=tables()["generation_jobs"]
    with engine.connect() as guard:
        if not guard.scalar(text("select pg_try_advisory_lock(41790322)")):
            return False
        try:
            with engine.begin() as c:
                serialize_writes(c)
                c.execute(t.update().where(t.c.status=="RUNNING").values(status="QUEUED"))
                job=c.execute(select(t).where(t.c.status=="QUEUED").order_by(t.c.created_at).limit(1)).mappings().first()
                if not job:
                    return False
                c.execute(t.update().where(t.c.id==job["id"]).values(status="RUNNING",started_at=datetime.now(timezone.utc)))
            child=mp.get_context("spawn").Process(target=execute,args=(dict(job),))
            child.start()
            deadline=time.monotonic()+job["settings"]["seconds"]*(3 if job["settings"]["algorithm"] in ("Compare","Auto") else 1)+120
            while child.is_alive():
                child.join(0.5)
                with engine.connect() as c:
                    cancelled=c.scalar(select(t.c.status).where(t.c.id==job["id"]))=="CANCELLED"
                if cancelled or time.monotonic()>deadline:
                    child.terminate()
                    child.join()
                    break
            with engine.begin() as c:
                c.execute(t.update().where(t.c.id==job["id"],t.c.status=="RUNNING").values(status="FAILED",finished_at=datetime.now(timezone.utc),
                    diagnostics=[{"error":"Solver process did not finish. Check worker logs and resource limits."}]))
            return True
        finally:
            guard.execute(text("select pg_advisory_unlock(41790322)"))
            guard.commit()


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            if not cycle():
                time.sleep(1)
        except Exception:
            log.exception("Worker cycle failed")
            time.sleep(3)
