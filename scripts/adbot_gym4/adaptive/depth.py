"""Equal-budget reading-depth comparison. Host only. No grading before all predictions freeze."""

from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path
from random import Random
from statistics import median

from .grade import grade, ratio, summary
from .trial import HERE, RULES, canonical, comparison, digest, parse, source, trial

ARMS = tuple(RULES["routing_controls"])


def _read(path, expected):
    content = path.read_bytes()
    if digest(content) != expected:
        raise ValueError("Panel commitment mismatch")
    rows = list(map(parse, content.splitlines()))
    unique = {r["id"]: r for r in rows}
    if not rows or len(rows) != len(unique):
        raise ValueError("Missing or duplicate records")
    return unique


def difficulty(label):
    if value := label.get("difficulty"):
        return value
    flags = set(label["flags"])
    if flags & {
        "dependency",
        "alternative",
        "conflict",
        "multi_passage",
        "attribution",
    }:
        return "compound"
    return "context" if "multi" in flags else "simple"


def _work(measured, keys, judged):
    arms = [r.get("actual", {}) for r in measured["rows"]]
    groups = {}
    for d in sorted({difficulty(k) for k in keys}):
        members = [i for i, k in enumerate(keys) if difficulty(k) == d]
        part = summary([judged[i] for i in members])
        groups[d] = {
            k: part[k]
            for k in (
                "n",
                "correct",
                "correct_with_evidence",
                "macro_f1",
                "p50_us",
                "p95_us",
                "wrong_abstention",
                "unsupported_acceptance",
            )
        }
        groups[d]["levels"] = Counter(
            str(arms[i].get("level", "fixed")) for i in members
        )
    return dict(
        by_difficulty=groups,
        levels=Counter(str(r.get("level", "fixed")) for r in arms),
        checks=sum(r.get("checks", 0) for r in arms),
        controls=sum(r.get("controls", 0) for r in arms),
        errors=sum("error" in row for row in measured["rows"]),
        seconds_over_limit=sum(
            row["elapsed_us"] > RULES["limits"]["semantic"]["seconds"] * 10**6
            for row in measured["rows"]
        ),
    )


def _pair(left, right, keys):
    paired = comparison(left, right)
    changed = Counter()
    by_difficulty = {}
    for prior, now, data, k in zip(
        left["judged"], right["judged"], right["rows"], keys, strict=True
    ):
        level = data.get("actual", {}).get("level", 0)
        outcome = (
            "same"
            if prior["supported"] == now["supported"]
            else ("gained" if now["supported"] else "lost")
        )
        changed[f"{level}/{outcome}"] += 1
        by_difficulty.setdefault(difficulty(k), Counter())[outcome] += 1
    return {**paired, "adaptive_by_level": changed, "by_difficulty": by_difficulty}


def compare_runs(inputs, keys, raw, panel, split):
    if set(inputs) != set(keys) or len(inputs) != panel["count"]:
        raise ValueError("Unpaired difficulty panel")
    seeds = RULES["order_seeds"]
    measures = {}
    paired = {}
    originals = {}
    for mode in ARMS:
        elapsed = []
        rows_by_id = {}
        predictions = {}
        for seed in seeds:
            ids = sorted(inputs)
            Random(seed).shuffle(ids)
            work = raw[f"{mode}-{seed}"]
            if (
                work["arm"] != mode
                or work["source"]["grade.py"] != source()["grade.py"]
                or work["source"]["protocol.json"] != source()["protocol.json"]
                or work.get("order") != digest(canonical(ids))
            ):
                raise ValueError("Reader inputs changed")
            for key, row in zip(ids, work["rows"], strict=True):
                elapsed.append(row["elapsed_us"])
                output = {k: v for k, v in row.items() if k != "elapsed_us"}
                if predictions.setdefault(key, output) != output:
                    raise ValueError(
                        "A supposedly deterministic reading changed across orderings"
                    )
                rows_by_id.setdefault(key, []).append(row["elapsed_us"])
        rows = [
            dict(predictions[i], elapsed_us=int(median(rows_by_id[i])))
            for i in sorted(inputs)
        ]
        labels = [keys[i] for i in sorted(inputs)]
        score, judged = grade([inputs[i] for i in sorted(inputs)], labels, rows)
        originals[mode] = dict(
            split=split, commitments=panel, source=source(), judged=judged, rows=rows
        )
        measures[mode] = dict(
            metrics=score,
            attempts=len(elapsed),
            calls=0,
            tokens=0,
            price_basis="deterministic CPU only",
            p50_us=median(elapsed),
            p95_us=sorted(elapsed)[math.ceil(0.95 * len(elapsed)) - 1],
            elapsed_over_budget=ratio(
                sum(
                    t > RULES["limits"]["semantic"]["seconds"] * 10**6 for t in elapsed
                ),
                len(elapsed),
            ),
            work=_work({"rows": rows}, labels, judged),
        )
    for control in ("shallow", "deep"):
        paired[control] = _pair(originals[control], originals["adaptive"], labels)
    return dict(split=split, source=source(), measurements=measures, comparisons=paired)


def run(revision, split, folder, panel, out, *, local=False, replay=False):
    inputs = _read(folder / "inputs.jsonl", panel["inputs"])
    if len(inputs) != panel["count"]:
        raise ValueError("Wrong reader population")
    if not replay:
        out.mkdir(parents=True, exist_ok=False)
        frozen = {}
        for i, seed in enumerate(RULES["order_seeds"]):
            ids = sorted(inputs)
            Random(seed).shuffle(ids)
            for mode in (*ARMS[i:], *ARMS[:i]):
                work = trial([inputs[k] for k in ids], revision, mode, local=local)
                work.update(order=digest(canonical(ids)))
                name = f"{mode}-{seed}"
                predicted = canonical(work) + b"\n"
                (out / (name + ".json")).write_bytes(predicted)
                frozen[name] = digest(predicted)
        (out / "frozen.json").write_bytes(
            canonical(
                dict(
                    panel=panel,
                    split=split,
                    revision=revision,
                    source=source(),
                    depth=digest(Path(__file__).read_bytes()),
                    predicted=frozen,
                )
            )
            + b"\n"
        )
    seal = parse((out / "frozen.json").read_bytes())
    if (
        seal["panel"] != panel
        or seal["split"] != split
        or seal["revision"] != revision
        or set(seal["predicted"])
        != {f"{a}-{s}" for a in ARMS for s in RULES["order_seeds"]}
    ):
        raise ValueError("Different run")
    raw = {}
    for name, sha in seal["predicted"].items():
        content = (out / (name + ".json")).read_bytes()
        if digest(content) != sha:
            raise ValueError("Changed reading")
        r = parse(content)
        if (
            r["source"] != seal["source"]
            or r["build"]["revision"] != revision
            or r["arm"] != name.partition("-")[0]
        ):
            raise ValueError("Calculator changed across trials")
        raw[name] = r
    if len({m["build"]["app_tree"] for m in raw.values()}) != 1:
        raise ValueError("Unequal candidate trees")
    keys = _read(folder / "keys.jsonl", panel["keys"])
    report = compare_runs(inputs, keys, raw, panel, split)
    report["source"] = seal["source"]
    data = canonical(report) + b"\n"
    if replay:
        if data != (out / "report.json").read_bytes():
            raise ValueError("Scores differ from independent replay")
    else:
        (out / "report.json").write_bytes(data)
    for mode, r in report["measurements"].items():
        result = r["metrics"]
        print(
            mode,
            result["correct"],
            result["correct_with_evidence"],
            result["macro_f1"],
            r["work"]["levels"],
            r["p50_us"],
            r["p95_us"],
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--revision", required=True)
    p.add_argument("--split", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--folder", type=Path)
    p.add_argument("--public-local", action="store_true")
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    if args.public_local and (
        args.split not in {"phase4", "routing_pairs", "coordination", "retell"}
        or args.manifest
        or args.folder
    ):
        raise ValueError("Public diagnostic mode only")
    folder = args.folder or HERE / "public" / args.split
    manifest = args.manifest or (
        folder / "manifest.json"
        if args.split in {"routing_pairs", "coordination", "retell"}
        else HERE / "panels.json"
    )
    panel = parse(manifest.read_bytes())[args.split]
    run(
        args.revision,
        args.split,
        folder,
        panel,
        args.out,
        local=args.public_local,
        replay=args.replay,
    )


if __name__ == "__main__":
    main()
