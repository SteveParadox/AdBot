"""Pre-join D/E/F, paired evidence and reviewer error comparison on public development material."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import random

from ..frozen import canonical, digest, parse
from .grade import RULES, grade, ratio
from .trial import comparison, trial
from .transfer import material, references


def labels(source, expected, observations):
    keys = references(source, expected, observations)
    pairs = defaultdict(list)
    for key, line in zip(keys, source.read_bytes().splitlines(), strict=True):
        row = parse(line)
        pair = digest(canonical([row["domain"], row["pair"]]))
        kind = {"directional": "counterfactual", "invariant": "paraphrase"}[
            row["change"]
        ]
        key[kind] = pair
        pairs[kind, pair].append(key["label"])
    if any(
        len(group) != 2 or (len(set(group)) == 1) != (kind == "paraphrase")
        for (kind, _), group in pairs.items()
    ):
        raise ValueError("Inconsistent labels or pair IDs")
    return keys


def impact(direct, critical, review):
    """Count objections separately from actual harm. Never turn an error into an abstention."""
    counts = Counter()
    for first, second, third, raw in zip(
        direct["judged"], critical, review["judged"], review["rows"], strict=True
    ):
        proposal = raw.get("actual", {})
        before, blind, after = (
            first["supported"],
            second["supported"],
            third["supported"],
        )
        counts["items"] += 1
        counts["shared_error"] += int(not before and not blind)
        counts["same_wrong_label"] += int(
            first["label"] == second["label"] != "error" and not first["exact"]
        )
        counts["corrected_label"] += int(not first["exact"] and third["exact"])
        counts["lost_label"] += int(first["exact"] and not third["exact"])
        counts["initially_exact"] += int(before)
        counts["corrected"] += int(not before and after)
        counts["lost"] += int(before and not after)
        counts["errors"] += int(third["label"] == "error")
        counts["unresolved"] += int(third["label"] == "unknown")
        counts["wrongly_unresolved"] += int(
            third["label"] == "unknown" and third["gold"] != "unknown"
        )
        counts["reviewed_with_objection"] += int(proposal.get("objections", 0) > 0)
        counts["objected_to_clean_positive"] += int(
            before and first["label"] == "match" and proposal.get("objections", 0) > 0
        )
        counts["unnecessary_objection"] += int(
            before
            and proposal.get("objections", 0) > 0
            and second["label"] != first["label"]
        )
        counts["critical_correct"] += int(blind)
        for k in ("objections", "checks", "controls", "unstable", "seeking"):
            counts[k] += proposal.get(k, 0)
        counts["us"] += raw["elapsed_us"]
        counts["incremental_us"] += raw["elapsed_us"] - first["elapsed_us"]
    return dict(
        counts, shared_wrong_rate=ratio(counts["shared_error"], counts["items"])
    )


def _grade(observations, keys, rows):
    results, judged = grade(observations, keys, rows)
    for entry in [results, *results["by_domain"].values()]:
        entry.pop("contradiction")
    return results, judged


def assess_runs(observations, keys, runs):
    for v in runs.values():
        v["summary"], v["judged"] = _grade(observations, keys, v["rows"])
    report = dict(
        scores={k: v["summary"] for k, v in runs.items()},
        changes={
            f"{x}-{y}": comparison(runs[x], runs[y])
            for x, y in (("D", "E"), ("E", "F"), ("D", "F"))
        },
        blind={},
        overlap={},
    )
    for arm in ("E", "F"):
        rows = []
        for entry in runs[arm]["rows"]:
            if "error" in entry:
                rows.append(entry)
                continue
            data = entry["actual"]
            rows.append(
                dict(
                    actual=dict(
                        label=data["critic"],
                        evidence=data["critic_evidence"],
                        method="independent",
                    ),
                    elapsed_us=0,
                )
            )
        score, judged = _grade(observations, keys, rows)
        for entry in [score, *score["by_domain"].values()]:
            entry.pop("p50_us")
            entry.pop("p95_us")
        report["blind"][arm] = score
        report["overlap"][arm] = impact(runs["D"], judged, runs[arm])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("commitment")
    parser.add_argument("revision")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    all_rows = material(args.source, args.commitment)
    order = list(range(len(all_rows)))
    random.Random(RULES["seed"]).shuffle(order)
    inputs = [all_rows[i] for i in order]
    manifest = dict(
        n=len(inputs),
        panel=args.commitment,
        observations=digest(canonical(inputs)),
        harness={
            name: digest(Path(__file__).with_name(name).read_bytes())
            for name in (
                "transfer.py",
                "challenges.py",
                "trial.py",
                "grade.py",
                "subject.py",
                "protocol.json",
            )
        },
    )
    frozen = {}
    for arm in ("D", "E", "F"):
        data = trial(inputs, args.revision, arm, local=True)
        raw = canonical(dict(data, split="challenges", commitments=manifest))
        frozen[arm] = digest(raw)
        (args.out / f"{arm}.json").write_bytes(raw)
    (args.out / "freeze.json").write_bytes(canonical(frozen))
    runs = {}
    for arm, sha in frozen.items():
        raw = (args.out / f"{arm}.json").read_bytes()
        if sha != digest(raw):
            raise ValueError("Forecast changed")
        runs[arm] = parse(raw)
    keys = labels(args.source, args.commitment, all_rows)
    report = assess_runs(inputs, [keys[i] for i in order], runs)
    (args.out / "report.json").write_bytes(canonical(report))
    for k, item in report["scores"].items():
        print(
            k,
            item["n"],
            item["correct"]["n"],
            item["correct_with_evidence"]["n"],
            item["macro_f1"],
            report["overlap"].get(k, {}),
        )


if __name__ == "__main__":
    main()
