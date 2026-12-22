"""Recompute every grade from ordered logits and the frozen public development panels."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

from pairs import EXTENDED, HERE, LABELS, REVISION, partitions, stamp

sys.path.insert(0, str(HERE.parent / "calibration-v3"))
from report import metrics  # noqa: E402


def file_sha(path):
    return sha256(path.read_bytes()).hexdigest()


def quantify(receipt):
    samples = receipt["usage"]
    assert (all(len(s) == 5 and all(isinstance(x, int) and x >= 0 for x in s)
                and 1 <= s[0] <= 16 and s[0] <= s[1] <= s[2] <= s[0] * 160 for s in samples)
            and len(receipt["scores"]) == sum(s[0] for s in samples) + receipt["unavailable"])
    totals = [sum(x) for x in zip(*samples, strict=True)]
    wall = sorted(x[3] for x in samples)
    return dict(batches=len(samples), evaluated=totals[0], tokens=totals[1], padded_tokens=totals[2],
                batch_median_wall_us=median(wall), batch_p95_wall_us=wall[math.ceil(.95 * len(wall)) - 1],
                wall_us_per_evaluated=totals[3]/totals[0], cpu_us_per_evaluated=totals[4]/totals[0])


def grade(data, indices, raw):
    scores = raw["scores"]
    assert scores.count(None) == raw["unavailable"]
    rows, confidences, brier = [], [], []
    for index, values in zip(indices, scores, strict=True):
        item = data[index]
        label = LABELS[item.label]
        prediction = "unknown"
        if values is not None:
            assert len(values) == 3 and all(type(v) in (float, int) and math.isfinite(v) for v in values)
            exps = [math.exp(x - max(values)) for x in values]
            probs = [x / sum(exps) for x in exps]
            prediction = LABELS[probs.index(max(probs))]
            confidences.append((max(probs), prediction == label))
            brier.append(sum((p - int(i == item.label))**2 for i, p in enumerate(probs)))
        rows.append({"id": item.key, "catalog": item.group, "task": item.task, "truth": label,
                     "stratum": item.stratum, "decision": prediction})
    buckets = Counter()
    for conf, hit in confidences:
        buckets[min(9, int(conf * 10))] += conf - hit
    report = metrics(rows, "decision")
    report.pop("learned_assessments")
    report.update(unsupported=sum(r["truth"] != "match" == r["decision"] for r in rows),
                  predictions="".join(str(LABELS.index(r["decision"])) for r in rows),
                  usage=quantify(raw), unavailable=raw["unavailable"],
                  mean_brier=mean(brier), ece10=sum(map(abs, buckets.values())) / len(confidences))
    return report


def assess(path):
    raw = json.loads(path.read_text())
    mode = raw["mode"]
    assert mode in ("role", "objective", *EXTENDED) and raw["revision"] == REVISION
    assert raw["batch"] == 16 and raw["seed"] == 196207
    assert tuple(raw["labels"]) == LABELS and raw["over_limit_training"] == 0
    data, parts, purged = partitions(mode)
    assert raw["purged"] == purged == []
    assert stamp([(e.pair.premise, e.pair.hypothesis) for e in data]) == raw["inputs"]
    assert raw["ids"] == {k: [data[i].key for i in ids] for k, ids in parts.items()}
    histories = raw["history"]
    assert [h["epoch"] for h in histories] == [1, 2, 3, 4]
    validation = []
    for item in histories:
        steps = item["training"]
        assert len(steps) == math.ceil(len(parts["fit"]) / raw["batch"])
        assert sum(step[1] for step in steps) == len(parts["fit"])
        result = grade(data, parts["validation"], item["validation"])
        value = item["validation_key"]
        assert abs(result["macro_f1"] - value[0]) < 1e-12 and value[1] == -result["unsupported"]
        validation.append(result)
    assert raw["selected_epoch"] == max(histories, key=lambda h: h["validation_key"])["epoch"]
    out = {"mode": mode, "revision": REVISION, "labels": LABELS, "sha256": file_sha(path),
           "validation_by_epoch": validation, "selected_epoch": raw["selected_epoch"],
           "examples": {key: len(ids) for key, ids in parts.items()},
           "catalogs": {key: len({data[i].group for i in ids}) for key, ids in parts.items()},
           "training_tokens": sum(step[2] for h in histories for step in h["training"]),
           "training_padded_tokens": sum(step[3] for h in histories for step in h["training"]),
           **{k: raw[k] for k in ("cpu_s", "wall_s", "maxrss_kib", "trainable", "checkpoint")}}
    for name in ("validation", "long", "controls"):
        before = grade(data, parts[name], raw["initial_" + name])
        after = validation[raw["selected_epoch"] - 1] if name == "validation" else grade(data, parts[name], raw[name])
        pairs = [(int(x) == data[i].label, int(y) == data[i].label) for i, x, y in zip(
            parts[name], before["predictions"], after["predictions"], strict=True)]
        out[name] = dict(before=before, after=after, gained=pairs.count((False, True)), lost=pairs.count((True, False)))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("receipts", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(list(map(assess, args.receipts)), indent=2, allow_nan=False))
