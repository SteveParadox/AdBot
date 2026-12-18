"""Recompute public review statistics from captured raw files."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

def counts(rows):
    data={"attempts":len(rows),"unassessed":0,"accepted_positive":0,"positive":0,
          "false_accept":0,"adverse":0,"agreement":0,"unavailable_on_capture":0}
    for row in rows:
        if row.get("unsupported"):
            data["unassessed"]+=1
            continue
        expected, actual=row["expected_complete"], row["actual_complete"]
        assert type(expected) is bool and type(actual) is bool and row["pass"] is (expected==actual)
        data["agreement"]+=expected==actual
        if expected:
            data["positive"]+=1
            data["accepted_positive"]+=actual
        else:
            data["adverse"]+=1
            data["false_accept"]+=actual
        data["unavailable_on_capture"]+=row.get("reason")=="Unobserved or rejected at initial capture"
    return data

def read(folder, name):
    def load(kind):
        return json.loads((folder/f"{name}-{kind}.json").read_text())
    result={}
    rev=set()
    for kind in ("objective","agent","projection","strategy","checkpoint","routes"):
        data=load(kind)
        rev.add(data["revision"])
        if kind in {"objective","agent","projection"}:
            result[kind]=counts(data["rows"])
            if kind=="objective":
                result[kind]["checkpoint_replays"]=sum("replayed_quality" in r for r in data["rows"])
                result[kind]["checkpoint_mismatch"]=sum(r["replayed_quality"]!=r["quality"]
                     or not r["replayed_answer_unchanged"] for r in data["rows"] if "replayed_quality" in r)
        elif kind=="strategy":
            arms=defaultdict(list)
            for r in data["rows"]:
                arms["steps_"+str(r["max_steps"])+"_link_"+str(r["link"]).lower()].append(r)
            result[kind]={k:{"attempts":len(rows),"publishable":sum(r["publishable"] for r in rows),
                           "observations":sum(r["observer_reads"] for r in rows),
                           "synthetic_actions":sum(len(r["synthetic_actions"]) for r in rows),
                           "simulated_model_calls":sum(len(r["simulated_calls"]) for r in rows)}
                        for k,rows in sorted(arms.items())}
        elif kind=="routes":
            result["seed_route_disagreements"]=[r["id"] for r in data["rows"] if r["website_route"]!=r["initial_plan_route"]]
        else:
            result["tightening"]=data["tightening"]
            result["checkpoint"]=[{
                **{k:r[k] for k in ("record_count","changed_before_prepare","directory_bytes","iterations")},
                "memory_update_bytes":sum(row["json_bytes"]["total"] for row in r["stats"].values()),
                "memory_updates":sum(row["writes"]["total"] for row in r["stats"].values()),
                **{phase:{metric:{"median":round(v["median"],3),"p95":round(v["p95"],3)}
                    for metric,v in values.items() if metric.endswith("ms")}
                    for phase,values in r["stats"].items()},
            } for r in data["panels"]]
    assert len(rev)==1,rev
    result["revision"]=rev.pop()
    return result

if __name__=="__main__":
    raw=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent
    snapshots=sys.argv[2:] or ["main","verify-i1"]
    scripts={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob("*.py"))}
    print(json.dumps({"source_sha256":scripts,"snapshots":{n:read(raw,n) for n in snapshots}},indent=2))

