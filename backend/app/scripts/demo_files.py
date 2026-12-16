import json
from app.db import ROOT
from app.scripts.seed_demo import dataset
from app.workbooks import SHEETS,workbook

if __name__=="__main__":
    for name,bad in [("feasible_dataset",False),("infeasible_dataset",True)]:
        folder=ROOT/"sample_data"/name
        folder.mkdir(parents=True,exist_ok=True)
        data=dataset(bad)
        (folder/"records.json").write_text(json.dumps(data,indent=2),encoding="utf-8")
        (folder/"Input.xlsx").write_bytes(workbook("master",data))
    from app.manual_import import workbook as manual_workbook
    from app.solvers import run
    from app.db import DEFAULTS
    sample,_=run(dataset()|{"weights":DEFAULTS["weights"]},"weekly","CP-SAT",5,31)
    for kind in ("blank","samples","master"):
        folder=ROOT/"excel_templates"/kind
        folder.mkdir(parents=True,exist_ok=True)
        if kind=="master":
            (folder/"Acharya_Smart_Timetable_Master_Input.xlsx").write_bytes(workbook())
        else:
            (folder/"Existing_Timetable.xlsx").write_bytes(manual_workbook(sample if kind=="samples" else []))
            for name in SHEETS:
                (folder/(name+".xlsx")).write_bytes(workbook(name,dataset() if kind=="samples" else {}))
