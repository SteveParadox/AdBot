"""External secondary catalog qualification. Run in the Gym checkout with
the generalisation evaluation modules on PYTHONPATH. Inputs are the original
catalog JSONL and a folder of two infer.py files named base.json and app.json.
Usage: python grade_qualification.py catalog.jsonl predictions aggregate.json
"""

from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from material import payload, payload_digest, records
from report import metrics, semantic


def grade(source, folder):
    items = records(source)
    digest = payload_digest(items)
    names = {
        v: f"C{i:02}"
        for i, v in enumerate(dict.fromkeys(x["domain"] for x in items), 1)
    }
    output = {
        "manifest": dict(
            ordered_payload_sha256=digest,
            input_sha256=sha256(source.read_bytes()).hexdigest(),
            grader_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        )
    }
    passed = {}
    for arm in ("base", "app"):
        trial = json.loads((folder / (arm + ".json")).read_text())
        if trial["ordered_payload_sha256"] != digest or trial["backend_dirty"]:
            raise ValueError("Unverified prediction set")
        rows = trial.pop("rows")
        output["manifest"][arm] = {
            k: trial[k] for k in ("revision", "backend_tree", "peak_kib")
        }
        m = metrics(items, rows)
        m["by_domain"] = {names[k]: v for k, v in m["by_domain"].items()}
        success = []
        for x, r in zip(items, rows, strict=True):
            case = SimpleNamespace(
                input=payload(x), answer=x["truth"], task="membership"
            )
            success.append(
                semantic(
                    case, [{k: r[k] for k in ("prediction", "method", "evidence")}]
                )
            )
        passed[arm] = success
        output[arm] = m
    a, b = passed["base"], passed["app"]
    output["paired"] = dict(
        gains=sum(y and not x for x, y in zip(a, b)),
        losses=sum(x and not y for x, y in zip(a, b)),
    )
    return output


if __name__ == "__main__":
    source, folder, dest = map(Path, sys.argv[1:])
    dest.write_text(
        json.dumps(grade(source, folder), indent=2, allow_nan=False, sort_keys=True)
        + "\n"
    )
