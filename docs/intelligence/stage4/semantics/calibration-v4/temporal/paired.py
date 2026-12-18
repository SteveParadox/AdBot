"""Run the fixed v2 pair replacement comparison on the complete temporal replay."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from check import BASE, HERE, REVISION, control_digest, save

EXAMPLE = ("example",)
RELATED = ("related_contradiction", "related_entailment", "related_neutral")
ARMS = {
    "control": ((), ()),
    "without_focus": (("focus_",), ()),
    "without_reverse": (("reverse_",), ()),
    "example_for_focus": (("focus_",), EXAMPLE),
    "related_for_focus": (("focus_",), RELATED),
    "example_for_reverse": (("reverse_",), EXAMPLE),
    "related_for_reverse": (("reverse_",), RELATED),
    "both": (("focus_", "reverse_"), EXAMPLE + RELATED),
}
ORIGINAL = "c3dc45c08acd833f5568681fe735481502ea0978"
OLD_DIGEST = "e12365ee26f5133caf5fb4b885bba53015f8cb3d3196e1795973b9e7a4f19fef"
OLD_RECEIPT = "cf14c40fbacf3afa22c0fb55d8b505a43b9606bed180f20c530afbe820b3fbf2"


def gather(newdev, signals, scores, compute):
    from app.agent import membership, offline_nli
    from frames import collect
    from report import policy, read_jsonl
    from transfer import ALL, INPUTS, cases, panels

    previous = BASE.parent / "calibration-v3/results/baseline"
    old_meta = (previous / "resources.json").read_bytes()
    old_raw = previous / "signals.jsonl"
    if sha256(old_meta).hexdigest() != OLD_RECEIPT or sha256(old_raw.read_bytes()).hexdigest() != OLD_DIGEST:
        raise ValueError("Prior measurements changed")
    meta = json.loads(old_meta)
    current = json.loads((signals / "resources.json").read_bytes())
    if (meta["revision"] != ORIGINAL or meta["inputs"] != panels.DIGEST or current["inputs"] != INPUTS
            or meta["asset"] != current["asset"] or current["asset"] != offline_nli.REVISION
            or current["revision"] != REVISION or membership.POLICY_VERSION != "membership-v4.1"):
        raise ValueError("Changed inputs or models")
    old = read_jsonl(old_raw)
    new = read_jsonl(signals / "signals.jsonl")
    costs = read_jsonl(signals / "timings.jsonl")
    rows, pending = [], []
    pairs = {"example": {}, "related": {}}
    for panel in ALL:
        for item, annotation in cases(panel, newdev):
            if item["operation"] != "semantic":
                continue
            key = item["id"]
            signal = new[key]
            row = {**annotation, **signal, "panel": panel}
            rows.append(row)
            if "features" not in signal:
                continue
            if not 6 <= costs[key]["pairs"] + costs[key]["cache_hits"] <= 8:
                raise ValueError("Ineligible for a six-pair replacement experiment")
            review = membership.prepare(item)
            if (review.evidence != item["description"] or review.label_only
                    or review.subject != " ".join(item["subject"].casefold().split())):
                raise ValueError("Unexpected premise or subject")
            # Both prior hypotheses use the complete normalized subject.
            # The pinned prior outputs already contain clipped log odds.
            prior = old.get(key, {}).get("features")
            if prior:
                row["features"].update({k: prior[k] for k in EXAMPLE + RELATED})
                continue
            keys = []
            for name, claim, asset in (
                ("example", f"This is an example of {review.subject}.", offline_nli.PRIMARY),
                ("related", f"This is related to {review.subject}.", offline_nli.COUNTER),
            ):
                message = json.dumps((asset.revision, review.evidence, claim), separators=(",", ":"))
                digest = sha256(message.encode()).hexdigest()[:32]
                keys.append(digest)
                pairs[name].setdefault(digest, (review.evidence, claim, asset))
            pending.append((row["features"], *keys))
    if compute:
        collect(pairs, offline_nli, compute)
    generated = list(map(json.loads, (compute or scores).read_text().splitlines()))
    cache = {r["key"]: r["score"] for r in generated}
    if ({(r["name"], r["key"]) for r in generated} != {(k, i) for k, pairs_ in pairs.items() for i in pairs_}
            or len(generated) != len(cache)):
        raise ValueError("Incomplete or duplicate pair observation")
    for features, example, related in pending:
        features["example"] = policy.log_odds(cache[example])
        features.update({k: policy.log_odds(v) for k, v in zip(RELATED, cache[related], strict=True)})
    active = sum("features" in r for r in rows)
    return rows, {
        "prior": ORIGINAL, "candidate": REVISION, "eligible": active, "semantic_rows": len(rows),
        "prior_reused": active - len(pending), "refreshed": len(pending), "evaluated_pairs": len(cache),
        "input_tokens": sum(r["tokens"] for r in generated), "cpu_seconds": sum(r["cpu"] for r in generated),
        "arms": ARMS,
    }


def predict(rows, fields, field, group):
    from report import fit, LABELS, policy, softmax
    from transfer import TRAIN

    active = [r for r in rows if "features" in r]
    x = np.array([[r["features"][k] for k in fields] for r in active])
    y = np.array([LABELS.index(r["truth"]) for r in active])
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite feature")
    train = np.array([r["panel"] in TRAIN for r in active])
    valid = np.full((len(y), len(LABELS)), np.nan)
    groups = np.array([r[group] for r in active]) if group else None
    folds = sorted(set(groups[train])) if group else []
    for held in [*folds, None]:
        if held is None:
            test = ~train if group else np.ones_like(train)
            keep = train
        else:
            test = groups == held
            keep = train & ~test
        weights = fit(x[keep], y[keep], fields.index("detail")).round(9)
        valid[test] = softmax(x[test] @ weights[:-1] + weights[-1])
    if not np.isfinite(valid).all():
        raise ValueError("Missing validation decision")
    for row in rows:
        if "features" not in row:
            row[field] = row["prediction"]
    for row, scores in zip(active, valid, strict=True):
        row[field] = policy.verdict(row["features"], scores, row["audience"], row["category"])


def run(args):
    sys.path[:0] = [str(args.backend.resolve()), str(BASE)]
    from app.agent import membership_calibration as policy
    from audit import gate
    from report import metrics
    from transfer import ALL, TRAIN

    rows, meta = gather(args.newdev, args.signals, args.scores, args.compute)
    reference = metrics([r for r in rows if r["panel"] == "challenge"], "prediction")
    results, gates = {}, {}
    for name, (remove, add) in ARMS.items():
        fields = tuple(k for k in policy._WEIGHTS if not k.startswith(remove)) + add
        for group in (None, "panel", "catalog"):
            key = name + ("_held_" + group if group else "")
            predict(rows, fields, key, group)
            results[key] = {}
            for panel in ALL:
                view = [r for r in rows if r["panel"] == panel]
                values = metrics(view, key)
                values.pop("learned_assessments")
                values["generic_controls_asserted"] = sum(
                    r["stratum"] == "generic_control" and r["truth"] == "nonmatch" and r[key] == "match"
                    for r in view
                )
                results[key][panel] = values
            measures = results[key]
            gates[key] = {p: gate(measures[p]) for p in TRAIN}
            challenge = measures["challenge"]
            gates[key].update(
                companion_control_errors=72 - measures["controls"]["accuracy"]["correct"],
                challenge_regression=(challenge["macro_f1"] < reference["macro_f1"]
                                      or challenge["precision"]["rate"] < reference["precision"]["rate"]),
            )
            print(key, *(f"{m['macro_f1']:.4f}" for m in measures.values()), flush=True)
    control = {
        r["id"]: [r["control" + suffix] for suffix in ("", "_held_panel", "_held_catalog")]
        for r in rows
    }
    reference_digest = json.loads(args.diagnostics.read_text())["four_panel_control_digest"]
    if control_digest(control) != reference_digest:
        raise ValueError("Reimplemented refit differs from original control")
    meta["four_panel_control_digest"] = reference_digest
    args.out.mkdir(exist_ok=True, parents=True)
    save(args.out / "paired-diagnostics.json", {"experiment": meta, "gates": gates, "scores": results})
    with (args.out / "paired-predictions.jsonl").open("x") as dest:
        for row in rows:
            vote = {"id": row["id"], "votes": [row[k] for k in results]}
            dest.write(json.dumps(vote, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=BASE.parent / "released-newdev")
    cli.add_argument("--signals", type=Path, default=HERE / "results")
    cli.add_argument("--diagnostics", type=Path, default=HERE / "results" / "diagnostics.json")
    cli.add_argument("--scores", type=Path, default=HERE / "results" / "additional-pairs.jsonl")
    cli.add_argument("--compute", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    run(cli.parse_args())
