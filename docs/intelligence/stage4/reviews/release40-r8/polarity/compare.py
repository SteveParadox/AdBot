"""Independently rejoin the frozen judgments to runner output from two revisions."""

from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clauses import ITEMS, PIN, inputs  # noqa: E402


def load(filename, wanted):
    raw = json.loads(Path(filename).read_text())
    assert raw["pin"] == PIN
    rows = {(row["id"], row["item"]): row for row in raw["rows"]}
    assert len(rows) == len(raw["rows"]) and rows.keys() == wanted.keys()
    return raw["revision"], rows


def grade(arm, rows, wanted):
    kept, wrong, dropped, published, comparator = [], [], [], [], []
    for key, raw in sorted(rows.items()):
        result = raw[arm]
        assert result["decision"] in {"excluded", "unknown", "match"}
        assert result["comparison"] in {"excluded", "unknown", "match"}
        assert not result.get("calls") and not (result["usage"] or {}).get("pairs")
        if result["comparison"] != "match":
            comparator.append(key[0])
        if result["decision"] == "match":
            if wanted[key]:
                kept.append(key[0])
            else:
                wrong.append(key[0])
                if result.get("complete") and result.get("publishable"):
                    published.append(key[0])
        elif wanted[key]:
            dropped.append(key[0])
    return {"positive_accepted": len(kept), "adverse_accepted": len(wrong),
            "incorrect_approvals_by_id": Counter(wrong), "valid_withheld_by_id": Counter(dropped),
            "publishable_wrong_by_id": Counter(published) if arm == "directory" else None,
            "comparator_withheld_by_id": Counter(comparator)}


def compare(first, second):
    wanted = {(entry["id"], item): bool(int(entry["approve"])) for entry in inputs() for item in ITEMS}
    assert len(wanted) == 36 and sum(wanted.values()) == 18
    baseline, previous = load(first, wanted)
    candidate, current = load(second, wanted)
    result = {"pin": PIN, "baseline": baseline, "candidate": candidate,
              "qualifiers": len(inputs()), "nouns": len(ITEMS), "adverse": 18, "adequate": 18}
    for arm in ("directory", "structured"):
        changes = {"improved": [], "regressed": []}
        for key, positive in sorted(wanted.items()):
            before = previous[key][arm]["decision"] == "match"
            after = current[key][arm]["decision"] == "match"
            if before != after:
                changes["improved" if positive == after else "regressed"].append(key[0])
        result[arm] = {"baseline": grade(arm, previous, wanted), "candidate": grade(arm, current, wanted),
                       **{k: Counter(v) for k, v in changes.items()}}
    return result


if __name__ == "__main__":
    print(json.dumps(compare(*sys.argv[1:]), indent=2))
