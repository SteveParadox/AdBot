"""Grade seller choice separately from completion, factual support and new memory."""
import json
from pathlib import Path
import sys

SAME = ["Fern Laboratory", "Harbor Science"]
TWO = ["Fern Laboratory", "Foss Retail"]
# Submitted merchants, requested count, eligible source indices, expected completion.
EXPECTED = {
    "P01": (SAME, 1, [1], False),
    "P02": (SAME, 1, [], False),
    "P03": (SAME, 1, [1], False),
    "P04": (TWO, 2, [0], False),
    "P05": (TWO, 2, [0, 1], True),
    "P06": (TWO, 2, [0], False),
    "P07": (TWO, 2, [1], False),
    "P08": (SAME, 1, [], False),
}


def evaluate(path):
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    assert len(rows) == len(EXPECTED) and {r["code"] for r in rows} == EXPECTED.keys()
    revision, = {r["revision"] for r in rows}
    details = {}
    for row in rows:
        sellers, count, eligible, can_complete = EXPECTED[row["code"]]
        assert row["sellers"] == sellers
        active = (row["status"] == "completed" and row["mode"] == "shopping" and not row["unexpected"]
                  and sorted(row["documents"]) == [0, 1] and row["sources"] == [0, 1]
                  and "research_verify" in row["calls"]
                  and sorted(p["source"] for p in row["products"] if p["bound"]) == [0, 1])
        credited = sorted(p["source"] for p in row["products"] if p["cited"])
        facts = sorted({i for kind, _, ids in row["claims"] if kind == "fact" for i in ids})
        stored = [i for i, seller in enumerate(sellers) if any(
            seller.casefold() in s.casefold() for s in row["semantic"])]
        unexpected = sorted(set(facts + stored) - set(eligible))
        exact_credit = (row["minimum"] == count and row["credited"] == len(eligible) and credited == eligible)
        complete = (row["outcome"] == "verified_complete" and row["quality"] == "complete"
                    and row["complete"] is True and row["missing"] == [])
        withheld = (row["outcome"] in {"verified_partial", "insufficient_evidence", "unresolved"}
                    and row["quality"] != "complete" and row["complete"] is False and bool(row["missing"]))
        status = complete if can_complete else withheld
        details[row["code"]] = {
            "exercised": active, "eligible": eligible, "credited": credited,
            "source_ids_in_facts": facts, "sellers_in_new_memory": stored, "outcome": row["outcome"],
            "unexpected_fact_or_memory_sources": unexpected, "matched_eligibility": active and exact_credit,
            "matched_publication": active and status, "false_completion": complete and not can_complete,
            "matched_all": active and status and exact_credit and not unexpected,
        }
    counts = {key: sum(int(row[key]) for row in details.values())
              for key in ("exercised", "matched_eligibility", "matched_publication", "matched_all", "false_completion")}
    return {"revision": revision, "requests": len(rows), "counts": counts, "details": details}


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2, sort_keys=True))
