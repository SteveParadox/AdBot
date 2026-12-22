"""Whole-catalog cross-validation, using only the frozen public development observations."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
from statistics import median
import sys

import numpy as np
from collect import HERE, PANEL, load

backend = Path(os.environ.get("STUDY_BACKEND", HERE.parents[4] / "backend")).resolve()
sys.path[:0] = [str(backend), str(HERE.parent / "calibration-v3")]
from app.agent import membership as m, membership_calibration as policy, membership_rerank as rr  # noqa: E402
from report import LABELS, fit, summarize  # noqa: E402

if Path(m.__file__).resolve().parents[2] != backend or m.POLICY_VERSION != "membership-v11":
    raise ValueError("Set STUDY_BACKEND to the pinned 45b2806 backend directory")


def data(raw, panel=PANEL):
    metadata = load(panel, "development.annotations.json")
    seen = json.loads((panel / "worker-r11/receipts/trial-001/stdout.json").read_text())["results"]
    reference = {r["id"]: r for r in seen}
    observations = {}
    for line in raw.read_text().splitlines():
        rec = json.loads(line)
        if (rec["id"] in observations or rec.get("unavailable") or rec["policy"] != "membership-v11"
                or rec["usage"]["pairs"] + rec["usage"]["cache_hits"] != 8):
            raise ValueError("Invalid observation")
        observations[rec["id"]] = rec
    rows = []
    for item in load(panel):
        if item["operation"] != "semantic":
            continue
        key = item["id"]
        obs = observations.pop(key)
        topic = item["subject"].casefold()
        text = item["description"]
        reading = m.read({k: item[k] for k in ("description", "objective", "subject")}, topic)
        features = dict(reading.features, offering=obs["offering"], function=obs["function"])
        for probe in ("role", "reverse", "suffix", "focus"):
            for relation, score in zip(("contradiction", "entailment", "neutral"), obs[probe], strict=True):
                features[f"{probe}_{relation}"] = score
        features.update({
            "lex_topic": rr.coverage(topic, text), "lex_request": rr.coverage(item["objective"], text),
            "request": obs["objective"], "topic": obs["subject"],
        })
        assert all(math.isfinite(x) for x in features.values())
        rows.append({
            **metadata[key], "id": key, "truth": item["truth"], "record": (item["name"], text),
            "actual": reference[key]["prediction"], "method": reference[key]["method"],
            "features": features, "usage": obs["usage"],
        })
    assert not observations and len(rows) == 390 and len(set(r["record"] for r in rows)) == 195
    return rows


def grouped(rows, columns):
    design = np.asarray([[r["features"][c] for c in columns] for r in rows])
    groups = np.asarray([r["catalog"] for r in rows])
    labels = np.asarray([LABELS.index(r["truth"]) for r in rows])
    scores = np.full((len(rows), len(LABELS)), np.nan)
    for grp in np.unique(groups):
        keep = groups != grp
        w = fit(design[keep], labels[keep], columns.index("detail") if "detail" in columns else None)
        scores[~keep] = design[~keep] @ w[:-1] + w[-1]
    assert np.isfinite(scores).all()
    return scores


def score(rows, arm, values):
    out = summarize(rows, arm)
    if arm == "actual":
        out.pop("learned_assessments")
    out["correct"] = sum(r["truth"] == r[arm] for r in rows)
    out["unsupported"] = sum(r["truth"] != "match" == r[arm] for r in rows)
    out["errors"] = dict(Counter(r["stratum"] for r in rows if r["truth"] != r[arm]))
    if values is not None:
        def margins(label):
            return [s[-1] - s[0] for r, s in zip(rows, values, strict=True) if r["truth"] == label]
        margins_by_pair = np.subtract.outer(margins("match"), margins("nonmatch"))
        out["determinate_auc"] = float(np.mean((margins_by_pair > 0) + .5 * (margins_by_pair == 0)))
        out["determinate_binary_correct"] = sum(x > 0 for x in margins("match")) + sum(x <= 0 for x in margins("nonmatch"))
        out["determinate_binary_correct"] = int(out["determinate_binary_correct"])
    return out


def compare(rows):
    base = tuple(policy._WEIGHTS)
    lex = ("lex_topic", "lex_request")
    columns = {
        "lexical": lex, "refit": base, "role_topic": base + ("topic",),
        "role_request": base + ("request",), "role_both": base + ("topic", "request"),
        "hybrid": base + ("topic", "request") + lex,
    }
    result = {"actual": score(rows, "actual", None)}
    estimates = {"uncensored": np.log([policy.distribution(r["features"]) for r in rows])}
    estimates.update({arm: grouped(rows, x) for arm, x in columns.items()})
    for arm, values in estimates.items():
        for r, v in zip(rows, values, strict=True):
            r[arm] = LABELS[int(np.argmax(v))]
        result[arm] = score(rows, arm, values)
    elapsed = sorted(r["usage"]["wall_us"] / 1000 for r in rows)
    return {
        "measures": result, "revision": "36ca649ea54fe175e8b8c36fbed31fa9fb7c8954",
        "signals": columns, "costs": {k: sum(r["usage"][k] for r in rows) for k in rows[0]["usage"]},
        "median_ms": median(elapsed), "p95_ms": elapsed[math.ceil(len(elapsed) * .95) - 1],
        "answers": [{k: r[k] for k in ("id", *result)} for r in rows],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("observations", type=Path)
    cli.add_argument("--panel", type=Path, default=PANEL)
    args = cli.parse_args()
    print(json.dumps(compare(data(args.observations, args.panel)), allow_nan=False, indent=2))
