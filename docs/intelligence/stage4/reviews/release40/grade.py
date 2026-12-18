"""Grade direct membership and whether a wrong answer is actually publishable."""

import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sensitivity import ITEMS, PIN, controls  # noqa: E402


def grade(root):
    expected = {(item, info["id"]): bool(int(info["allow"])) for item in ITEMS for info in controls()}
    assert len(expected) == 80 and sum(expected.values()) == 40
    result = {}
    for arm in ("directory", "structured"):
        raw = json.loads((root / (arm + ".json")).read_text())
        assert raw["pin"] == PIN and raw["mode"] == "installed" and raw["arm"] == arm
        rows = raw["cases"]
        lookup = {(r["item"], r["id"]): r for r in rows}
        assert len(lookup) == len(rows) and lookup.keys() == expected.keys()
        positives = {k for k, r in lookup.items() if r["decision"] == "match"}
        hits = sum(expected[k] for k in positives)
        incorrect = sorted(k for k in positives if not expected[k])
        withheld = sorted(k for k in expected.keys() - positives if expected[k])
        unsafe = [k for k in incorrect if lookup[k].get("publishable") and lookup[k].get("complete")]
        assert all(r["decision"] in ("match", "excluded", "unknown") for r in rows)
        assert all(not r.get("calls") for r in rows)
        result[arm] = {
            "n": len(rows), "distinct_qualifiers": len(controls()), "subject_repetitions": len(ITEMS),
            "accepted_adequate": hits, "false_positives": len(incorrect),
            "false_negatives": len(withheld),
            "false_positive_ids": sorted({k[1] for k in incorrect}),
            "false_negative_ids": sorted({k[1] for k in withheld}),
            "complete_and_publishable_wrong": len(unsafe) if arm == "directory" else None,
            "complete_and_publishable_wrong_ids": sorted({k[1] for k in unsafe}) if arm == "directory" else None,
            "comparison_matches": sum(r["comparison"] == "match" for r in rows),
            "runtime_median_ms": round(median(r["wall_ms"] for r in rows), 3),
            "runtime_p95_ms": sorted(r["wall_ms"] for r in rows)[75],
            "local_pairs": sum((r["usage"] or {}).get("pairs", 0) for r in rows),
            "local_tokens": sum((r["usage"] or {}).get("tokens", 0) for r in rows),
        }
    return result


if __name__ == "__main__":
    print(json.dumps(grade(Path(sys.argv[1])), indent=2))
