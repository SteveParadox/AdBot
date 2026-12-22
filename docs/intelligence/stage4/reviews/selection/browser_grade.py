"""Check the expected script-visible input independently of AdBot's review."""
import argparse
import json
from pathlib import Path


def score(root):
    allowed = {"direct", "allow-search-only"}
    denied = {"explicit-no-scope", "explicit-no-search", "queries", "owned-control", "entry", "nonsearch-text"}
    files = {p.stem: p for p in root.glob("*.json")}
    assert files.keys() == allowed | denied
    failures = []
    for name, p in sorted(files.items()):
        obj = json.loads(p.read_text())
        assert name == obj["label"]
        wanted = ("query", ["river crossings"]) if name in allowed else ("catalog", [])
        if (obj["action"], obj["input_events"]) != wanted:
            failures.append(name)
    return {"passed": len(files) - len(failures), "total": len(files), "failures": failures}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(score(parser.parse_args().folder), indent=2))
