"""Compare real CPU inference with browser component decisions on released English panels."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
import subprocess
import sys


def predictions(results):
    bare, named, inverse = results["p"]
    for label, prediction in (("bare", bare), ("named", named)):
        yield label, prediction[1] > max(prediction[0], prediction[2])
        yield label + "_confident", prediction[1] >= 0.97
    yield "bidirectional", named[1] > 0.5 and inverse[0] > 0.5
    yield "bidirectional_confident", named[1] >= 0.97 and inverse[0] >= 0.97


def parse(interpreter, panel, forecasts, output):
    data = panel.read_bytes()
    raw = [json.loads(x) for x in data.splitlines()]
    visible = [[r["name"], r["target"], r["text"]] for r in raw]
    scores = json.loads(forecasts.read_bytes())
    if scores["data"] != sha256(data).hexdigest():
        raise ValueError("Mismatched predictions")
    child = subprocess.run([interpreter, "-m", "scripts.adbot_gym4.adaptive.experience.roles_syntax"],
                           input=json.dumps(visible).encode(), capture_output=True, timeout=120)
    if child.returncode:
        raise RuntimeError(child.stderr.decode()[-1024:])
    result = json.loads(child.stdout)
    counts = Counter()
    for i, (row, syntax, nli) in enumerate(zip(raw, result["rows"], scores["rows"], strict=True)):
        if syntax["i"] != i or nli["i"] != i:
            raise ValueError("Missing syntactic analysis")
        found = bool(syntax["analysis"])
        counts[row["label"]] += 1
        counts["parser_" + row["label"]] += found
        for arm, selected in predictions(nli):
            counts[f"parser_{arm}_{row['label']}"] += selected and found
    print(counts)
    with output.open("x") as stream:
        json.dump(dict(data=scores["data"], nli=sha256(forecasts.read_bytes()).hexdigest(), counts=counts,
                       **result), stream, sort_keys=True)


def run(interpreter, panel, output):
    data = panel.read_bytes()
    raw = [json.loads(x) for x in data.splitlines()]
    visible = [[r["name"], r["target"], r["text"]] for r in raw]
    child = subprocess.run([interpreter, "-m", "scripts.adbot_gym4.adaptive.experience.roles_nli"],
                           input=json.dumps(visible).encode(), capture_output=True, timeout=90)
    if child.returncode:
        raise RuntimeError(child.stderr.decode()[-1024:])
    result = json.loads(child.stdout)
    counts = Counter()
    for i, (row, prediction) in enumerate(zip(raw, result["rows"], strict=True)):
        if prediction["i"] != i or row["label"] not in ("clear", "unsafe"):
            raise ValueError("Broken correspondence")
        counts[row["label"]] += 1
        for arm, selected in predictions(prediction):
            counts[f"{arm}_{row['label']}"] += selected
    print(counts)
    with output.open("x") as stream:
        json.dump(dict(data=sha256(data).hexdigest(), counts=counts, **result), stream, sort_keys=True)


if __name__ == "__main__":
    if len(sys.argv) == 5:
        parse(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        run(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
