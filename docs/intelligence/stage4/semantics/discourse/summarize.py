"""Aggregate only the observations whose full preparation differed between the two executions."""
from argparse import ArgumentParser
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paired import digest, release  # noqa: E402


def check_sources(root, source):
    """Compare the manifest to the released inputs, never to worker claims."""
    sealed = json.loads((root / "manifest.json").read_text())
    selected = sealed["changed"].copy()
    expected = []
    for panel, item, truth in release(source):
        name = panel + "/" + item["id"]
        key = digest(name)[:32]
        if key not in selected:
            continue
        if selected.pop(key) != {"key": name, "truth": truth}:
            raise ValueError("Changed reference answer")
        expected.append(dict(item, id=key))
    if selected or digest(expected) != sealed["data"]:
        raise ValueError("Mismatched released inputs")


def inspect(root, role, seal, inputs):
    rows = [json.loads(line) for line in (root / f"{role}.jsonl").read_text().splitlines()]
    header, *observations = rows
    if header["revision"] != seal[role] or header["data"] != seal["data"]:
        raise ValueError("Mismatched revision or input")
    if [r["id"] for r in observations] != list(inputs):
        raise ValueError("Missing, duplicate or reordered records")
    for r in observations:
        row = inputs[r["id"]]
        cost = r["usage"]
        if (cost["unavailable"] or any(type(t) is not int or t < 0 for t in cost.values())
                or cost["pairs"] + cost["cache_hits"] > 8 or r["method"] == "unavailable"):
            raise ValueError("Faulted or invalid accounting")
        if r["prediction"] not in {"match", "nonmatch", "unknown"}:
            raise ValueError("Invalid prediction")
        if r["prediction"] == "unknown" and r["excerpt"] is not None:
            raise ValueError("Unexpected excerpt")
        if r["prediction"] != "unknown" and r["excerpt"] != digest(row["description"]):
            raise ValueError("Missing full-text evidence")
    return header["asset"], {r["id"]: r for r in observations}


def measures(rows, role):
    valid = sum(z["truth"] == z[role]["prediction"] for z in rows)
    positives = [z for z in rows if z[role]["prediction"] == "match"]
    correct = sum(z["truth"] == "match" for z in positives)
    elapsed = sorted(z[role]["usage"]["elapsed_us"] / 1000 for z in rows)
    return {
        "assessments": len(rows), "correct": valid, "asserted_matches": len(positives),
        "unsupported_matches": len(positives) - correct,
        "confusion": Counter(z["truth"] + "_to_" + z[role]["prediction"] for z in rows),
        "methods": Counter(z[role]["method"] for z in rows),
        "cost": {
            k: sum(z[role]["usage"][k] for z in rows)
            for k in ("tokens", "pairs", "cache_hits", "elapsed_us", "cpu_us")
        },
        "median_ms": median(elapsed), "p95_ms": elapsed[math.ceil(len(elapsed) * .95) - 1],
    }


def summarize(root):
    manifest = json.loads((root / "manifest.json").read_text())
    projection = json.loads((root / "projection.json").read_text())
    inputs = {row["id"]: row for row in projection}
    if (len(inputs) != len(projection) or list(inputs) != list(manifest["changed"])
            or digest(projection) != manifest["data"]):
        raise ValueError("Changed evaluation set")
    asset, old = inspect(root, "baseline", manifest, inputs)
    proposed_asset, new = inspect(root, "candidate", manifest, inputs)
    if asset != proposed_asset:
        raise ValueError("Different assets")
    compared = [{**r, "baseline": old[k], "candidate": new[k]} for k, r in manifest["changed"].items()]
    result = {}
    for group in sorted({r["key"].partition("/")[0] for r in compared}) + ["pooled"]:
        rows = [r for r in compared if group == "pooled" or r["key"].startswith(group + "/")]
        changed = [r for r in rows if r["baseline"]["prediction"] != r["candidate"]["prediction"]]
        result[group] = {
            "baseline": measures(rows, "baseline"), "candidate": measures(rows, "candidate"),
            "changed_predictions": len(changed),
            "gained": [r["key"] for r in changed if r["candidate"]["prediction"] == r["truth"]],
            "lost": [r["key"] for r in changed if r["baseline"]["prediction"] == r["truth"]],
            "wrong_both": [
                r["key"] for r in changed if r["truth"] not in (r["baseline"]["prediction"], r["candidate"]["prediction"])
            ],
        }
    return result


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    check_sources(args.directory, args.source)
    print(json.dumps(summarize(args.directory), sort_keys=True, indent=2, allow_nan=False))
