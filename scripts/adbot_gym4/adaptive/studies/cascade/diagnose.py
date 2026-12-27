"""Post-score loss accounting on the frozen public records. No new inference or decisions."""

import argparse
from collections import Counter
from pathlib import Path

from scripts.adbot_gym4.adaptive import grade
from scripts.adbot_gym4.adaptive.studies.nli.predict import verify
from scripts.adbot_gym4.frozen import canonical, digest, parse

from .assess import references
from .infer import PANELS, inputs, plan
from .policy import VIEWS, records


def loss(row, key, trace, results, decisions):
    wanted = set(key["evidence"])
    direct = {row["passages"][i]["id"] for i in trace["refs"]}
    votes = [trace["calls"][v]["z"] for v in VIEWS if v in trace["calls"]]
    if decisions["cascade"]["supported"]:
        return "recovered"
    if not wanted <= direct:
        return "excluded_source"
    if direct != wanted:
        return "extra_source"
    if decisions["deep"]["supported"]:
        return "early_exit"
    if not any(p[1] > max(p[0], p[2]) for p in votes) and decisions["proof_only"]["label"] != "match":
        return "no_full_match_vote"
    if results["cascade"]["calls"] == 0:
        return "precheck"
    if len(direct) > 1 and decisions["both"]["label"] == "match":
        return "complementary_dissent"
    return "other"


def diagnose(out, summary):
    report = parse(summary.read_bytes())
    projections = []
    stats = {}
    for name in ("calibration", *PANELS):
        path, expected = inputs(name)
        verify(path, expected)
        observations = records(path)
        projections.extend(pair for row in observations for pair in plan(row, {}))
        if name == "calibration":
            continue
        path = out / f"{name}.pred"
        verify(path, report["forecasts"]["outputs"][name])
        file = out / f"{name}.jsonl"
        verify(file, report["evaluation_trace"]["panels"][name]["outputs"])
        rows, keys, _ = references(name, observations)
        counts, positives = Counter(), Counter()
        for obs, row, key, trace, pred in zip(
            observations, rows, keys, records(file), records(path), strict=True
        ):
            if obs["id"] != trace["id"] or trace["id"] != pred["id"]:
                raise ValueError("Prediction misaligned")
            results = pred["results"]
            judged = {
                arm: grade.check(row, key, results[arm])
                for arm in ("checked_base", "proof_only", "both", "deep", "cascade")
            }
            counts["multi_direct"] += int(len(trace["refs"]) > 1)
            counts["no_direct"] += int(not trace["refs"])
            if key["label"] == "match":
                positives[loss(row, key, trace, results, judged)] += 1
            if results["cascade"]["calls"] > 2:
                counts["third_or_fourth"] += 1
                counts["gained"] += int(judged["cascade"]["supported"] and not judged["both"]["supported"])
                counts["lost"] += int(judged["both"]["supported"] and not judged["cascade"]["supported"])
            a, b = [
                judged[arm]["label"] == "match" and not judged[arm]["supported"]
                for arm in ("checked_base", "cascade")
            ]
            counts["new_unsupported"] += int(b and not a)
            counts["avoided_unsupported"] += int(a and not b)
        stats[name] = dict(cases=counts, positive=positives)
    return dict(pair_text_digest=digest(canonical(projections)), panels=stats)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("summary", type=Path)
    args = cli.parse_args()
    print(canonical(diagnose(args.out, args.summary)).decode())
