"""Check two frozen application replays and the original catalog-separated refits."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from contrast import DIGEST, cases as authored

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "calibration-v4"
BASELINE = HERE.parent / "functional-reranking/results/baseline"
BEFORE = "14601773544e1928790d0a20b9065a041706f090"
AFTER = "11015f2ed3d9f0a63a1f1e7f185f7372a018a094"
BASE_SIGNALS = "d1739be2ccdd0f2234a9e1efa16a4b2e5cdd97c047bc4b4ed0d5096deda6cbe8"
SUFFIXES = ("", "_held_catalog", "_held_panel")


def save(path, data):
    with path.open("x") as stream:
        stream.write(json.dumps(data, indent=2, allow_nan=False) + "\n")


def transitions(rows, baseline="scope", tested="candidate"):
    return {
        "rows": len(rows),
        "truth": dict(sorted(Counter(r["truth"] for r in rows).items())),
        "before_correct": sum(r[baseline] == r["truth"] for r in rows),
        "after_correct": sum(r[tested] == r["truth"] for r in rows),
        "corrected": sum(r[baseline] != r["truth"] == r[tested] for r in rows),
        "lost": sum(r[baseline] == r["truth"] != r[tested] for r in rows),
        "before_false_positives": sum(r[baseline] == "match" != r["truth"] for r in rows),
        "after_false_positives": sum(r[tested] == "match" != r["truth"] for r in rows),
        "new_false_positives": sum(r[baseline] != "match" and r[tested] == "match" != r["truth"] for r in rows),
    }


def receipt(directory, revision, backend=None):
    data = json.loads((directory / "resources.json").read_text())
    if (data["revision"] != revision or data["ai_provider"] != "disabled"
            or data["limits"] != {"batch_rows": 64, "pairs": 512, "seconds": 180}):
        raise ValueError("Invalid resource receipt")
    if backend:
        for module, digest in data["source_digests"].items():
            path = backend / "app" / "agent" / f"{module}.py"
            if sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Wrong source file {path}")
    return data


def supplementary(dataset, directory, manifest):
    from report import read_jsonl

    rows = [{"id": item["id"], **annotation} for item, annotation in authored(dataset)]
    usage = {}
    for stage, revision in (("scope", BEFORE), ("candidate", AFTER)):
        prefix = "baseline" if stage == "scope" else "candidate"
        title = "contrast" if dataset == "contrasts" else dataset
        path = directory / f"{prefix}-{title}"
        meta = receipt(path, revision)
        if (meta["inputs"] != {f"{dataset}.json": DIGEST[dataset]}
                or meta["source_digests"] != manifest[stage]["source_digests"]):
            raise ValueError("Wrong authored inputs or runtime")
        signals = read_jsonl(path / "signals.jsonl")
        costs = read_jsonl(path / "timings.jsonl")
        if signals.keys() != costs.keys() or signals.keys() != {r["id"] for r in rows}:
            raise ValueError("Incomplete authored replay")
        summary, = meta["batches"]
        if any(r["unavailable"] or r["pairs"] + r["cache_hits"] > 8 for r in costs.values()):
            raise ValueError("Invalid cost")
        for k in ("tokens", "pairs", "cache_hits", "unavailable"):
            if summary[k] != sum(r[k] for r in costs.values()):
                raise ValueError(f"Unreconciled {k}")
        usage[stage] = summary
        for row in rows:
            row[stage] = signals[row["id"]]["prediction"]
    return {
        "total": transitions(rows), "usage": usage,
        "by_task": {task: transitions([r for r in rows if r["task"] == task])
                    for task in sorted({r["task"] for r in rows})},
        "errors": [row for row in rows if row["candidate"] != row["truth"]],
    }


def grade(backend, directory, out):
    sys.path[:0] = [str(backend.resolve()), str(STUDY)]
    from app.agent import membership
    import audit
    import crosscheck
    import transfer
    from report import read_jsonl

    candidate = directory / "candidate"
    manifest = {"scope": receipt(BASELINE, BEFORE), "candidate": receipt(candidate, AFTER, backend)}
    if (Path(membership.__file__).resolve().parents[2] != backend.resolve()
            or sha256((BASELINE / "signals.jsonl").read_bytes()).hexdigest() != BASE_SIGNALS
            or manifest["scope"]["asset"] != manifest["candidate"]["asset"]):
        raise ValueError("Wrong reference or model identity")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as scratch:
        run = Path(scratch)
        # Reuse the earlier complete score path, including all training
        # signatures and fold checks. Only the two compared stages change.
        audit.REVISIONS = {**audit.REVISIONS, "scope": BEFORE, "candidate": AFTER}
        for stage in audit.REVISIONS:
            source = {"scope": BASELINE, "candidate": candidate}.get(stage, STUDY / "results" / stage)
            (run / stage).symlink_to(source.resolve(), target_is_directory=True)
        audit.report(run, transfer.NEWDEV, run)
        crosscheck.compare(run, transfer.NEWDEV, run / "independent")
        shutil.copyfile(run / "independent/candidate-score.json", out / "newdev-score.json")
        assessment = json.loads((run / "diagnostics.json").read_text())
        votes = read_jsonl(run / "predictions.jsonl")
    columns = [stage + suffix for stage in ("scope", "candidate") for suffix in SUFFIXES]
    scores = {k: assessment["scores"][k] for k in columns}
    gates = {k: assessment["gates"][k] for k in columns}
    old = read_jsonl(BASELINE / "signals.jsonl")
    new = read_jsonl(candidate / "signals.jsonl")
    semantic, exact = [], []
    with (out / "predictions.jsonl").open("x") as stream:
        for panel in transfer.ALL:
            for item, annotation in transfer.cases(panel, transfer.NEWDEV):
                key = item["id"]
                entry = votes.pop(key)
                if entry["truth"] != annotation["truth"]:
                    raise ValueError("Changed label")
                row = {"id": key, "panel": panel, **annotation, "operation": item["operation"],
                       **{k: entry[k] for k in columns if k in entry}}
                if item["operation"] == "semantic":
                    review = membership.prepare(item)
                    if isinstance(review, membership.Review):
                        if review.exclusion_only:
                            row["challenge"] = "separate_activity"
                        elif review.dependent and "detail_offering" in new[key].get("features", {}):
                            row["challenge"] = "dependent_offer"
                    semantic.append(row)
                else:
                    exact.append(row)
                if old[key] != new[key]:
                    row["methods"] = [old[key]["method"], new[key]["method"]]
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    if votes:
        raise ValueError("Extra predictions")
    paired = {}
    for suffix in SUFFIXES:
        first, second = "scope" + suffix, "candidate" + suffix
        paired[second] = audit.comparisons(
            [{**row, "reference": row[first], "candidate": row[second]} for row in semantic],
            {"reference": scores[first], "candidate": scores[second]},
        )
        # The prior grader compares against v3. Check the immediately
        # preceding application separately on both diagnostic panels.
        gates[second]["diagnostic_regressions"] = [
            [p, metric] for p in ("challenge", "stress")
            for metric in ("macro_f1", "precision")
            if ((scores[second][p][metric] < scores[first][p][metric]) if metric == "macro_f1"
                else (scores[second][p][metric]["rate"] < scores[first][p][metric]["rate"]))
        ]
    result = {
        "scope": BEFORE, "candidate": AFTER, "assessments": len(semantic) + len(exact),
        "semantic": transitions(semantic), "exact": transitions(exact), "paired": paired, "gates": gates,
        "by_stratum": {name: transitions([r for r in semantic if r["stratum"] == name])
                       for name in sorted({r["stratum"] for r in semantic})},
        "by_challenge": {name: transitions([r for r in semantic if r.get("challenge") == name])
                         for name in ("separate_activity", "dependent_offer")},
        "usage": {stage: assessment["resources"][stage] for stage in manifest},
        "authored": {k: supplementary(k, directory, manifest) for k in DIGEST},
        "scores": scores,
    }
    save(out / "diagnostics.json", result)
    print(json.dumps({"semantic": result["semantic"], "gates": gates["candidate"]}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--runs", type=Path, default=HERE / "results")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    grade(args.backend, args.runs, args.out)
