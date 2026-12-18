"""Validate the archived public probes and summarize the two timing designs."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import median
import sys
import tempfile


def check_controls(archive, evaluate, folder):
    with tempfile.TemporaryDirectory() as tmp:
        for side in ("before", "after"):
            source = json.loads((folder / f"{side}.json").read_bytes())
            manifest = source["report"]
            scores = {}
            for name, entry in manifest["runs"].items():
                path = Path(tmp) / f"{manifest['revision'][:7]}-{name}.json"
                path.write_bytes(archive(source["responses"][name]))
                if sha256(path.read_bytes()).hexdigest() != entry["sha256"] or evaluate(path) != entry["score"]:
                    raise ValueError(f"Invalid {side} {name} panel")
                scores[name] = entry["score"]
            print(side, scores)


def timing(archive, throughput, source):
    batches, samples, rss, checksums = defaultdict(list), defaultdict(list), defaultdict(list), {}
    for line in source.read_text().splitlines():
        row = json.loads(line)
        phase, rev = row.get("phase", "adjacent"), row["revision"]
        if "batch" in row:
            batch = row["batch"]
            batches[phase, rev, row["block"]].append(batch)
            samples[phase, batch["observations"], batch["parallel"], rev].append((row["block"], batch))
        else:
            rss[phase, rev].append(row["peak_rss_kib"])
            if "sha256" in row:
                checksums[phase, rev, row["block"]] = row
    observed = Counter(key[0] for key in batches)
    if checksums:
        if observed != {"abba": 4, "opt": 4, "release-round": 12} or set(batches) != set(checksums):
            raise ValueError("Incomplete independent runs")
    elif observed != {"adjacent": 16} or set(rss) != {("adjacent", rev) for rev in REV}:
        raise ValueError("Incomplete adjacent runs")
    for key, rows in batches.items():
        header = checksums.get(key)
        peak = header["peak_rss_kib"] if header else rss[key[:2]][0]
        raw = dict(seed=2791, slots=4, io_drained=True, rss_kib=peak, batches=rows)
        if header and sha256(archive(raw)).hexdigest() != header["sha256"]:
            raise ValueError(f"Timing digest mismatch {key}")
        for score in throughput(raw).values():
            if isinstance(score, dict) and score["correct"] != score["attempts"]:
                raise ValueError(f"Unexpected capacity decision {key}")
    print("panel observations paired revision attempts median_ms p95_ms CPU_ms_per_decision per_second io_per_decision peak_RSS_KiB")
    blocks = defaultdict(dict)
    for (phase, count, parallel, rev), groups in sorted(samples.items()):
        rows = [row for _, row in groups]
        times = sorted(r["elapsed_ms"] for row in rows for r in row["attempts"])
        n = len(times)
        cpu = sum(row["cpu_ms"] for row in rows)
        rate = n * 1000 / sum(row["elapsed_ms"] for row in rows)
        operations = sum(row["io_operations"] for row in rows)
        metrics = median(times), times[math.ceil(.95 * n) - 1], cpu / n, rate, operations / n
        print(phase, count, parallel, rev[:7], n, *(round(x, 2) for x in metrics), max(rss[phase, rev]))
        if phase == "adjacent":
            cpu_groups = defaultdict(float)
            for block, row in groups:
                cpu_groups[block] += row["cpu_ms"] / 12
            if sorted(cpu_groups) != list(range(1, 9)) or n != 96:
                raise ValueError("Incomplete matched block")
            blocks[count, parallel][rev] = cpu_groups
    rng = random.Random(2791)
    for case, reviews in sorted(blocks.items()):
        base, candidate = REV
        deltas = [reviews[candidate][i] - reviews[base][i] for i in range(1, 9)]
        estimates = sorted(sum(rng.choices(deltas, k=8)) / 8 for _ in range(10000))
        print(case, "paired CPU delta ms", *(round(v, 2) for v in (sum(deltas) / 8, estimates[249], estimates[9749])))


if __name__ == "__main__":
    from_paired = Path(__file__).resolve().parent
    sys.path.insert(0, str(from_paired))
    from paired import REVISIONS as REV

    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from audit import archive, evaluate, throughput

    data = from_paired / "samples"
    check_controls(archive, evaluate, data)
    timing(archive, throughput, data / "timing.jsonl")
    timing(archive, throughput, Path(sys.argv[2]) if len(sys.argv) > 2 else data / "paired.jsonl")
