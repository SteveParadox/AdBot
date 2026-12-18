"""Bounded assignment mechanism comparison, independent of retrieval and provider timing."""
from decimal import Decimal
import json
import math
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import time
from types import SimpleNamespace


def inventories():
    yield "shared_first_choice", 2, 50, [(0, 0, 10), (0, 1, 45), (1, 0, 20), (1, 1, 30)]
    yield "dense", 12, 500, [(r, c, 1 + (17 * r + 29 * c) % 31) for r in range(12) for c in range(14)]
    yield "adjacent_merchants", 20, 400, [(r, r + offset, 1 + offset) for r in range(84) for offset in range(2)]
    yield "one_quote_per_merchant", 20, 500, [(r, r, 1 + r % 13) for r in range(168)]


def summarize(samples):
    return {
        "median_us": statistics.median(samples),
        "p95_us": sorted(samples)[math.ceil(.95 * len(samples)) - 1],
        "raw_us": samples,
    }


def evaluate(root):
    sys.path.insert(0, str(root / "backend"))
    from app.research.offer_costs import affordable, by_cost, cheapest_assignment
    from app.research.shopping_request import _assign_secondary

    results = []
    for label, target, upper, quotes in inventories():
        request = SimpleNamespace(minimum=target, unit="products")
        candidates = {}
        for row, col, price in sorted(quotes, key=lambda q: q[2]):
            candidates.setdefault(row, {})[col] = {
                "row": row, "column": col, "currency": "EUR",
                "purchase_cost": {"combined": True, "strict": True, "upper": str(upper),
                                  "currency": "EUR", "amount": str(price)},
            }
        arms = {
            "cardinality_first": lambda: affordable(request, _assign_secondary(candidates)),
            "minimum_cost": lambda: affordable(request, cheapest_assignment(request, candidates)),
        }
        samples = {k: [] for k in arms}
        for i in range(26):
            for key in (arms if i % 2 == 0 else reversed(arms)):
                cpu, wall = time.process_time_ns(), time.perf_counter_ns()
                selected = arms[key]()
                dt, work = time.perf_counter_ns() - wall, time.process_time_ns() - cpu
                assert len({p["row"] for p in selected}) == len({p["column"] for p in selected}) == len(selected)
                cost = sum(map(by_cost, selected), Decimal(0))
                assert cost < upper
                if i:
                    samples[key].append((len(selected), str(cost), dt / 1000, work / 1000))
        for key, trials in samples.items():
            assert len({pair[:2] for pair in trials}) == 1
            results.append({
                "input": label, "policy": key, "edges": len(quotes), "requested": target,
                "limit_eur_exclusive": upper, "selected": trials[0][0], "subtotal_eur": trials[0][1],
                "wall": summarize([t[2] for t in trials]), "cpu": summarize([t[3] for t in trials]),
            })
    return {
        "revision": subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip(),
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "warmups_per_arm": 1, "timed_per_arm": 25, "workloads": results,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1]).resolve()), indent=2))
