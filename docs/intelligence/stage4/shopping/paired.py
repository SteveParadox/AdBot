"""Project the public paired adapter's raw observations into a small reviewable comparison."""
import json
from pathlib import Path
import sys


PANEL = "ff98918258e71fad03f87186f2f57b0dfd2350a139adcd9bb7eed49837114b57"


def read(path):
    bundle = json.loads(Path(path).read_text())
    rows = bundle["rows"]
    keys = {(r["id"], r["expected_complete"]) for r in rows}
    if bundle["panel"] != PANEL or len(rows) != len(keys) or len(keys) != 40:
        raise ValueError("Incomplete or unrecognized panel")
    return bundle


def samples(row):
    check = row["verification"]
    return {
        "quality": row["quality"], "restored": row["replay_quality"],
        "verification_unchanged": check == row["restored_verification"],
        "outcome": check.get("outcome") if check else None,
        "missing": check.get("missing") if check else None,
        "receipt": check.get("shopping") if check else None,
        "retrieved": row["retrieved"], "quoted": row["quoted_sources"],
        "simulated_calls": len(row["simulated_calls"]), "wall_ms": row["wall_ms"],
    }


def main(before, after):
    prior, current = read(before), read(after)
    print(json.dumps({"panel": PANEL, "before": prior["revision"], "after": current["revision"]}))
    for old, new in zip(prior["rows"], current["rows"], strict=True):
        case = {k: old[k] for k in ("id", "group", "objective", "expected_complete", "offered")}
        if any(new[k] != v for k, v in case.items()):
            raise ValueError("Changed prompts, evidence or expected labels")
        print(json.dumps({**case, "before": samples(old), "after": samples(new)}))


if __name__ == "__main__":
    main(*sys.argv[1:])
