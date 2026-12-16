"""Reproducible same-input comparison using the fictional four-section dataset."""
import json
import os
from pathlib import Path
import platform
import statistics
import threading
import time
import psutil
from app.db import ROOT,DEFAULTS,fingerprint
from app.scripts.seed_demo import dataset
from app.solvers import run,cp_sat
from app.problem import Problem


def benchmark():
    data=dataset()|{"weights":DEFAULTS["weights"]}
    runs=[]
    proc=psutil.Process()
    for mode in ("weekly","adjusted"):
        for seed in (31,47,83):
            reference=cp_sat(Problem(data,"weekly"),1,seed) if mode=="adjusted" else None
            for algo in ("CP-SAT","Genetic","Memetic"):
                peak=[proc.memory_info().rss]
                stop=threading.Event()
                def monitor():
                    while not stop.wait(.025):
                        peak[0]=max(peak[0],proc.memory_info().rss)
                thread=threading.Thread(target=monitor)
                thread.start()
                try:
                    _,m=run(data,mode,algo,3,seed,weekly_reference=reference)
                finally:
                    stop.set()
                    thread.join()
                runs.append({"mode":mode,"seed":seed,"algorithm":algo,"wall_s":m["seconds"],"cpu_s":m["cpu_seconds"],
                    "peak_process_mib":round(peak[0]/2**20,1),"status":m["native_status"],"valid":m["valid"],
                    "hard":m["hard_violations"],"penalty":m["soft_penalty"],"scheduled":m["scheduled_sessions"]})
    doc=Path(os.getenv("BENCHMARK_DIR",str(ROOT/"docs")))
    doc.mkdir(parents=True,exist_ok=True)
    limits={name:Path("/sys/fs/cgroup",name).read_text().strip() for name in ("cpu.max","memory.max") if Path("/sys/fs/cgroup",name).is_file()}
    (doc/"benchmark.json").write_text(json.dumps({"platform":platform.platform(),"cpu":platform.processor(),"logical_cpus":psutil.cpu_count(),
        "host_ram_gib":round(psutil.virtual_memory().total/2**30,1),"container_limits":limits,"snapshot":fingerprint(data),"runs":runs},indent=2),encoding="utf-8")
    lines=["# Measured solver performance","",platform.platform()+" · "+platform.processor(),
        "",f"Container limits: {limits}" if limits else "Native Windows process.","","Four synthetic sections, twelve requirements, three seeds per method and a three-second search budget per run. Wall time includes model construction. Peak resident memory samples include the interpreter and loaded libraries. Runs were sequential on the developer machine.","",
        "| Mode | Solver | Valid runs | Wall mean / median (s) | Penalty best / worst | Wall SD (s) | Peak MiB |","|---|---|---:|---:|---:|---:|---:|"]
    for mode in ("weekly","adjusted"):
        for a in ("CP-SAT","Genetic","Memetic"):
            rs=[r for r in runs if r["algorithm"]==a and r["mode"]==mode]
            wall=[r["wall_s"] for r in rs]
            penalties=[r["penalty"] for r in rs if r["valid"]]
            lines.append(f"| {mode} | {a} | {sum(r['valid'] for r in rs)}/3 | {statistics.mean(wall):.2f} / {statistics.median(wall):.2f} | {min(penalties) if penalties else '—'} / {max(penalties) if penalties else '—'} | {statistics.stdev(wall):.2f} | {max(r['peak_process_mib'] for r in rs)} |")
    (doc/"PERFORMANCE_REPORT.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("Measured",len(runs),"runs;",sum(r["valid"] for r in runs),"valid.")


if __name__=="__main__":
    benchmark()
