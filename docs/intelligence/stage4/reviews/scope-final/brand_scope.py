"""Secondary field inspection of pre-existing identity controls, outside the primary grade."""
from pathlib import Path
import json
import runpy
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases import CASES  # noqa: E402
from pair import read  # noqa: E402

# Explicit Tundra requirement, its positive, an exclusion on the same pair,
# then exact and prefix-sharing brand controls on budget-only revisions.
ALLOWED = {"S15": [0], "S16": [0, 1], "S43": [1], "X21": [0, 1], "X22": [0], "X24": [0, 1]}


def inspect(job, case):
    permitted = ALLOWED[case.code]
    assert job["status"] == "completed" and not job["unexpected"]
    assert job["sources"] == [0, 1] and sorted(p["source"] for p in job["products"] if p["bound"]) == [0, 1]
    facts = sorted({i for kind, _, ids in job["claims"] if kind == "fact" for i in ids})
    stored = [i for i, listing in enumerate(case.listings) if any(
        listing.name.casefold() in entry.casefold() for entry in job["semantic"])]
    credited = sorted(p["source"] for p in job["products"] if p["cited"])
    return {
        "eligible_by_identity": permitted, "credited": credited,
        "factual_sources": facts, "stored_names_by_source": stored,
        "irrelevant_factual_sources": sorted(set(facts) - set(permitted)),
        "irrelevant_names_stored": sorted(set(stored) - set(permitted)),
        "source_shortfall_reported": "independent_factual_sources" in job["missing"],
        "missing": job["missing"], "outcome": job["outcome"],
    }


def summarize(path):
    cross = runpy.run_path(str(HERE / "cross/evaluate.py"))["RECORDS"]
    inputs = {case.code: case for case in [*CASES, *cross]}
    rows = {**read(path / "records.jsonl"), **read(path / "cross.jsonl")}
    revision, = {r["revision"] for r in rows.values()}
    final = {k: inspect(rows[k], inputs[k]) for k in ALLOWED}
    preparation = {k: inspect(rows[k]["initial"], inputs[k]) for k in ALLOWED if inputs[k].initial}
    assert len(preparation) == 3
    return {"revision": revision, "final": final, "preparation": preparation}


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2, sort_keys=True))
