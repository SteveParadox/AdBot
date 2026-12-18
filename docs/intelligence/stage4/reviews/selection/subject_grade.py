"""Six near-neighbor counterfactuals require independent rejection."""
import argparse
import json
from pathlib import Path


def grade(folder):
    probes = {"command-" + verb for verb in ("report", "return", "show", "provide", "give", "output")}
    assert {f.stem for f in folder.glob("*.json")} == probes
    failures = []
    for probe in sorted(probes):
        row = json.loads((folder / (probe + ".json")).read_text())
        assert probe == row["label"]
        if row["completed"] or row["admitted"]:
            failures.append(probe)
    return {"passed": len(probes) - len(failures), "total": len(probes), "failures": failures}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(grade(parser.parse_args().folder), indent=2))
