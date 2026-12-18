"""Re-run the primary decisions and make sure degraded receipts lose credit."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from grade import assess, summarize
from traces import capacity


def audit(file):
    summary = summarize(file)
    meta, *rows = [json.loads(x) for x in file.read_text().splitlines()]
    mixed = next(x for x in rows if x["profile"] == "mixed" and x["slots"] == 1)
    assert all(assess(mixed)["checks"].values())
    defects = []

    def denied(key, mutation):
        trial = deepcopy(mixed)
        mutation(trial)
        assert not assess(trial)["checks"][key]
        defects.append(key)

    for name, field, value in (
            ("table0", "citations", 11), ("table0", "agrees", False),
            ("table1", "pending", True), ("table1", "complete", False),
            ("table1", "partial", True), ("table1", "calls", 1), ("table1", "input_tokens", 12),
            ("table0", "claims", 13), ("stock", "source", False), ("stock", "visited", 2),
            ("file00", "artifact", False), ("file01", "correct", 99), ("file02", "duplicates", 1)):
        denied("outcomes", lambda t: t["jobs"][name].update({field: value}))
    denied("boundaries", lambda t: t["jobs"]["file14"].update(other_http=200))
    denied("one_delivery", lambda t: t["events"].append(t["events"][0]))
    denied("no_overlap", lambda t: t["events"].insert(1, t["events"][2]))
    denied("aged_first", lambda t: t["events"].insert(0, t["events"][2]))
    def violate_dependency(t):
        parent = next(event for event in t["events"] if event[:2] == ["file02", "completed"])
        parent[2] = t["events"][-1][2] + 1

    denied("dependency", violate_dependency)
    denied("sources", lambda t: t.update(reads=[p for p in t["reads"] if p != "/batch"]))
    denied("no_writes", lambda t: t.update(writes=1))
    denied("released", lambda t: t.update(assignments=1))
    denied("visible_files", lambda t: t.update(unreferenced=1))
    available, busy, gaps = capacity(mixed)
    assert len(gaps) == 18 and abs(sum(gaps) - available) < 1e-6
    assert abs(available + busy - (mixed["events"][-1][2] - mixed["events"][0][2])) < 1e-6

    def invalid(data):
        with TemporaryDirectory() as d:
            target = Path(d) / "malformed.jsonl"
            target.write_text("".join(json.dumps(x) + "\n" for x in data))
            try:
                summarize(target)
            except AssertionError:
                return
        raise RuntimeError("Invalid observation accepted")

    invalid([meta, mixed, mixed])
    damaged = deepcopy(meta)
    damaged["harness"]["meter.py"] = "unknown"
    invalid([damaged, mixed])
    return {"mutations": len(defects), "invalid_receipts": 2, "measurements": len(rows), "groups": len(summary)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("path", type=Path)
    print(json.dumps(audit(cli.parse_args().path)))
