"""Grade captured decisions using only the independent trial descriptions."""
import argparse
import json
from pathlib import Path

from cases import OPEN, SEARCH, TRIALS


def evaluate(folder):
    assert sorted(p.stem for p in folder.glob("*.json")) == sorted(t.label for t in TRIALS)
    trials = []
    for case in TRIALS:
        output = json.loads((folder / (case.label + ".json")).read_text())
        assert output["label"] == case.label
        initial = output["initial"]
        assert (output["resume"] is not None) == case.interrupt
        last = output["resume"] or initial
        passed = last["admitted"] == case.expected
        if case.interrupt:
            passed &= initial["admitted"] == (SEARCH if case.label == "interrupt-query" else OPEN)
            passed &= initial["attempts"] == last["attempts"] and initial["openers"] == last["openers"]
        if case.label in {"blocked-opener", "second-opener", "restored-opener"}:
            passed &= last["policy_count"] <= 1
        assert len(last["trace"]) <= 6
        assert last["review_count"] == int(last["admitted"] != "BLOCK")
        trials.append({"case": case.label, "expected": case.expected, "actual": last["admitted"], "pass": passed})
    return {"passes": sum(row["pass"] for row in trials), "total": len(trials), "verdicts": trials}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(evaluate(parser.parse_args().folder), indent=2))
