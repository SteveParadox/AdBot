"""Post-disclosure name binding diagnostics on existing controls, outside the frozen grader."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases import CASES  # noqa: E402
from pair import read  # noqa: E402


def locations(case, row):
    fields = {}
    for source, item in enumerate(case.listings):
        name = item.name.casefold()
        facts = [s for k, s, origins in row["claims"] if source in origins and k == "fact"]
        fields[item.name] = {
            "structured": any(p["source"] == source for p in row["products"]),
            "observed": any(i == source and name in s.casefold() for i, s in row["observed"]),
            "cited": any(p["source"] == source and p["cited"] for p in row["products"]),
            "in_facts": any(name in s.casefold() for s in facts),
            "in_semantic_rows": any(name in s.casefold() for s in row["semantic"]),
        }
    return {"fields": fields, "outcome": row["outcome"], "missing": row["missing"]}


def diagnostic(root):
    result = {}
    for arm in ("records", "prose"):
        rows = read(root / (arm + ".jsonl"))
        result[arm] = {}
        for case in CASES:
            if case.code not in {"S01", "S20", "S21", "S40"}:
                continue
            current = rows[case.code]
            if case.initial:
                result[arm][case.code + "-preparation"] = locations(case, current["initial"])
            result[arm][case.code] = locations(case, current)
    return result


if __name__ == "__main__":
    print(json.dumps(diagnostic(Path(sys.argv[1])), indent=2, sort_keys=True))
