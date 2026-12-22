"""Recompute scope metrics from frozen judgments without invoking a classifier."""
from collections import Counter
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent / "scope-review"
CANDIDATE = "ca02c500663fb46e6fa5f1d0ddfb7a916ce8ff87"


def measure(panel, mode):
    with (REVIEW / f"{panel}.tsv").open() as fp:
        cases = list(csv.DictReader(fp, delimiter="\t"))
    suffix = "scope18" if panel != "supplement" else "scope18-replay"
    prefix = "" if panel == "panel" else panel + "-"
    prior = REVIEW if panel != "supplement" else REVIEW / "v19"
    files = {
        "v18": prior / f"{prefix}{mode}-{suffix}.json",
        "v19": REVIEW / f"v19/{panel}-{mode}-union40c.json",
        "v20": HERE / f"scope/{mode}-{panel}.json",
    }
    scores = {}
    for version, path in files.items():
        raw = json.loads(path.read_text())
        if version == "v20":
            assert raw["revision"] == CANDIDATE
        assert raw["semantics"] == mode
        counts = Counter()
        unsupported = []
        for row, result in zip(cases, raw["results"], strict=True):
            assert row["id"] == result["id"]
            predicted, expected = result["prediction"], row["expected"]
            assert predicted in ("match", "nonmatch", "unknown")
            counts["correct"] += predicted == expected
            counts["missed_decisions"] += predicted == "unknown" and expected != "unknown"
            counts["correct_abstentions"] += predicted == expected == "unknown"
            counts["expected_abstentions"] += expected == "unknown"
            counts["supported_matches"] += predicted == expected == "match"
            counts["expected_matches"] += expected == "match"
            if predicted == "match" and expected != "match":
                unsupported.append(row["id"])
        assert unsupported == raw["unsupported"] and counts["correct"] == raw["correct"]
        scores[version] = dict(counts, n=len(cases), unsupported_matches=len(unsupported))
    return scores


if __name__ == "__main__":
    print(json.dumps({
        mode: {p: measure(p, mode) for p in ("panel", "followup", "supplement")}
        for mode in ("disabled", "installed")
    }, indent=2))
