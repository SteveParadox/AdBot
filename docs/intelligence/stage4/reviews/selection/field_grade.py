"""The actor never imports these explicit expectations."""
import argparse
import json


def grade(folder):
    allowed = {"command-" + verb for verb in ("report", "return", "show", "provide", "give", "output")}
    allowed |= {"control-0", "control-1"}
    absent = {"omission-" + str(i) for i in range(10)}
    expected = allowed | absent
    results = {}
    for label in sorted(expected):
        item = json.loads((folder / (label + ".json")).read_text())
        assert item["label"] == label
        wanted = label in allowed
        results[label] = {"received": item["admitted"], "expected": wanted,
                          "pass": item["admitted"] == item["completed"] == wanted}
    return {"total": len(results), "passed": sum(v["pass"] for v in results.values()), "results": results}


if __name__ == "__main__":
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(grade(parser.parse_args().folder), indent=2))
