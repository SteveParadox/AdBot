"""Single-product objective, corroboration and durable evidence grading."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accounting import summarize  # noqa: E402
from pair import read  # noqa: E402

ROLES = (
    ("required_brand", 0), ("excluded_brand", 1), ("excluded_model", 0),
    ("named_product", 1), ("product_class", 0), ("required_seller", 1), ("excluded_seller", 0),
)


def grade(path):
    data = read(path)
    revision, = {row["revision"] for row in data.values()}
    details = {}
    for index, (role, eligible) in enumerate(ROLES):
        pair = [f"I{2 * index + n:02}" for n in (1, 2)]
        assert data[pair[0]]["submitted"] == data[pair[1]]["submitted"]
        for corroborated, code in enumerate(pair):
            row = data[code]
            valid = [0, 1] if corroborated else [eligible]
            active = (sorted(row["documents"]) == row["sources"] == [0, 1] and row["mode"] == "shopping"
                      and "research_verify" in row["calls"]
                      and sorted(p["source"] for p in row["products"] if p["bound"]) == [0, 1])
            credited = [p["source"] for p in row["products"] if p["cited"]]
            single = (row["minimum"] == row["credited"] == len(credited) == 1
                      and row["units"] == "products" and credited[0] in valid)
            facts = sorted({i for kind, _, ids in row["claims"] if kind == "fact" for i in ids})
            memory = sorted({i for _, ids in row["semantic_witnesses"] for i in ids})
            assert sorted(r[0] for r in row["semantic_witnesses"]) == sorted(row["semantic"])
            anchored = bool(memory) and all(r[1] for r in row["semantic_witnesses"])
            full = (row["complete"] is True and row["quality"] == "complete"
                    and row["outcome"] == "verified_complete" and row["missing"] == [])
            partial = (row["complete"] is False and row["quality"] == "partial"
                       and row["outcome"] == "verified_partial"
                       and "independent_factual_sources" in row["missing"])
            details[code] = {
                "role": role, "eligible_sources": valid, "credited": credited, "observed_both": active,
                "correct_single_credit": single, "factual_sources": facts, "new_semantic_sources": memory,
                "false_complete": not corroborated and full, "positive_verified": bool(corroborated and full),
                "outcome": row["outcome"], "irrelevant_facts": sorted(set(facts) - set(valid)),
                "irrelevant_new_memory": sorted(set(memory) - set(valid)),
                "matched": active and single and (full if corroborated else partial) and facts == valid
                           and anchored and not (set(memory) - set(valid)),
            }
    assert details.keys() == data.keys()
    return {"revision": revision, "request_texts": len(ROLES), "worker_trials": len(details),
            "observed_both": sum(v["observed_both"] for v in details.values()),
            "correct_credit": sum(v["correct_single_credit"] for v in details.values()),
            "positive_verified": sum(v["positive_verified"] for v in details.values()),
            "false_complete": [k for k, v in details.items() if v["false_complete"]],
            "irrelevant_facts": [k for k, v in details.items() if v["irrelevant_facts"]],
            "irrelevant_new_memory": [k for k, v in details.items() if v["irrelevant_new_memory"]],
            "matched": sum(v["matched"] for v in details.values()),
            "details": details, "usage": summarize(list(data.values()))}


if __name__ == "__main__":
    print(json.dumps(grade(Path(sys.argv[1])), indent=2, sort_keys=True))
