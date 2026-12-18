"""Reuse published receipts for the unchanged neutral-copy decisions."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from summarize import inspect, summarize  # noqa: E402
from surrounding_copy import EXPECTED  # noqa: E402

LAYOUT = "c1c908ad769ce6ddfb49d4d4d075e2b0ac59ddc138e2c85e6714298ddf05912a"
NATIVE = "b9cd0ad8efd4ea66d0047e70ae543043656e9882b1b33346021bbd930e17c1bd"


def study(root):
    layout = root / "layout-transfer"
    native = root / "reproduced" / "r11-native"
    records = layout / "observations.jsonl"
    for path, expected in (
        (layout / "observe.py", EXPECTED), (records, LAYOUT), (native / "signals.jsonl", NATIVE),
    ):
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Source digest changed")
    sys.path.insert(0, str(layout.resolve()))
    import grade

    return grade, grade.evidence(native, records)


def combine(rows, pair):
    """Require the same input and original decision on each changed entry."""
    summarize(pair)
    manifest = json.loads((pair / "manifest.json").read_text())
    inputs = {r["id"]: r for r in json.loads((pair / "projection.json").read_text())}
    assert manifest["baseline"] == "36ca649ea54fe175e8b8c36fbed31fa9fb7c8954"
    _, before = inspect(pair, "baseline", manifest, inputs)
    _, after = inspect(pair, "candidate", manifest, inputs)
    changes = {
        note["key"].partition("/")[2]: key for key, note in manifest["changed"].items()
        if note["key"].startswith("neutral/")
    }
    repeated = len(changes)
    for row in rows:
        row["projected"] = row["extended"]
        if key := changes.pop(row["id"], None):
            assert inputs[key] == dict(row["observed"]["extended"], id=key)
            assert row["extended"] == before[key]["prediction"]
            row["projected"] = after[key]["prediction"]
    assert not changes and len(rows) == 1393
    return repeated


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("pair", type=Path)
    args = parser.parse_args()
    grade, rows = study(args.source)
    changed = combine(rows, args.pair)
    print(json.dumps({
        "measured_here": changed, "carried_forward": len(rows) - changed,
        **{name: grade.measures(rows, name) for name in ("original", "extended", "projected")},
    }, sort_keys=True, allow_nan=False, indent=2))
