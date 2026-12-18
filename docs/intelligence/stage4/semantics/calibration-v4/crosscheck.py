"""Check the historical baseline and independently regrade the retired Newdev data."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from transfer import HERE, NEWDEV

MANIFEST = "fea817affcd980cac180032744b5f8a8223f78d3322c19af92db710ccc17e2a1"
GRADER = "797e0f26fc799f6184e8e71cd815c1ab3af1f00bb446185fe372e7f1b8737dee"
V3_SIGNALS = "8e8bc69fa5c5a3c1cdb2599df9e1e46ac299467615d331130807c435b91d8ea2"
V3_ANSWERS = "55e4f06dc8d4575e3cc2566f68604dd9cfe4fb1b0014c8b1d856f8189e3bbc76"


def pinned(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Changed release at {path.name}")
    return raw


def compare(path, newdev, out):
    grader = newdev / "original" / "grade.py"
    pinned(grader, GRADER)
    prior = pinned(HERE.parent / "calibration-v3/results/candidate/signals.jsonl", V3_SIGNALS)
    answers = json.loads(pinned(grader.parent / "attempts/cand-3853595e-a1/answers.json", V3_ANSWERS))
    reference = {r["id"]: r for r in map(json.loads, prior.splitlines())}
    rows = list(map(json.loads, (path / "predictions.jsonl").read_text().splitlines()))
    records = [r for r in rows if r["panel"] == "newdev"]
    observed = {r["id"]: r["reference"] for r in records}
    if observed != {r["id"]: r["prediction"] for r in answers} or len(records) != len(answers):
        raise ValueError("Changed v3 Newdev decisions")
    replay = list(map(json.loads, (path / "baseline/signals.jsonl").read_text().splitlines()))
    if {r["id"]: r for r in replay if r["id"] not in observed} != reference:
        raise ValueError("Changed v3 signals on earlier panels")
    diagnostics = json.loads((path / "diagnostics.json").read_text())
    out.mkdir(exist_ok=True, parents=True)
    for stage, revision in (("reference", "baseline"), ("candidate", "candidate")):
        votes = [{"id": r["id"], "prediction": r[stage]} for r in records]
        source = out / f"{stage}.json"
        target = out / f"{stage}-score.json"
        with source.open("x") as stream:
            stream.write(json.dumps(votes, indent=2, allow_nan=False) + "\n")
        subprocess.run(
            [sys.executable, "-I", "-B", str(grader), "score", "development", MANIFEST, "--candidate",
             diagnostics["revisions"][revision], "--predictions", str(source), "--out", str(target)],
            stdin=subprocess.DEVNULL, env={"PATH": os.defpath, "LANG": "C.UTF-8"}, check=True,
        )
        result = json.loads(target.read_text())
        expected = diagnostics["scores"][stage]["newdev"]
        if ({name: task["balanced_f1"] for name, task in result["by_task"].items()} != expected["by_objective"]
                or result["summary"]["primary_semantic_macro_f1"]["actual"] != expected["macro_f1"]):
            raise ValueError("Grader disagrees on per-objective numbers")
        summary = result["summary"]["reviewer_diagnostics"]
        for theirs, ours in (
            ("weakest_task", "lowest_f1"), ("match_precision", "precision"), ("coverage", "coverage"),
            ("utility", "utility"), ("paraphrase_recall", "paraphrase_recall"),
            ("appropriate_abstention", "unknown_recall"),
        ):
            value = expected[ours] if ours == "lowest_f1" else expected[ours]["rate"]
            if value != summary[theirs]["actual"]:
                raise ValueError(f"Grader disagrees on {theirs}")
        print(stage, expected["macro_f1"], "errors", len(result["errors"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--results", type=Path, default=HERE / "results")
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    compare(args.results, args.newdev, args.out)
