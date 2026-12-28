"""After replay-memory.sh, compare whole panels and within-pair differences."""

import gzip
import itertools
import json
import math
from pathlib import Path


ARCHIVE = Path(__file__).parent / "results/memory"


def read(folder, name):
    return json.loads(gzip.decompress((folder / f"{name}.json.gz").read_bytes()))


def panel(folder):
    freeze, data = read(folder, "freeze"), read(folder, "summary")
    pairs = {}
    for (index, guided), row in zip(freeze["order"], data["observations"], strict=True):
        assert (row["design"], row["warm"]) == (index, guided)
        key = index, guided
        assert key not in pairs
        pairs[key] = row
    grouped = []
    for i in range(len(pairs) // 2):
        a, b = pairs[i, False], pairs[i, True]
        assert a["group"] == b["group"]
        grouped.append((a, b))
    assert 2 * len(grouped) == len(pairs)
    return freeze, grouped


def quantile(array, p):
    return sorted(array)[math.ceil(p * len(array)) - 1]


def arm(rows):
    total = {k: sum(r[k] for r in rows) for k in (
        "admitted", "complete", "supported", "unsupported", "false_completion",
        "duplicate", "suggested", "approved", "all_reads", "all_ms",
    )}
    jobs = [*rows, *(r["earlier"] for r in rows if r["earlier"])]
    total["jobs"] = len(jobs)
    total["started"] = sum(r["admitted"] for r in jobs)
    for k in ("calls", "tokens", "steps"):
        total[k] = sum(r[k] for r in jobs if r["admitted"])
    elapsed = [r["all_ms"] for r in rows]
    return dict(
        **total, p50_ms=quantile(elapsed, .5), p95_ms=quantile(elapsed, .95),
        reads_per_success=total["all_reads"] / total["complete"] if total["complete"] else None
    )


def compare(pairs):
    cold, warm = zip(*pairs)
    return dict(
        n=len(pairs), cold=arm(cold), warm=arm(warm),
        gains=sum(b["complete"] and not a["complete"] for a, b in pairs),
        losses=sum(a["complete"] and not b["complete"] for a, b in pairs),
        name_losses=sum(b["supported"] < a["supported"] for a, b in pairs),
    )


def main():
    headers, groups = zip(*(panel(ARCHIVE / f"history{i}") for i in range(33, 38)))
    assert len({f["panel"] for f in headers}) == len(headers)
    for h in headers:
        assert all(h[k] == headers[0][k] for k in ("app_tree", "revision", "budget", "prior_limit", "browser"))
    pairs = list(itertools.chain.from_iterable(groups))
    strata = sorted({a["group"] for a, _ in pairs})
    diff = []
    for drawn in itertools.product(groups, repeat=len(groups)):
        sample = list(itertools.chain.from_iterable(drawn))
        diff.append(sum(b["complete"] - a["complete"] for a, b in sample) / len(sample))
    print(json.dumps({
        "app_tree": headers[0]["app_tree"], "all": compare(pairs),
        "panels": len(groups), "resamples": len(diff),
        "paired_completion_difference_p025_p975": [quantile(diff, p) for p in (.025, .975)],
        "groups": {g: compare([pair for pair in pairs if pair[0]["group"] == g]) for g in strata},
    }, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
