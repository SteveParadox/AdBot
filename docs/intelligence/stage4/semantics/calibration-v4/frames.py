"""Alternative NLI frames evaluated one at a time on the sentence-boundary revision.

Each replaces just the focus pair. This is a development ablation, and
sampled alternatives do not execute together on a production assessment.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

import numpy as np

from transfer import ALL, NEWDEV, TRAIN, cases

FRAMES = (
    "c_entity", "c_provider", "c_specific", "c_obtain", "c_support", "c_indirect", "c_yes", "c_enough",
    "c_reverse", "c_self", "p_provider", "p_obtain", "p_satisfy", "p_reverse",
)


def trial_inputs(item, membership):
    premise = item["description"]
    if item["operation"] != "semantic" or not premise or len(premise) > 480:
        return {}
    subject = " ".join(item["subject"].casefold().split())
    review = membership.prepare(item)
    reading = membership.read(item, subject)
    if not isinstance(review, membership.Review):
        if (review["method"] not in {"conflict", "insufficient"}
                or reading.needs_detail or reading.excluded or reading.secondary):
            return {}
    elif review.label_only:
        return {}
    full = subject
    if reading.audience and not subject.endswith(" for " + reading.audience):
        full += " for " + reading.audience
    if reading.requirement:
        full += " that " + reading.requirement
    head = re.split(r"\s+(?:of|for|by|from|in|with|without|on|to|and|or|at|that|which|who|near)\s+", subject, 1)[0]
    hypotheses = {
        "c_entity": f"They provide {head}.",
        "c_provider": f"They offer {subject}.",
        "c_specific": f"Customers can get {full} here.",
        "c_obtain": f"I can get {subject} here.",
        "c_support": f"This describes {subject}.",
        "c_indirect": f"They only mention {subject}.",
        "c_enough": f"The description confirms all the requirements for {full}.",
        "c_self": f"The seller itself supplies {subject} directly.",
        "p_provider": f"They offer {subject}.",
        "p_obtain": f"I can get {full} here.",
        "p_satisfy": f"This meets a request for {full}.",
    }
    reverse = (f"They offer {subject}.", premise)
    return {
        **{k: (premise, v) for k, v in hypotheses.items()},
        "c_yes": (f"Requested: {full}. Offer: {premise}", "The offer meets the entire request."),
        "c_reverse": reverse, "p_reverse": reverse,
    }


def queries(records, membership, nli):
    pairs = {name: {} for name in FRAMES}
    indexes = {name: {} for name in FRAMES}
    for row in records:
        for name, (premise, claim) in trial_inputs(row, membership).items():
            asset = nli.COUNTER if name.startswith("c_") else nli.PRIMARY
            inputs = json.dumps((asset.revision, premise, claim), separators=(",", ":"))
            key = hashlib.sha256(inputs.encode()).hexdigest()[:32]
            pairs[name].setdefault(key, (premise, claim, asset))
            indexes[name][row["id"]] = key
    return pairs, indexes


def collect(pairs, nli, output):
    if (any(os.getenv(k, "disabled") != "disabled" for k in
            ("ADBOT_AI_PROVIDER", "ADBOT_AI_FALLBACK_PROVIDER", "ADBOT_MEMORY_EMBEDDING_PROVIDER"))
            or os.getenv("ADBOT_OFFLINE_SEMANTICS") != "installed" or not nli.installed()):
        raise ValueError("Only the two installed CPU classifiers are permitted")
    with output.open("x") as dest:
        for name, unique in pairs.items():
            items = list(unique.items())
            for start in range(0, len(items), 64):
                model = nli.LocalInference(512, 180)
                for key, query in items[start:start + 64]:
                    start_cpu = time.process_time()
                    before = model.usage["tokens"]
                    score = model.score(*query)
                    row = {"key": key, "score": score, "name": name,
                           "cpu": round(time.process_time() - start_cpu, 6), "tokens": model.usage["tokens"] - before}
                    dest.write(json.dumps(row, separators=(",", ":")) + "\n")
                dest.flush()


def grade(rows, scores, indexes, output):
    from report import LABELS, fit, policy, softmax, summarize

    active = [row for row in rows if "features" in row]
    fields = tuple(k for k in policy._WEIGHTS if not k.startswith("focus_"))
    groups = np.array([r["panel"] for r in active])
    y = np.array([LABELS.index(r["truth"]) for r in active])
    train = np.array([r["panel"] in TRAIN for r in active])
    detail = fields.index("detail")
    summary = {}
    for frame in FRAMES:
        matrix = []
        for r in active:
            raw = scores[indexes[frame][r["id"]]]
            signal = raw["score"] if isinstance(raw["score"], list) else [raw["score"]]
            if raw["name"] != frame:
                raise ValueError("Different pair")
            matrix.append([*(r["features"][k] for k in fields), *(policy.log_odds(v) for v in signal)])
        x = np.array(matrix)
        probabilities = np.zeros((len(x), len(LABELS)))
        for key in (*TRAIN, "diagnostic"):
            test = ~train if key == "diagnostic" else groups == key
            keep = train & ~test
            weights = fit(x[keep], y[keep], detail).round(9)
            probabilities[test] = softmax(x[test] @ weights[:-1] + weights[-1])
        for row in rows:
            row[frame] = row["prediction"]
        for row, values in zip(active, probabilities, strict=True):
            row[frame] = policy.verdict(row["features"], values, row["audience"], row["category"])
        summary[frame] = {}
        for panel in ALL:
            group = [r for r in rows if r["panel"] == panel]
            measures = summarize(group, frame)
            summary[frame][panel] = {k: measures[k] for k in
                                     ("macro_f1", "lowest_f1", "precision", "utility", "confusion")}
    result = {
        "pairs": len(scores),
        "tokens": sum(r["tokens"] for r in scores.values()),
        "cpu_seconds": sum(r["cpu"] for r in scores.values()),
        "panel_held_out": summary,
    }
    output.mkdir(exist_ok=True, parents=True)
    (output / "frame_metrics.json").write_text(json.dumps(result, indent=2) + "\n")
    with (output / "frame_predictions.jsonl").open("x") as dest:
        for row in rows:
            data = {k: row[k] for k in ("id", *FRAMES)}
            dest.write(json.dumps(data, separators=(",", ":")) + "\n")


def run(backend, newdev, directory, output, compute):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership, offline_nli

    if membership.POLICY_VERSION != "membership-v3.1":
        raise ValueError("Exploratory frames use the fixed parser revision only")
    records = [pair for panel in ALL for pair in cases(panel, newdev)]
    pairs, indexes = queries((r for r, _ in records), membership, offline_nli)
    if compute:
        collect(pairs, offline_nli, compute)
    probe_path = compute or directory / "probes.jsonl"
    scores = {r["key"]: r for r in map(json.loads, probe_path.read_text().splitlines())}
    if set(scores) != {k for group in pairs.values() for k in group}:
        raise ValueError("Incomplete or altered pair set")
    table = {}
    for part in ("baseline", "baseline-stress", "parser"):
        for r in map(json.loads, (directory / part / "signals.jsonl").read_text().splitlines()):
            table[r["id"]] = r
    rows = []
    for panel in ALL:
        for item, annotation in cases(panel, newdev):
            if item["operation"] == "semantic":
                rows.append({**annotation, **table[item["id"]], "panel": panel, "record": item["name"]})
    grade(rows, scores, indexes, output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--results", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--compute", type=Path)
    args = cli.parse_args()
    run(args.backend, args.newdev, args.results, args.out, args.compute)
