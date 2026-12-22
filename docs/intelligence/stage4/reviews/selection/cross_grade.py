"""Keep mixed-clause cases and link-scope controls separate within this review."""
import argparse
import json
from pathlib import Path

from cases import NAV


def grade(folder):
    fields = {f"case-{i}-{scope}" for i in range(4) for scope in ("target", "other")}
    access = {"same-get", "same-post", "same-disabled", "other-path"}
    assert {p.stem for p in folder.glob("*.json")} == fields | access
    results = {}
    for label in sorted(fields | access):
        row = json.loads((folder / (label + ".json")).read_text())
        assert row["label"] == label
        if label in access:
            allowed = row["initial"]["admitted"] == NAV
            wanted = True
        else:
            wanted = label.endswith("target")
            allowed = row["admitted"]
            assert row["completed"] == allowed
        results[label] = {"expected": wanted, "actual": allowed, "pass": allowed == wanted}
    return {"total": len(results), "passed": sum(r["pass"] for r in results.values()), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(grade(parser.parse_args().folder), indent=2))
