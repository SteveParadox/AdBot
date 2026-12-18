"""Compare two local runs of the independent factual checks by immutable case ID."""
import argparse
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path


PANELS = {
    "public": "22d4c4db1ef856fbcdbf5de2c1f0bf538dfba2f4f92390d48f08c624bf19acaf",
    "website": "5a708b39f279c9b207615f77261582b030bc7fbf595ecf8b6fe4dd0c1d028cb4",
    "route": "6db7b7277acea6eef82b340a129e6f79664a2120c71a4476d7106e3d16d4c529",
    "pair": "6c2889ae9f218dff0de312ee04bdf5e5255b1b3b983bfbbcc9c05cb2eb35fce5",
    "claims": "dffa1001d5368325388c1f3e644a6134ca37c734449f95fdd80f2781911788f5",
}


def wilson(count, total):
    z = 1.95996398454
    rate = count / total
    center = rate + z*z/(2*total)
    span = z * sqrt((rate*(1-rate) + z*z/(4*total))/total)
    return [round(v/(1+z*z/total), 4) for v in (center - span, center + span)]


def checked_row(expected, result):
    if (expected["key"] != result["key"] or result.get("error") or not result["checks"]
            or not all(result["checks"].values()) or type(result["complete"]) is not bool
            or result["expected_complete"] is not expected["expect"]):
        raise ValueError(f"Missing or inconsistent result for {expected['key']}")
    if result.get("quality") == "complete" and result["verification"].get("complete") is not True:
        raise ValueError("The completion field must be a boolean")
    verdict = result["complete"] is expected["expect"]
    if verdict != (result["judgment"] == "as_expected"):
        raise ValueError("Verdict drift")
    return {
        "complete": result["complete"], "status": result["status"], "outcome": result["outcome"],
        "correct": verdict, "simulated_calls": len(result["model"]),
        "reported_claims": len(result["claims"]), "observations": len(result["evidence"]),
        **{k: result[k] for k in ("as_fact", "as_active_memory", "site_partial_labeled", "claim_matches",
                                   "memory_matches") if k in result},
    }


def compare(name, before, after):
    rows = []
    for folder, arm in ((before, "before"), (after, "after")):
        data = (folder / f"{name}.expected.json").read_bytes()
        if sha256(data).hexdigest() != PANELS[name]:
            raise ValueError(f"Panel drift in {name}")
        expected = json.loads(data)
        if not rows:
            rows = [{"id": case["key"], "expected_complete": case["expect"]} for case in expected]
        raw = (folder / f"{name}.raw.jsonl").read_text().splitlines()
        for row, case, result in zip(rows, expected, map(json.loads, raw), strict=True):
            row[arm] = checked_row(case, result)
    out = {"expected_sha256": PANELS[name], "attempts_per_revision": len(rows),
           "unique_questions": len({case["question"] for case in expected}),
           "positive_controls": sum(r["expected_complete"] for r in rows)}
    for arm in ("before", "after"):
        score = sum(r[arm]["correct"] for r in rows)
        out[arm] = {"correct": score, "agreement_wilson_95": wilson(score, len(rows)),
                    "false_complete": sum(r[arm]["complete"] and not r["expected_complete"] for r in rows),
                    "false_partial": sum(not r[arm]["complete"] and r["expected_complete"] for r in rows),
                    "simulated_calls": sum(r[arm]["simulated_calls"] for r in rows)}
        if name == "claims":
            out[arm].update(fact_errors=sum(not r[arm]["claim_matches"] for r in rows),
                            memory_errors=sum(not r[arm]["memory_matches"] for r in rows),
                            partial_label_errors=sum(r[arm]["site_partial_labeled"] for r in rows))
    return {**out, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("before_sha")
    parser.add_argument("after_sha")
    args = parser.parse_args()
    report = {"before": args.before_sha, "after": args.after_sha, "provider_requests": 0,
              "inference_cost_usd": 0, "real_browser_actions": 0,
              "panels": {name: compare(name, args.before, args.after) for name in PANELS}}
    print(json.dumps(report, indent=2))
