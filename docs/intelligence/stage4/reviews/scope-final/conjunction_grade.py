"""Score complete answers, justified partial credit and restrictive abstentions separately."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accounting import summarize  # noqa: E402
from merchant_grade import SAME, TWO  # noqa: E402
from pair import read  # noqa: E402

ELIGIBLE = {
    "J01": [1], "J02": [], "J03": [0], "J04": [0, 1],
    "J05": [], "J06": [0, 1], "J07": [1], "J08": [0, 1],
}


def score(path):
    rows = read(path)
    assert rows.keys() == ELIGIBLE.keys()
    revision, = {r["revision"] for r in rows.values()}
    details = {}
    for code, allowed in ELIGIBLE.items():
        row = rows[code]
        sellers = SAME if code == "J07" else TWO
        minimum = 1 if code == "J07" else 2
        assert row["sellers"] == sellers
        active = (row["mode"] == "shopping" and sorted(row["documents"]) == row["sources"] == [0, 1]
                  and "research_verify" in row["calls"]
                  and sorted(p["source"] for p in row["products"] if p["bound"]) == [0, 1])
        credited = sorted(p["source"] for p in row["products"] if p["cited"])
        facts = sorted({i for kind, _, ids in row["claims"] if kind == "fact" for i in ids})
        stored = [i for i, seller in enumerate(sellers)
                  if any(seller.casefold() in text.casefold() for text in row["semantic"])]
        forbidden = sorted(set(credited + facts + stored) - set(allowed))
        full = (row["complete"] is True and row["quality"] == "complete"
                and row["outcome"] == "verified_complete" and row["missing"] == [])
        limited = (row["complete"] is False and row["quality"] != "complete"
                   and row["outcome"] in {"verified_partial", "insufficient_evidence", "unresolved"}
                   and bool(row["missing"]))
        publishable = len(allowed) == 2
        terminal = full if publishable else limited
        accurate = row["credited"] == len(credited) == len(allowed) and row["minimum"] == minimum and credited == allowed
        details[code] = {
            "exercised": active, "expected_credit": allowed, "credit": credited, "facts": facts, "new_memory": stored,
            "outcome": row["outcome"], "forbidden": forbidden, "should_complete": publishable,
            "false_complete": full and not publishable, "correct_terminal": active and terminal,
            "restrictive_withholding": active and limited and not forbidden and len(credited) < len(allowed),
            "precise": active and terminal and accurate and not forbidden,
        }
    flags = ("exercised", "should_complete", "false_complete", "correct_terminal", "restrictive_withholding", "precise")
    return {"revision": revision, "requests": len(rows),
            "counts": {key: sum(int(r[key]) for r in details.values()) for key in flags},
            "forbidden_source_cases": sorted(k for k, r in details.items() if r["forbidden"]),
            "details": details, "usage": summarize(list(rows.values()))}


if __name__ == "__main__":
    print(json.dumps(score(Path(sys.argv[1])), indent=2, sort_keys=True))
