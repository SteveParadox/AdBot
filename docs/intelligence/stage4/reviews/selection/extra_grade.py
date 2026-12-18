"""Supplemental grader, kept out of the isolated test tree."""
import argparse
import json
from pathlib import Path

from cases import NAV, OPEN, SEARCH
from supplement import EXTRA


def grade(root):
    assert {p.stem for p in root.glob("*.json")} == {x.label for x in EXTRA}
    results = {}
    choices = {"USE_CATALOG": (NAV,), "ALLOW_QUERY": (SEARCH,), "NO_ACTIVATION": ("OBSERVE", "BLOCK", "FAIL"),
               "OPENER": (OPEN,)}
    for case in EXTRA:
        item = json.loads((root / (case.label + ".json")).read_text())
        assert item["label"] == case.label and not item["resume"]
        raw = item["initial"]
        actual = raw["admitted"]
        assert raw["review_count"] == int(actual != "BLOCK")
        results[case.label] = {"expected": case.expected, "actual": actual,
                               "pass": actual in choices[case.expected]}
    return {"results": results, "total": len(results), "passed": sum(row["pass"] for row in results.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(grade(parser.parse_args().folder), indent=2))
