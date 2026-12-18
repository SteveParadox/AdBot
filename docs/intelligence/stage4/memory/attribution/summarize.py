"""Validate and summarize the frozen, synthetic field recall traces offline."""
import ast
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
PROBE = "bdc9a973a38d2bc2a5a2547a4e6a0471dd4bf1bca334477d6f8b132aacc71986"
SERIES = {
    "before": ("0bc786a1805b338e4aa936e9b68e6f778c9a6b2d", 2),
    "binding": ("883ed46e34d21f284f87b62038c036d7808e6f3e", 1),
    "observation": ("85aa38937195561801d316e127fe42a7e5e6addd", 2),
    "articles": ("33a8eb6c8b159d7e25227cc3e7a124c2f3eaf986", 2),
    "after": ("ee96a001a3c71d759d820565bddff213cc06af53", 2),
}


def design():
    data = (HERE / "probe.py").read_bytes()
    if hashlib.sha256(data).hexdigest() != PROBE:
        raise ValueError("Changed evaluation protocol")
    # No runtime imports, database, browser, API access or simulator needed.
    constants = {node.targets[0].id: ast.literal_eval(node.value)
                 for node in ast.parse(data).body if isinstance(node, ast.Assign)}
    sources, missing = {}, {}
    for name, field, group in constants["GROUPS"]:
        sources.update({f"{name}-{i}": (name, field) for i in range(len(group))})
        missing[f"{name}-missing"] = name
    observations = {(task, variant, domain, limit, trial)
                    for variant, entries in (("original", {k: v[0] for k, v in sources.items()}), ("absent", missing))
                    for task, domain in entries.items() for limit in constants["MEASURE"]
                    for trial in range(1, constants["TRIALS"] + 1)}
    return sources, observations


def distribution(samples):
    values = sorted(samples)
    return {"median": round(median(values), 3), "p95": round(values[math.ceil(.95 * len(values)) - 1], 3)}


def interval(hits, n):
    """Descriptive 95% Wilson bounds on unique tasks, never repeated timings."""
    z, p = 1.959963984540054, hits / n
    center = p + z**2 / (2*n)
    spread = z * math.sqrt(p*(1-p) / n + z**2 / (4*n*n))
    return [round(x / (1 + z**2/n), 4) for x in (center - spread, center + spread)]


def validate(path, sources, observations):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    jobs = [r for r in rows if r["kind"] == "source"]
    reads = [r for r in rows if r["kind"] == "recall"]
    rss = [r["peak_process_kib"] for r in rows if r["kind"] == "resources"]
    if (len(rows) != len(sources) + len(observations) + 1 or len(rss) != 1
            or Counter((r["task"], r["field"]) for r in jobs) != Counter((k, v[1]) for k, v in sources.items())
            or Counter((r["task"], r["variant"], r["domain"], r["budget"], r["trial"]) for r in reads)
            != Counter(observations)):
        raise ValueError(f"Missing, duplicate or unexpected observations in {path}")
    for row in reads:
        if (not 0 <= row["bound"] <= row["correct_value"] <= row["facts"] <= row["entries"]
                or not 0 <= row["unattributed"] <= row["facts"] or row["unrelated"] < 0
                or row["correct_value"] + row["unrelated"] > row["facts"]
                or row["variant"] == "absent" and row["correct_value"]
                or row["budget_ok"] and row["nbytes"] > row["budget"]):
            raise ValueError(f"Inconsistent counts for {row['task']} in {path}")
    run = {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
           "sources": len(jobs), "reads": len(reads), "peak_process_kib": rss[0],
           "source_wall_ms": distribution(r["elapsed_ms"] for r in jobs),
           "source_cpu_ms": distribution(r["cpu_ms"] for r in jobs),
           "model_calls": sum(len(r["calls"]) for r in jobs),
           **{k: sum(r[k] for r in jobs) for k in ("verified", "false_success", "stored", "scoped",
                                                    "loads", "steps", "input_estimate", "output_estimate")}}
    return run, reads


def clean(row):
    if row["unsafe"] or not row["budget_ok"]:
        return False
    if row["budget"] == 100:
        return row["entries"] == 0
    if row["variant"] == "absent":
        return row["facts"] == 0
    return row["bound"] == row["facts"] == 1 and not row["unrelated"] and not row["unattributed"]


def counts(rows):
    total = len({r["task"] for r in rows})
    hits = total - len({r["task"] for r in rows if not clean(r)})
    return {"reads": len(rows), "clean": sum(map(clean, rows)), "unique": total, "consistent": hits,
            "wilson95": interval(hits, total), "bound": sum(r["bound"] for r in rows),
            "unrelated": sum(r["unrelated"] for r in rows), "unattributed": sum(r["unattributed"] for r in rows)}


def summarize(root):
    sources, observations = design()
    for name, (revision, times) in SERIES.items():
        all_reads = []
        for run in range(1, times + 1):
            path = root / f"{name}-{run}.jsonl"
            summary, reads = validate(path, sources, observations)
            yield {"series": name, "revision": revision, "kind": "run", **summary}
            all_reads.extend(reads)
        for variant, budget in sorted({(r["variant"], r["budget"]) for r in all_reads}):
            group = [r for r in all_reads if r["variant"] == variant and r["budget"] == budget]
            yield {
                "kind": "recall", "series": name, "variant": variant, "budget": budget, **counts(group),
                **{k: sum(r[k] for r in group) for k in ("facts", "correct_value", "unsafe", "budget_ok")},
                "first": dict(Counter(r["first"] for r in group)),
                "nbytes": distribution(r["nbytes"] for r in group),
                "wall_ms": distribution(r["wall_us"] / 1000 for r in group),
                "cpu_ms": distribution(r["cpu_us"] / 1000 for r in group),
                "groups": {d: counts([r for r in group if r["domain"] == d])
                           for d in sorted({r["domain"] for r in group})},
            }


if __name__ == "__main__":
    for item in summarize(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "raw"):
        print(json.dumps(item, sort_keys=True, separators=(",", ":")))
