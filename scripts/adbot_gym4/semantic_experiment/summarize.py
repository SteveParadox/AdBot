"""Descriptive uncertainty, attribution and calibration on the fixed public diagnostic."""

from collections import Counter
import json
import math
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe import HERE, LABELS, panel, metrics  # noqa: E402


def rate(k, n):
    if not n:
        return dict(correct=k, total=n, rate=None, wilson95=None)
    p = k / n
    z = 1.96
    mid = p + z * z / (2 * n)
    spread = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    bounds = [(mid + s * spread) / (1 + z * z / n) for s in (-1, 1)]
    return dict(correct=k, total=n, rate=p, wilson95=bounds)


def summarize(rows, records, raw, name):
    def prediction(row):
        return row["verdicts"][name]["prediction"]

    domains = sorted({row["domain"] for row in rows})
    grouped = {}
    by_label = {}
    for d in domains:
        group = [r for r in rows if r["domain"] == d]
        grouped[d] = rate(sum(r["exact"][name] for r in group), len(group))
        by_label[d] = Counter((r["truth"], prediction(r)) for r in group)
    rng = random.Random(8192)
    boot = []
    for _ in range(2000):
        aggregate = Counter()
        for d in rng.choices(domains, k=len(domains)):
            aggregate.update(by_label[d])
        f1 = []
        for label in LABELS:
            total = sum(aggregate[label, other] + aggregate[other, label] for other in LABELS)
            f1.append(2 * aggregate[label, label] / total if total else 0)
        boot.append(sum(f1) / 3)
    accepted = [r for r in rows if prediction(r) == "match"]
    determinate = [r for r in rows if r["truth"] != "unknown"]
    classified = [r for r in rows if prediction(r) != "unknown"]
    hits = sum(r["truth"] == "match" for r in accepted)
    correct_citations = sum(
        r["verdicts"][name]["evidence"] == records[id(r)].parts[r["gold"]][1] and r["truth"] == "match"
        for r in accepted
    )
    return dict(
        precision=rate(hits, len(accepted)),
        recall=rate(hits, sum(r["truth"] == "match" for r in rows)),
        exact=rate(sum(r["exact"][name] for r in rows), len(rows)),
        selective_accuracy=rate(sum(r["exact"][name] for r in classified), len(classified)),
        incorrect_abstention=rate(sum(prediction(r) == "unknown" for r in determinate), len(determinate)),
        appropriate_abstention=rate(
            sum(prediction(r) == r["truth"] == "unknown" for r in rows), len(rows) - len(determinate)
        ),
        accepted_with_exact_correct_witness=rate(correct_citations, len(accepted)),
        grouped_macro_f1_bootstrap95=[sorted(boot)[49], sorted(boot)[1949]],
        domain_exact=grouped,
        matrix=raw["metrics"]["evaluation"]["verdicts"][name]["matrix"],
    )


def calibration(raw, indices):
    # Positive class diagnostics use the native entailment score. These are
    # descriptive only, since NLI was not trained for category membership.
    summaries = {}
    for key in ("deberta", "modernbert"):
        pairs = []
        for i in indices:
            row = raw["predictions"][i]
            p = raw[key]["values"][i][row["ranks"]["attributed"]][0]
            pairs.append((p, int(row["truth"] == "match")))
        bins = [[] for _ in range(5)]
        for p, y in pairs:
            bins[min(4, int(5 * p))].append(p - y)
        summaries[key] = dict(
            brier=sum((p - y) ** 2 for p, y in pairs) / len(pairs),
            ece5=sum(abs(sum(bucket)) for bucket in bins) / len(pairs),
            n=len(pairs),
            risk_coverage=[
                dict(
                    threshold=t,
                    accepted=sum(p >= t for p, _ in pairs),
                    incorrect=rate(sum(p >= t and not y for p, y in pairs), sum(p >= t for p, _ in pairs)),
                )
                for t in (0.0, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99)
            ],
        )
    return summaries


def calculate():
    data = {}
    summary = {}
    for batch in (1, 4):
        raw = json.loads((HERE / f"batch{batch}.json").read_text())
        data[batch] = raw["predictions"]
        if raw["metrics"] != metrics(data[batch]):
            raise ValueError("Metric replay failed")
        records = {}
        for case, row in zip(panel(), data[batch], strict=True):
            if (case.domain, case.gold, case.answer, case.split) != (
                row["domain"],
                row["gold"],
                row["truth"],
                row["split"],
            ):
                raise ValueError("Panel and trial do not align")
            records[id(row)] = case
        indices = [i for i, r in enumerate(data[batch]) if r["split"] == "evaluation"]
        evaluated = [data[batch][i] for i in indices]
        families = evaluated[0]["verdicts"]
        summary[str(batch)] = dict(
            metrics={k: summarize(evaluated, records, raw, k) for k in families},
            calibration=calibration(raw, indices),
        )
    summary["decisions_changed_in_evaluation"] = {
        name: sum(
            data[1][i]["verdicts"][name]["prediction"] != data[4][i]["verdicts"][name]["prediction"] for i in indices
        )
        for name in families
    }
    return summary


if __name__ == "__main__":
    print(json.dumps(calculate(), sort_keys=True, allow_nan=False, separators=(",", ":")))
