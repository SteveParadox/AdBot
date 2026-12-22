"""Study validation-derived abstention thresholds on archived logits, without inference."""

import argparse
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from grade import assess, metrics  # noqa: E402
from pairs import LABELS, partitions  # noqa: E402

PENALTY = {"match": 9, "nonmatch": 3}
GRID = [n / 20 for n in range(21)] + [None]


@dataclass(frozen=True)
class Proposal:
    label: str
    score: float


def propose(scores):
    if scores is None:
        return Proposal("unknown", 0.0)
    if len(scores) != 3 or not all(map(math.isfinite, scores)):
        raise ValueError("Invalid logits")
    peak = max(scores)
    exp = [math.exp(x - peak) for x in scores]
    probabilities = [x / sum(exp) for x in exp]
    p = max(probabilities)
    return Proposal(LABELS[probabilities.index(p)], p)


def keep(proposal, threshold):
    return threshold is not None and proposal.score >= threshold


def decide(proposal, thresholds):
    if proposal.label != "unknown" and keep(proposal, thresholds[proposal.label]):
        return proposal.label
    return "unknown"


def select(catalogs):
    """Choose once per sign. Each catalog contains (proposal, truth) pairs."""
    if len(catalogs) < 2 or not all(catalogs.values()):
        raise ValueError("At least two nonempty validation catalogs required")
    result = {}
    for sign, penalty in PENALTY.items():
        ranking = []
        for cutoff in GRID:
            rates = []
            successes = errors = 0
            for rows in catalogs.values():
                accepted = [y for x, y in rows if x.label == sign and keep(x, cutoff)]
                correct = accepted.count(sign)
                wrong = len(accepted) - correct
                successes += correct
                errors += wrong
                rates.append(Fraction(correct - penalty * wrong, len(rows)))
            total = sum(rates)
            worst = (total - max(rates)) / (len(rates) - 1)
            key = (
                worst,
                total / len(rates),
                -errors,
                successes,
                2 if cutoff is None else cutoff,
            )
            ranking.append((key, cutoff))
        result[sign] = max(ranking)[1]
    return result


def validation_policy(items, proposals):
    catalogs = {}
    for item, proposal in zip(items, proposals, strict=True):
        if item.split != "validation":
            raise ValueError("Only validation catalogs may set thresholds")
        catalogs.setdefault(item.group, []).append((proposal, LABELS[item.label]))
    chosen = select(catalogs)
    folds = {
        group: select({key: rows for key, rows in catalogs.items() if key != group})
        for group in sorted(catalogs)
    }
    return chosen, folds


def describe(rows, field):
    scores = metrics(rows, field)
    scores.pop("learned_assessments")
    for sign in PENALTY:
        scores["unsupported_" + sign] = sum(
            r[field] == sign != r["truth"] for r in rows
        )
    scores["predictions"] = "".join(str(LABELS.index(r[field])) for r in rows)
    return scores


def compare(items, proposals, thresholds, folds=None):
    rows = []
    for item, proposal in zip(items, proposals, strict=True):
        threshold = thresholds if folds is None else folds[item.group]
        rows.append(
            dict(
                catalog=item.group,
                task=item.task,
                truth=LABELS[item.label],
                stratum=item.stratum,
                baseline=proposal.label,
                selective=decide(proposal, threshold),
            )
        )
    withheld = [r for r in rows if r["baseline"] != r["selective"]]
    return {
        "baseline": describe(rows, "baseline"),
        "selective": describe(rows, "selective"),
        "withheld_correct": dict(
            Counter(r["baseline"] for r in withheld if r["truth"] == r["baseline"])
        ),
        "withheld_incorrect": dict(
            Counter(r["baseline"] for r in withheld if r["truth"] != r["baseline"])
        ),
    }


def run(path):
    # The original grader verifies record order, input digests, split membership
    # and checkpoint selection. Its aggregate grades never enter select().
    source = assess(path)
    raw = json.loads(path.read_text())
    data, split, _ = partitions(source["mode"])
    validation = raw["history"][source["selected_epoch"] - 1]["validation"]
    examples = [data[i] for i in split["validation"]]
    proposals = list(map(propose, validation["scores"]))
    thresholds, folds = validation_policy(examples, proposals)
    result = {
        key: source[key]
        for key in ("mode", "sha256", "selected_epoch", "checkpoint", "labels")
    }
    result.update(thresholds=thresholds, leave_one_out=folds)
    result["validation"] = compare(examples, proposals, thresholds, folds)
    for panel in ("long", "controls"):
        items = [data[i] for i in split[panel]]
        proposals = list(map(propose, raw[panel]["scores"]))
        result[panel] = compare(items, proposals, thresholds)
    for panel in ("validation", "long", "controls"):
        for key, value in result[panel]["baseline"].items():
            if (
                not key.startswith("unsupported_")
                and source[panel]["after"][key] != value
            ):
                raise ValueError(f"Baseline mismatch in {panel} for {key}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("receipts", nargs="+", type=Path)
    print(
        json.dumps(
            [run(path) for path in parser.parse_args().receipts],
            indent=2,
            allow_nan=False,
        )
    )
