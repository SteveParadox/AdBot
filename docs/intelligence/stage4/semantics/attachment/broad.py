"""Rejected exploratory condition: allow every unresolved multiclause case a negative vote."""
import argparse
from dataclasses import replace
import json
import math
from pathlib import Path
import re
import sys

from check import BASELINE, BEFORE, HERE, STUDY, receipt, save
from contrast import cases as authored


def run(backend, out):
    sys.path[:0] = [str(backend.resolve()), str(STUDY)]
    from app.agent import membership, membership_signals, offline_nli
    from transfer import ALL, NEWDEV, cases
    from report import read_jsonl

    receipt(BASELINE, BEFORE, backend)
    if (not offline_nli.installed() or Path(membership.__file__).resolve().parents[2] != backend.resolve()):
        raise ValueError("Use the baseline application and verified classifiers")
    records = read_jsonl(BASELINE / "signals.jsonl")
    records.update(read_jsonl(HERE / "results/baseline-contrast/signals.jsonl"))
    out.mkdir(parents=True, exist_ok=True)
    model, batches = None, []
    with (out / "broad.jsonl").open("x") as stream:
        for panel in (*ALL, "attachment"):
            for item, annotation in (authored() if panel == "attachment" else cases(panel, NEWDEV)):
                baseline = records[item["id"]]
                if (item["operation"] != "semantic" or baseline["method"] not in ("conflict", "insufficient")
                        or "features" in baseline):
                    continue
                description = item["description"]
                parts = re.split(r"(?<=[.!?;])\s+|\s+(?:but|however|although)\s+", description)
                if not description or len(description) >= 480 or len(parts) < 2:
                    continue
                if not model or model.usage["pairs"] > 500:
                    model = offline_nli.LocalInference(512, 180)
                    batches.append(model.usage)
                subject = item["subject"].casefold()
                reading = membership_signals.read(item, subject)
                # The first or last clause challenges the complete premise.
                # Reassign the two optional probes, restoring the original
                # features and always withholding affirmative permission.
                candidate = parts[-1] if membership_signals.has_denial(parts[0]) else parts[0]
                setup = replace(reading, features={**reading.features, "scope_gap": 0})
                review = membership.Review(subject, description, setup, False, "", candidate)
                features, _, _ = membership.signals(model, review)
                features["scope_gap"] = reading.features["scope_gap"]
                scores = membership.distribution(features)
                decision = membership.verdict(features, scores, "unknown")
                fields = ("offering", "function", "role_entailment", "role_contradiction",
                          "detail_offering", "detail_function")
                sample = {
                    "panel": panel, "id": item["id"], "truth": annotation["truth"], "decision": decision,
                    "scores": scores, "values": {k: 1 / (1 + math.exp(-features[k])) for k in fields},
                    "method": baseline["method"],
                }
                stream.write(json.dumps(sample, separators=(",", ":"), allow_nan=False) + "\n")
    save(out / "broad-usage.json", batches)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    run(args.backend, args.out)
