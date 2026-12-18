"""Retired-panel sensitivity test. Refit the same estimator and verify the reference prediction digest."""

import argparse
from pathlib import Path
import sys
import json


def read(path):
    data = [json.loads(line) for line in path.read_text().splitlines()]
    result = {r["id"]: r for r in data}
    assert len(result) == len(data)
    return result


def study(repo, data, dest):
    temporal = repo / "docs/intelligence/stage4/semantics/calibration-v4/temporal"
    inputs = temporal / "results"
    sys.path[:0] = [str(repo / "backend"), str(temporal), str(temporal.parent)]
    from app.agent import membership

    assert Path(membership.__file__).resolve().is_relative_to(repo)
    import paired
    from transfer import ALL, NEWDEV, TRAIN
    from audit import gate
    from report import metrics, policy

    observations = read(data / "syntax.probes.jsonl") | read(
        data / "extra-syntax.probes.jsonl"
    )
    parses = read(data / "syntax.out.jsonl") | read(data / "extra-syntax.out.jsonl")
    supplemental = read(data / "missed-syntax.probes.jsonl")
    assert {k for k, v in observations.items() if None in v.values()} == set(
        supplemental
    )
    observations.update(supplemental)
    assert set(observations) == set(parses)
    assert not any(None in row.values() for row in observations.values())
    rows, _ = paired.gather(NEWDEV, inputs, inputs / "additional-pairs.jsonl", None)
    assert {r["id"] for r in rows} == set(parses)
    role = ("contradiction", "entailment", "neutral")
    for row in rows:
        if "features" not in row:
            continue
        parse = parses[row["id"]]
        signal = observations[row["id"]]
        eligible = parse.get("distinct") == 1 and not parse.get("multi")
        f = row["features"]
        f["projected"] = float(eligible)
        for kind in ("np", "sentence"):
            for key in ("example", "identity", "function"):
                name = kind + "_" + key
                f[name] = policy.log_odds(signal[name]) if eligible else 0.0
            for i, sub in enumerate(role):
                f[kind + "_" + sub] = (
                    policy.log_odds(signal[kind + "_role"][i]) if eligible else 0.0
                )
    arms = {"control": ((), ())}
    for kind in ("np", "sentence"):
        additions = tuple(kind + "_" + k for k in role)
        for name in ("identity", "function", "example"):
            arms[kind + "_" + name] = (
                ("focus_", "reverse_"),
                ("projected", kind + "_" + name, *additions),
            )
        arms[kind + "_role"] = (("focus_",), ("projected", *additions))
        arms[kind + "_direct"] = (
            ("focus_", "reverse_"),
            ("projected", kind + "_identity", kind + "_function"),
        )
    results = {}
    for arm, (drop, use) in arms.items():
        fields = tuple(k for k in policy._WEIGHTS if not k.startswith(drop)) + use
        for group in (None, "panel", "catalog"):
            key = arm + ("_held_" + group if group else "")
            paired.predict(rows, fields, key, group)
            values = {}
            for panel in ALL:
                view = [r for r in rows if r["panel"] == panel]
                m = metrics(view, key)
                m.pop("learned_assessments")
                m["generic_controls_asserted"] = sum(
                    r["stratum"] == "generic_control"
                    and r["truth"] == "nonmatch"
                    and r[key] == "match"
                    for r in view
                )
                values[panel] = m
            results[key] = dict(
                scores=values, gates={p: gate(values[p]) for p in TRAIN}
            )
            print(key, *(round(m["macro_f1"], 4) for m in values.values()), flush=True)
    control = {
        r["id"]: [
            r["control" + suffix] for suffix in ("", "_held_panel", "_held_catalog")
        ]
        for r in rows
    }
    digest = paired.control_digest(control)
    assert (
        digest
        == json.loads((inputs / "diagnostics.json").read_text())[
            "four_panel_control_digest"
        ]
    )
    dest.mkdir(parents=True, exist_ok=True)
    paired.save(
        dest / "refit.json",
        dict(
            frozen=digest,
            splits=ALL,
            arms=arms,
            scores=results,
            active=sum(r.get("features", {}).get("projected", 0) for r in rows),
        ),
    )
    with (dest / "predictions.jsonl").open("x") as out:
        for r in rows:
            print(
                json.dumps(
                    {"id": r["id"], "votes": [r[key] for key in results]},
                    separators=(",", ":"),
                ),
                file=out,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("repo", type=Path)
    cli.add_argument("data", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    study(args.repo.resolve(), args.data, args.destination)
