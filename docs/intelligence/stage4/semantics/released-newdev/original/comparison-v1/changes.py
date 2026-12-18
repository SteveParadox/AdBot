"""Aggregate paired error counts by public method and stratum. No prompts are exported."""
from pathlib import Path
from collections import Counter
import json

here=Path(__file__).resolve().parent
root=here.parent

def read(p):
    return json.loads(p.read_text())

def tally(xs):
    return dict(sorted(Counter(xs).items()))

plan=read(here/"plan.json")
refs,cands=[{x["id"]:x for x in read(root/"attempts"/k/"worker-output.json")["rows"]} for k in plan["order"]]
cases=read(root/"development.json")
notes=read(root/"development.annotations.json")
records=[]
for c in cases:
    if c["operation"]!="semantic": continue
    key=c["id"]
    a,b=refs[key],cands[key]
    old,new = (v["prediction"]==c["truth"] for v in (a,b))
    status=("fixed" if new else "regressed") if old!=new else ("both_correct" if old else "both_incorrect")
    records.append({
        "truth":c["truth"], "status":status, "stratum":notes[key]["stratum"], "old":a["method"],
        "new":b["method"], "transition":a["method"]+" to "+b["method"],
        "old_answer":a["prediction"], "new_answer":b["prediction"]})
result={}
for outcome in ("fixed","regressed","both_incorrect","both_correct"):
    selected=[r for r in records if r["status"]==outcome]
    result[outcome]={"count":len(selected),"by_stratum":tally(r["stratum"] for r in selected),
        "by_truth":{k:tally(r["transition"] for r in selected if r["truth"]==k)
                for k in ("match","nonmatch","unknown")}}
for mod in ("old","new"):
    result[mod+"_methods"]={k:{"n":sum(r[mod]==k for r in records),
       "truth":tally(r["truth"] for r in records if r[mod]==k),
       "returned":tally(r[mod+"_answer"] for r in records if r[mod]==k)}
       for k in sorted({r[mod] for r in records})}
with (here/"method_changes.json").open("x") as f:
    json.dump(result,f,indent=2,sort_keys=True)
    f.write("\n")
print(result["fixed"])
print(result["regressed"])
print(result["new_methods"])
