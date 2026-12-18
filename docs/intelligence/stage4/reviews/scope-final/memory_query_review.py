"""Post-hoc relevance check of the *second* job in the existing history diagnostics."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_probe import SUBSEQUENT  # noqa: E402
from transfer_memory import FOLLOWUP  # noqa: E402


def review(root):
    questions = {**SUBSEQUENT, **FOLLOWUP}
    rows = []
    for stem in ("memory", "carryover"):
        rows.extend(map(json.loads, (root / (stem + ".jsonl")).read_text().splitlines()))
    assert len(rows) == 18 and len({row["code"] for row in rows}) == 18
    details = {}
    counts = Counter()
    groups = {}
    for row in rows:
        case, limit = row["code"].split("-")
        query = questions[case]
        observed = sorted(p["source"] for p in row["products"] if p["cited"])
        eligible = [p["source"] for p in row["products"] if p["source"] == 1 and p["bound"]]
        assert row["status"] == "completed" and not row["unexpected"] and row["sources"] == [0, 1]
        assert eligible == [1] and limit in {"600", "1800"}
        if observed == [1]:
            selection = "target_only"
        elif 0 in observed:
            selection = "off_topic_credited"
        else:
            selection = "target_missing"
        counts[selection] += 1
        groups.setdefault(query, set()).add(selection)
        details[row["code"]] = {
            "request": query, "selection": selection, "credited_sources": observed,
            "missing": row["missing"], "outcome": row["outcome"],
            "factual_sources": sorted({i for kind, _, sources in row["claims"] if kind == "fact" for i in sources}),
        }
    by_question = Counter(next(iter(outcomes)) if len(outcomes) == 1 else "mixed" for outcomes in groups.values())
    return {"attempts": len(rows), "distinct_questions": len(groups), "outcomes_by_attempt": counts,
            "outcomes_by_question": by_question, "details": details}


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2, sort_keys=True))
