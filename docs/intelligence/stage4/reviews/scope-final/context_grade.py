"""Compare auxiliary S40 traces to the archived, unmodified structured worker runs."""
import json
from pathlib import Path
import sys


def review(case_path, reference):
    rows = [json.loads(s) for s in case_path.read_text().splitlines()]
    assert len(rows) == 1
    now = rows[0]
    original = next(r for r in map(json.loads, reference.read_text().splitlines()) if r["code"] == "S40")
    assert now["code"] == original["code"]
    assert now["revision"] == original["revision"]
    evaluation = {"revision": now["revision"], "jobs": 2}
    for key in ("preparation", "budget"):
        phase = now["initial"] if key == "preparation" else now
        matching = original["initial"] if key == "preparation" else original
        fields = ["quality", "complete", "credited", "missing", "outcome", "semantic", "calls", "products"]
        assert all(phase[field] == matching[field] for field in fields)
        assert not phase["unexpected"] and phase["status"] == "completed"
        evidence = [b for b in now["transmission_trace"] if b["phase"] == key]
        names = evidence[0]["name_locations"]
        flags = {
            name: {
                "in_semantic_rows": any(name.casefold() in s.casefold() for s in phase["semantic"]),
                **{k: any(b["name_locations"][name][k] for b in evidence) for k in location},
            } for name, location in names.items()
        }
        evaluation[key] = {
            "observed": flags, "credited": phase["credited"], "outcome": phase["outcome"],
            "missing": phase["missing"], "matched_archive": True, "model_calls": len(phase["calls"]),
            "all_history_warned": all(b["all_hints_warned"] for b in evidence),
            "synthesis_batches": len(evidence),
        }
    return evaluation


if __name__ == "__main__":
    previous, current = map(Path, sys.argv[1:])
    print(json.dumps({
        "before": review(current / "context-before.ndjson", previous / "records.jsonl"),
        "after": review(current / "context-after.ndjson", current / "records.jsonl"),
    }, indent=2, sort_keys=True))
