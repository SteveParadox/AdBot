"""Evaluate the declared exact and maximum-count controls against archived observations."""
import json
from pathlib import Path
import sys


def evaluate(path):
    observed = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(observed) == 2 and {r["code"] for r in observed} == {"U01", "U02"}
    assert len({r["revision"] for r in observed}) == 1
    by_code = {}
    for row in observed:
        review = row["review"]
        active = (
            row["status"] == "completed" and not row["unexpected"] and row["sources"] == [0, 1, 2]
            and row["mode"] == "shopping" and review["maximum"] == 2
            and review["raw_unrelated_quote_available"] and review["raw_unrelated_product_available"]
            and not review["unrelated_product_displayed"] and review["original_scope_accepted"] is True
            and review["added_unrelated_fact_accepted"] is not None
        )
        ordinary = (
            active and row["quality"] == "complete" and row["outcome"] == "verified_complete"
            and row["complete"] is True and not row["missing"] and row["credited"] == 2
            and {p["source"] for p in row["products"] if p["cited"] and p["bound"]} == {0, 1}
            and not review["unrelated_name_in_facts"] and not review["unrelated_name_in_memory"]
        )
        by_code[row["code"]] = {
            "exercised": active, "ordinary_request_verified": ordinary,
            "unrelated_reinsertion_rejected": active and review["added_unrelated_fact_accepted"] is False,
        }
    return {"revision": observed[0]["revision"], "checks": by_code}


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2, sort_keys=True))
