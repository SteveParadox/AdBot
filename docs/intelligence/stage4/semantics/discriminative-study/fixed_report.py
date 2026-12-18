"""Score completed local runs offline. Unknown labels receive no true-positive credit."""

import json
import sys
import math
import statistics
import hashlib
import collections
from pathlib import Path
from transfer_projection import rows


def grade(pairs):
    matrix = collections.Counter((t, p) for t, p in pairs)

    def f1(label):
        hit = matrix[label, label]
        n = sum((int(t == label) + int(p == label)) * x for (t, p), x in matrix.items())
        return 2 * hit / n if n else None

    return sum(f1(label) or 0 for label in ("match", "nonmatch")) / 2


def report(inputs):
    meta, *results = map(json.loads, inputs.read_text().splitlines())
    dev = rows("development")
    if [x["id"] for x in results] != [r["id"] for r in dev] or set(
        meta["protocols"]
    ) != {"2", "3"}:
        raise ValueError("Wrong result panel or protocol")
    out = {
        "n": len(results),
        "model": meta["model"],
        "file": inputs.name,
        "load_seconds": meta["loaded"],
        "rss_kib": max(r["rss_kib"] for r in results),
        "sha256": hashlib.sha256(inputs.read_bytes()).hexdigest(),
        "cases": {},
    }
    for method in meta["protocols"]:
        obj = collections.defaultdict(list)
        time = []
        cpu = []
        tokens = 0
        matrix = collections.Counter()
        for item, pred in zip(dev, results, strict=True):
            result = pred["scores"][method]
            p = result.get("p")
            if p:
                guess = ("match", "nonmatch", "unknown")[
                    max(range(len(p)), key=lambda i: p[i])
                ]
                time.append(result["wall_s"])
                cpu.append(result["cpu_s"])
                tokens += result["tokens"]
            else:
                guess = "unknown"
            obj[item["objective"]].append((item["truth"], guess))
            matrix[item["truth"] + "/" + guess] += 1
        f = statistics.mean(grade(q) for q in obj.values())
        out["cases"][method] = {
            "f1": f,
            "confusion": dict(matrix),
            "tokens": tokens,
            "wall_total": sum(time),
            "cpu_median": statistics.median(cpu),
            "cpu_total": sum(cpu),
            "wall_median": statistics.median(time),
            "p95": sorted(time)[math.ceil(0.95 * len(time)) - 1],
        }
    return out


if __name__ == "__main__":
    print(
        json.dumps(
            [report(Path(path)) for path in sys.argv[1:]], indent=2, sort_keys=True
        )
    )
