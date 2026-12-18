"""Run a development replay against the retired long catalog from #42."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sys
import time

DIGEST = {
    "development.json": "fc01a7f3aea55f115a61b222c3bf9a6f04e34539a09bb69a2469ec0d641f602a",
    "development.annotations.json": "0ba3911759d0e9b5a71f1b3a24639d1e1878f1535b87d366ccd99c958c5c9b37",
}


def load(root, name):
    raw = (root / name).read_bytes()
    if sha256(raw).hexdigest() != DIGEST[name]:
        raise ValueError("Unexpected input")
    return json.loads(raw)


def run(backend, root, output):
    rows = runpy.run_path(str(root / "grade.py"))["project"](load(root, "development.json"))
    sys.path.insert(0, str(backend))
    from app.agent import membership, offline_nli

    assert Path(membership.__file__).resolve().parents[2] == backend
    assert os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed" and offline_nli.installed()
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    with output.open("x") as fp:
        start = time.monotonic()
        for i in range(0, len(rows), 64):
            model = offline_nli.LocalInference(512, 180)
            results = membership.evaluate(rows[i:i + 64], model=model)
            brief = [[p["id"], p["prediction"], p["method"]] for p in results]
            record = dict(end_s=round(time.monotonic() - start, 2), usage=model.usage, results=brief)
            print(json.dumps(record, separators=(",", ":")), file=fp, flush=True)


if __name__ == "__main__":
    run(*[Path(v).resolve() for v in sys.argv[1:]])
