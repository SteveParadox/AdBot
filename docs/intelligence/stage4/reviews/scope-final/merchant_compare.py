"""Compare existing merchant trials after checking the archived input projections."""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accounting import summarize  # noqa: E402
from merchant_grade import evaluate  # noqa: E402
from pair import read  # noqa: E402


def projection(rows):
    return {
        code: {
            "request": row["submitted"], "sellers": row["sellers"], "source_text": sorted(row["observed"]),
            "offers": sorted((p["source"], p["input_amount"], p["unit"], p["condition"], p["stock"])
                             for p in row["products"]),
        } for code, row in rows.items()
    }


def compare(*folders):
    previous = None
    trials = []
    for folder in folders:
        path = folder / "merchant.ndjson"
        rows = read(path)
        snapshot = projection(rows)
        assert previous is None or previous == snapshot
        previous = snapshot
        grade = evaluate(path)
        assert all(r["exercised"] for r in grade["details"].values())
        details = grade["details"]
        trials.append({
            "revision": grade["revision"], **grade["counts"],
            "false_completions": sorted(k for k, v in details.items() if v["false_completion"]),
            "credit_mismatch": sorted(k for k, v in details.items() if not v["matched_eligibility"]),
            "excluded_in_fact_sources": sorted(
                k for k, v in details.items() if set(v["source_ids_in_facts"]) - set(v["eligible"])),
            "excluded_in_new_semantic_rows": sorted(
                k for k, v in details.items() if set(v["sellers_in_new_memory"]) - set(v["eligible"])),
            "job_usage": summarize(list(rows.values())),
        })
    encoded = json.dumps(previous, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return {"registered_requests": len(previous), "shared_projection_sha256": sha256(encoded).hexdigest(),
            "trials": trials}


if __name__ == "__main__":
    print(json.dumps(compare(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
