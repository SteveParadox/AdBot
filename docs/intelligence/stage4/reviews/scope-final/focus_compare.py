"""Supplementary paired accounting and field-level review of the existing worker trials."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accounting import summarize  # noqa: E402
from focus_grade import selected  # noqa: E402
from pair import read  # noqa: E402

DIAGNOSTICS = (
    "memory.jsonl", "carryover.jsonl", "merchant.ndjson", "conjunction.ndjson", "same-model.ndjson",
    "upper-after.ndjson", "delivery-after-records.ndjson", "delivery-after-prose.ndjson", "identity.ndjson",
)
PHASES = ("initial", "first", "preparation", "original", "repeat")
VARIABLE = {"code", "revision", "started", "elapsed_ms", "cpu_ms", "input_bytes", "output_bytes", *PHASES}


def collect(folder):
    chosen = selected()
    rows, revisions = {}, set()
    for filename in [*(arm + ".jsonl" for arm in chosen), *DIAGNOSTICS]:
        arm = Path(filename).stem
        for code, row in read(folder / filename).items():
            if arm in chosen and code not in chosen[arm]:
                continue
            revisions.add(row["revision"])
            key = f"{arm}/{code}"
            if "original" not in row:
                rows[key] = row
            for part in PHASES:
                if part in row:
                    rows[key + "/" + part] = {**row[part], "code": code + "-" + part}
    revision, = revisions
    primary = [r for key, r in rows.items() if key.split("/")[0] in chosen and key.count("/") == 1]
    separate = [r for key, r in rows.items() if key.startswith("identity/")]
    all_focus = [r for key, r in rows.items() if not key.startswith("identity/")]
    assert (len(primary), len(all_focus), len(separate)) == (30, 108, 14)
    return rows, {"revision": revision, "primary": summarize(primary), "focus": summarize(all_focus),
                  "identity": summarize(separate)}


def paired(before, after):
    a, first = collect(before)
    b, second = collect(after)
    assert a.keys() == b.keys()
    changes, transport = {}, {}
    for key, row in a.items():
        current = b[key]
        assert row.keys() == current.keys()
        changed = sorted(field for field in row.keys() - VARIABLE if row[field] != current[field])
        if changed:
            changes[key] = changed
        delta = {field: current[field] - row[field] for field in ("input_bytes", "output_bytes")}
        if any(delta.values()):
            transport[key] = delta
    return {"before": first, "after": second, "changed_fields": changes, "transport_delta": transport}


if __name__ == "__main__":
    print(json.dumps(paired(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
