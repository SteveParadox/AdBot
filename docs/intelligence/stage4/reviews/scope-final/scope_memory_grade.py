"""Independent grading of the public four-control memory diagnostic."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accounting import summarize  # noqa: E402
from cases import CASES  # noqa: E402
from pair import read  # noqa: E402
from scope_presence import locations  # noqa: E402

PANEL = {r.code: r for r in CASES if r.code in ("S01", "S20", "S21", "S40")}


def check_match(raw, registered):
    assert all(raw[key] == registered[key] for key in (
        "status", "quality", "complete", "outcome", "credited", "missing", "products", "semantic", "calls"))
    assert all(sorted(raw[key]) == sorted(registered[key]) for key in ("observed", "claims"))


def delivered(row, source, key):
    return any(t["names"][str(source)][key] for t in row["transmission"])


def single_arm(archive, reference, arm):
    rows = read(archive)
    baseline = read(reference / (arm + ".jsonl"))
    assert rows.keys() == PANEL.keys()
    details = {}
    counters = {"relevant": Counter(), "other": Counter()}
    jobs = []
    for code, case in PANEL.items():
        record = rows[code]
        assert record["arm"] == arm and record["revision"] == baseline[code]["revision"]
        assert record["fresh_conversation"]
        initial, repeated = record["original"], record["repeat"]
        check_match(initial, baseline[code])
        primary = [initial]
        if case.initial:
            check_match(record["preparation"], baseline[code]["initial"])
            primary.insert(0, record["preparation"])
        jobs.extend({**job, "code": code + "-" + phase}
                    for phase, job in (("preparation", record.get("preparation")), ("original", initial),
                                       ("repeat", repeated)) if job)
        details[code] = {}
        for source, item in enumerate(case.listings):
            bucket = "relevant" if source == 0 or code == "S01" else "other"
            original = [locations(case, r)["fields"][item.name] for r in primary]
            follow = locations(case, repeated)["fields"][item.name]
            flags = {
                "raw_product_observed": any(x["structured"] for x in original),
                "credited": any(x["cited"] for x in original),
                "in_facts": any(x["in_facts"] for x in original),
                "stored": any(x["in_semantic_rows"] for x in original),
                "fresh_research_hint": delivered(repeated, source, "research_hint"),
                "fresh_current_evidence": delivered(repeated, source, "current_evidence"),
                "fresh_in_facts": follow["in_facts"],
                "fresh_stored": follow["in_semantic_rows"],
                "fresh_answer_context": delivered(repeated, source, "prior_answer"),
                "fresh_product_names": delivered(repeated, source, "prior_names"),
            }
            details[code][item.name] = {"role": bucket, **flags}
            if case.initial:
                details[code][item.name]["budget_history"] = {
                    key: delivered(initial, source, key) for key in ("prior_answer", "prior_names", "research_hint")
                }
            counters[bucket].update(names=1, **{k: int(v) for k, v in flags.items()})
    assert len(jobs) == 9
    assert all(r["transmission"] and all(t["all_warned"] for t in r["transmission"]) for r in jobs)
    return {"arm": arm, "revision": rows["S01"]["revision"], "matched_worker_archive": True,
            "all_history_warned": True, "usage": summarize(jobs), "by_role": counters, "cases": details}


def evaluate(previous, current):
    return {
        label: {arm: single_arm(current / f"delivery-{label}-{arm}.ndjson", reference, arm)
                for arm in ("records", "prose")}
        for label, reference in (("before", previous), ("after", current))
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, sort_keys=True))
