"""Postprocessing of exactly two frozen, isolated evaluations. No worker invocation."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import collections
import hashlib
import json
import math
import random
import statistics
from fractions import Fraction

from verify import validate, no_terms
from grade import parse, digest, require, attach, grade, ratio

def load(path):
    return parse(path.read_bytes())

def sha(path):
    return digest(path.read_bytes())

def emit(path, item):
    with path.open("x") as f:
        json.dump(item, f, indent=2, ensure_ascii=False, allow_nan=False, sort_keys=True)
        f.write("\n")

def tally(values):
    return dict(sorted(collections.Counter(values).items()))

def group(rows, field):
    result = collections.defaultdict(list)
    for r in rows:
        result[r[field]].append(r)
    return dict(sorted(result.items()))

def independent_f1(rows):
    # Recompute directly from per-label TP, FP, FN using exact rational arithmetic.
    def score_one(v):
        tp = sum(r["prediction"] == v == r["truth"] for r in rows)
        fp = sum(r["prediction"] == v != r["truth"] for r in rows)
        fn = sum(r["truth"] == v != r["prediction"] for r in rows)
        return Fraction(2*tp, 2*tp+fp+fn)
    return (score_one("match")+score_one("nonmatch"))/2

def verify_run(run, cases, notes, plan):
    where = ROOT / "attempts" / run
    planned = load(where / "request.json")
    receipt = load(where / "conclusion.json")
    evidence = load(where / "environment.json")
    transport = load(where / "transport.json")
    worker = load(where / "worker-output.json")
    answers = load(where / "answers.json")
    score = load(where / "score.json")
    require(receipt["status"]=="graded" and receipt["score_sha256"]==sha(where/"score.json"), "missing grade")
    require(score["predictions_sha256"] == sha(where/"answers.json"),"answers changed")
    require(score["stdout_sha256"] == sha(where/"worker-output.json"),"worker receipt changed")
    require(all(score[k]==v for record in (evidence,transport) for k,v in record.items()),"receipts disagree")
    require(planned["revision"] == score["revision"] == plan["revisions"][run] and
            score["app_tree"] == plan["app_trees"][run], "revision mismatch")
    require(planned["freeze_sha256"] == score["freeze_sha256"] == plan["bundle_sha256"] and
            planned["panel_sha256"] == score["panel_sha256"] == plan["panel_sha256"] and
            planned["projection_sha256"] == score["input_sha256"] == plan["projection_sha256"],"data drift")
    require(score["mode"]==planned["mode"]==plan["mode"] and
            score["image"]==planned["image"]==plan["image"] and
            score["asset"]["version"]==planned["asset_id"]==plan["asset_id"] and
            score["asset"]["hashes"]==planned["asset_hashes"],"resource drift")
    require(score["worker_sha256"]==sha(ROOT/"worker_limited.py") and
            score["evaluation_harness_sha256"]==sha(ROOT/"evaluate.py"),"grader drift")
    require(score["eligible_for_unseen_gate"] is False and score["exit_code"]==0,"invalid evaluation")
    require(answers == [dict(id=w["id"],prediction=w["prediction"]) for w in worker["rows"]],"raw output drift")
    metrics = worker["metrics"]
    require(metrics["network"]=="loopback_only" and metrics["model_provider"]=="disabled" and
            metrics["process_uid"]==1000 and sum(b["n"] for b in metrics["batches"])==len(cases) and
            max(b["n"] for b in metrics["batches"])<=64,"invalid worker")
    require(score["limits"]["network"]=="none" and score["limits"]["root_read_only"],"isolation missing")
    joined=attach(cases,notes,answers)
    checked=grade(joined)
    require(all(score[k]==v for k,v in checked.items()),"regrade mismatch")
    rows=[r for r in joined if r['mode']=='semantic']
    tasks=group(rows,"task")
    direct={k: independent_f1(g) for k,g in tasks.items()}
    require(all(abs(float(v)-score["by_task"][k]["balanced_f1"])<1e-14 for k,v in direct.items()),"manual F1")
    summary = score["summary"]
    primary = summary["primary_semantic_macro_f1"]["actual"]
    require(abs(float(statistics.mean(direct.values()))-primary)<1e-14,"manual macro")
    fp = [r for r in rows if r["prediction"]=="match"!=r["truth"]]
    fn = [r for r in rows if r["truth"]=="match"!=r["prediction"]]
    u = [r for r in rows if r["prediction"]=="unknown"!=r["truth"]]
    unresolved = [r for r in rows if r["truth"]=="unknown"!=r["prediction"]]
    controls = [r for r in rows if r["stratum"]=="generic_control"]
    zero = [r for r in rows if r["stratum"]=="paraphrase" and no_terms(r)]
    sub = {
        "revision": score["revision"], "score_sha256": receipt["score_sha256"],
        "summary": summary, "literal_ops": {k:score["by_mode"][k]["correct"] for k in ["exact_tag","exact_label"]},
        "positive_errors": {"count":len(fp),"truth":tally(r["truth"] for r in fp),
            "strata":tally(r["stratum"] for r in fp)},
        "missed_matches": {"count":len(fn),"predictions":tally(r["prediction"] for r in fn),
            "strata":tally(r["stratum"] for r in fn)},
        "wrong_abstentions": {"count":len(u),"truth":tally(r["truth"] for r in u),
            "strata":tally(r["stratum"] for r in u)},
        "unknown_overclaims": {"count":len(unresolved),"predictions":tally(r["prediction"] for r in unresolved),
            "strata":tally(r["stratum"] for r in unresolved)},
        "generic_controls":tally(r["prediction"] for r in controls),
        "no_shared_content_token_paraphrases":ratio(sum(r["prediction"]=="match" for r in zero),len(zero)),
        "objective_distribution":{"count":len(tasks), "mean":primary, "median":float(statistics.median(direct.values())),
             "minimum":float(min(direct.values())), "maximum":float(max(direct.values())),
             "at_least_090":sum(x>=Fraction(9,10) for x in direct.values()),
             "under_060":sum(x<Fraction(3,5) for x in direct.values())},
        "worker":metrics, "wall_seconds":score["elapsed_with_container_s"], "asset":score["asset"],
        "method_counts":tally(r["method"] for r in worker["rows"]),
        "cited":score["verbatim_evidence_count"],
    }
    current = load(HERE/(run+".isolation.json"))
    require(current["image"]==plan["image"] and current["network"]=="none" and
           current["user"]=="1000:1000" and current["readonly"] and len(current["binds"])==3 and
           all(b["readonly"] for b in current["binds"]), "live container attestation")
    sub["live_isolation"]=current
    sub["strata"]={k:{"n":len(g),"truth":tally(x["truth"] for x in g),
                     "pred":tally(x["prediction"] for x in g),
                     "accuracy":ratio(sum(x["truth"]==x["prediction"] for x in g),len(g))}
                  for k,g in group(rows,"stratum").items()}
    overlapping = [g for g in group(rows,"name").values() if len(g)>1 and
                   all(r["truth"]=="match" for r in g)]
    sub["all_overlap_positive"]=ratio(sum(all(r["prediction"]=="match" for r in g) for g in overlapping),len(overlapping))
    # Count supported cases of unchanged decisions across contrasting prompts.
    compared = [g for g in group(rows,"name").values() if {r["truth"] for r in g}=={"match","nonmatch"}]
    sub["same_verdict_on_opposite_truth"]=tally(g[0]["prediction"] for g in compared if len({r["prediction"] for r in g})==1)
    return sub, direct, rows

def diffs(old, new):
    changes = [new[k]-x for k,x in old.items()]
    return {"improved":sum(d>0 for d in changes),"regressed":sum(d<0 for d in changes),
            "tied":sum(d==0 for d in changes),"max_gain":float(max(changes)),"max_loss":float(min(changes)),
            "mean":float(statistics.mean(changes)),"median":float(statistics.median(changes))}

def transitions(old, new):
    require([r["id"] for r in old]==[r["id"] for r in new],"row alignment")
    pairs = list(zip(old,new,strict=True))
    return {
        "fixed":sum(a["prediction"]!=a["truth"]==b["prediction"] for a,b in pairs),
        "regressed":sum(a["prediction"]==a["truth"]!=b["prediction"] for a,b in pairs),
        "both_correct":sum(a["prediction"]==a["truth"]==b["prediction"] for a,b in pairs),
        "both_incorrect":sum(a["prediction"]!=a["truth"]!=b["prediction"] for a,b in pairs),
        "by_truth":{k:tally(a["prediction"]+"->"+b["prediction"] for a,b in pairs if a["truth"]==k)
            for k in ("match","nonmatch","unknown")}
    }

def main():
    require(sha(HERE / "plan.json")=="5a91cf665f51ffe39aa94f55b1f2b3cb91b3ed27b3bdbb85f70f0b4df2808786","plan")
    plan = load(HERE / "plan.json")
    cases, notes, _, _ = validate(plan["bundle_sha256"])
    (ref, a, rows_a), (cand, b, rows_b) = [verify_run(k,cases,notes,plan) for k in plan["order"]]
    require(ref["asset"]==cand["asset"] and ref["worker"]["libraries"]==cand["worker"]["libraries"],"resource drift")
    catalogs = {cat:sorted({r["task"] for r in values}) for cat,values in group(rows_a,"catalog").items()}
    require(len({r["domain"] for r in rows_a})==len(catalogs)==18,"domain count")
    da, db = [{k:statistics.mean(task[t] for t in tasks) for k,tasks in catalogs.items()} for task in [a,b]]
    for dist,model in [(da,ref),(db,cand)]:
        model["domain_distribution"] = {
            "n":len(dist), "mean":float(statistics.mean(dist.values())), "median":float(statistics.median(dist.values())),
            "minimum":float(min(dist.values())), "maximum":float(max(dist.values())),
            "at_least_090":sum(x>=Fraction(9,10) for x in dist.values()),
            "under_060":sum(x<Fraction(3,5) for x in dist.values())}
    r = random.Random(970121)
    values = [[float(b[t]-a[t]) for t in tasks] for tasks in catalogs.values()]
    draws = sorted(statistics.mean([x for n in values for x in r.choice(values)]) for _ in range(10_000))
    ti = diffs(a,b)
    ti["paired_catalog_percentile_95"]=[draws[250],draws[9749]]
    ti["seed"]=970121
    ti["draws"]=10_000
    result = {"reference":ref,"candidate":cand,"objective_changes":ti,
        "domain_changes":diffs(da,db),"semantic_transitions":transitions(rows_a,rows_b),
        "scope":plan["scope"], "plan_sha256":sha(HERE/"plan.json")}
    emit(HERE / "paired.json",result)
    emit(HERE / "domains.private.json", {k:{"reference":float(da[k]),"candidate":float(db[k])} for k in catalogs})
    print("Verified frozen isolated outputs, exact rational recomputation and paired summaries.")

if __name__ == "__main__":
    main()
