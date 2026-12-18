"""Measure only the projected observations. Use a fresh worker per revision and panel."""
import json
import os
from pathlib import Path
import sys
import time


def run(backend, rows, out):
    sys.path.insert(0, str(backend))
    from app.agent import membership, offline_nli

    if (Path(membership.__file__).resolve().parents[2] != backend or not offline_nli.installed()
            or os.environ["ADBOT_OFFLINE_SEMANTICS"] != "installed"
            or any(os.environ[k] != "disabled" for k in ("ADBOT_AI_PROVIDER", "ADBOT_AI_FALLBACK_PROVIDER"))):
        raise RuntimeError("Use the selected checkout with verified local assets and no generation")
    allowed = {"id", "subject", "name", "label", "description", "objective", "operation", "tags",
               "requested_label", "record_type", "target_type"}
    for row in rows:
        if row.keys() - allowed:
            raise ValueError("Unexpected classifier input")
        # No item inherits another request's scores or deadline. Session weights stay warm.
        model = offline_nli.LocalInference(8, 180)
        start = time.monotonic_ns()
        result, = membership.evaluate([row], model=model)
        elapsed = (time.monotonic_ns() - start) // 1000
        usage = model.usage
        if result["id"] != row["id"] or usage["pairs"] + usage["cache_hits"] > 8:
            raise ValueError("Invalid receipt")
        if usage["unavailable"] or result["method"] == "unavailable":
            result["prediction"] = "error"
        receipt = [result[k] for k in ("id", "prediction", "method", "evidence")]
        receipt.extend([elapsed, usage["pairs"], usage["tokens"], usage["cache_hits"]])
        print(json.dumps(receipt, ensure_ascii=False, separators=(",", ":")), file=out, flush=True)


if __name__ == "__main__":
    with Path(sys.argv[2]).open("x") as fp:
        run(Path(sys.argv[1]).resolve(), json.load(sys.stdin), fp)
