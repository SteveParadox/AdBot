"""Recheck evidence tiers on synthetic training items and released panels from #54."""

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from app.agent.membership import evaluate, _ROLE_BOUNDS


def score(correct, n):
    z = 1.96
    p = correct / n
    lower = (
        p + z * z / (2 * n) - z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    ) / (1 + z * z / n)
    return dict(correct=correct, n=n, lower95=round(lower, 4))


revision = "ffda589da8e6f9dc9c1a1e76b635940998506355"
base = "docs/intelligence/stage4/semantics/released-"
sources = {}
bins = defaultdict(Counter)
by_panel = {}
for path in (
    "v1/development",
    "v1/blind",
    "v1/controls",
    "newdev/original/development",
    "reserve1/reserve",
    "longcatalog/development",
    "role_fit",
    "modifier_fit",
    "context_fit",
    "scope_fit",
):
    data = (
        Path(__file__).with_name(path + ".jsonl").read_bytes()
        if path.endswith("_fit")
        else subprocess.check_output(
            ["git", "show", revision + ":" + base + path + ".json"]
        )
    )
    sources[path] = hashlib.sha256(data).hexdigest()
    counts = Counter()
    for row in (
        map(json.loads, data.splitlines())
        if path.endswith("_fit")
        else json.loads(data)
    ):
        row.setdefault("operation", "semantic")
        truth = row.pop("truth")
        item = {
            k: row[k]
            for k in (
                "name",
                "label",
                "subject",
                "description",
                "objective",
                "tags",
                "operation",
                "requested_label",
            )
            if k in row
        }
        (result,) = evaluate([item])
        kind, decision = result["method"], result["prediction"]
        if kind == "modified":
            counts["additional_correct_vs_abstain"] += int(decision == truth) - int(
                truth == "unknown"
            )
        if decision != "unknown":
            assert result["evidence"]
            bins[kind][decision == truth] += 1
        if row["operation"] == "semantic":
            counts["total"] += 1
            counts["correct"] += decision == truth
            counts["incorrect_abstentions"] += (
                decision == "unknown" and truth != "unknown"
            )
            counts["unsupported_match"] += decision == "match" and truth != "match"
            counts["unsupported_nonmatch"] += (
                decision == "nonmatch" and truth != "nonmatch"
            )
    by_panel[path] = counts

tiers = {k: score(v[True], v.total()) for k, v in bins.items()}
assert {k: tiers[k]["lower95"] for k in _ROLE_BOUNDS} == _ROLE_BOUNDS
json.dump(
    dict(source=revision, sha256=sources, tiers=tiers, diagnostics=by_panel),
    sys.stdout,
    indent=2,
    sort_keys=True,
)
print()
