"""Shared projection and collection of complete, local NLI pair observations."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import resource
import sys
import time

HERE = Path(__file__).resolve().parent
V4 = HERE.parent / "calibration-v4"
sys.path.insert(0, str(V4))
from transfer import INPUTS, NEWDEV, batches  # noqa: E402

REVISION = "14601773544e1928790d0a20b9065a041706f090"
NAMES = ("F", "I", "E")
LIMITS = {"batch_rows": 64, "pairs": 512, "seconds": 180}


def write(path, value):
    with path.open("x") as stream:
        stream.write(json.dumps(value, indent=2, allow_nan=False) + "\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def table(path):
    rows = {}
    for item in map(json.loads, path.read_text().splitlines()):
        if item["id"] in rows:
            raise ValueError("Repeated measurement")
        rows[item["id"]] = item
    return rows


def environment(backend, baseline):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership, offline_nli

    meta = json.loads((baseline / "resources.json").read_bytes())
    if (Path(membership.__file__).resolve().parents[2] != backend.resolve()
            or meta["revision"] != REVISION or meta["asset"] != offline_nli.REVISION
            or meta["inputs"] != INPUTS or meta["limits"] != LIMITS
            or meta["policy"] != membership.POLICY_VERSION or meta["ai_provider"] != "disabled"):
        raise ValueError("Unexpected runtime snapshot or data")
    for name, expected in meta["source_digests"].items():
        if digest(backend / "app/agent" / (name + ".py")) != expected:
            raise ValueError("Source hash mismatch")
    return membership, offline_nli, meta


def request(item, cost, membership, nli):
    count = cost["pairs"] + cost["cache_hits"]
    if cost["unavailable"] or not 0 <= count <= 8:
        raise ValueError("Unavailable or excessive base call")
    if count < 6:
        return {}, False
    review = membership.prepare(item)
    if not isinstance(review, membership.Review) or review.label_only or review.evidence != item["description"]:
        raise ValueError("Expected a full functional review")
    kind = membership._kind(review.subject)
    eligible = count == 6 and not (
        review.reading.features["scope_gap"] or review.supporting or review.aligned_category
    )
    claims = {
        "F": (f"This does the same job as {kind}.", nli.PRIMARY),
        "I": (f"A customer could use this instead of {kind}.", nli.COUNTER),
        "E": (f"Users need to obtain {kind} separately.", nli.COUNTER),
    }
    pairs = {key: (review.evidence, claim, asset) for key, (claim, asset) in claims.items()}
    return pairs, eligible


def fingerprint(pair):
    evidence, claim, asset = pair
    data = json.dumps((asset.revision, evidence, claim), separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def acquire(model, query):
    before = model.usage.copy()
    cpu, wall = time.process_time_ns(), time.monotonic_ns()
    score = model.score(*query)
    values = (score,) if isinstance(score, float) else score
    if not all(math.isfinite(x) and 0 <= x <= 1 for x in values):
        raise ValueError("Invalid observation")
    return {
        "key": fingerprint(query), "score": score,
        "cpu_us": (time.process_time_ns() - cpu) // 1000, "elapsed_us": (time.monotonic_ns() - wall) // 1000,
        **{key: model.usage[key] - before[key] for key in ("pairs", "tokens", "cache_hits", "unavailable")},
    }


def run(args):
    membership, nli, prior = environment(args.backend, args.baseline)
    flags = ("ADBOT_AI_PROVIDER", "ADBOT_AI_FALLBACK_PROVIDER", "ADBOT_MEMORY_EMBEDDING_PROVIDER")
    if any(os.getenv(k) != "disabled" for k in flags) or os.getenv("ADBOT_OFFLINE_SEMANTICS") != "installed":
        raise ValueError("Use installed local semantics with disabled service providers")
    affinity = len(os.sched_getaffinity(0))
    nice = os.getpriority(os.PRIO_PROCESS, 0)
    if not nli.installed() or affinity != 1 or nice < 14:
        raise ValueError("Use a low-priority single CPU process with installed classifiers")
    costs = table(args.baseline / "timings.jsonl")
    meta = {
        "revision": REVISION, "asset": nli.REVISION, "ai_provider": "disabled", "inputs": INPUTS,
        "source_digests": prior["source_digests"], "cpu_affinity_count": affinity, "niceness": nice,
        "baseline_signals": digest(args.baseline / "signals.jsonl"), "limits": LIMITS, "batches": [],
    }
    args.out.mkdir(exist_ok=True, parents=True)
    with (args.out / "observations.jsonl").open("x") as stream:
        for panel, start, batch in batches(args.newdev):
            model = nli.LocalInference(LIMITS["pairs"], LIMITS["seconds"])
            cpu, wall = time.process_time(), time.monotonic()
            for item in batch:
                pairs, free = request(item, costs.pop(item["id"]), membership, nli)
                values = {k: acquire(model, pair) for k, pair in pairs.items()}
                record = {"id": item["id"], "free": free, "probes": values}
                stream.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
            stat = {
                "panel": panel, "start": start, "rows": len(batch), "cpu_s": round(time.process_time() - cpu, 4),
                "wall_s": round(time.monotonic() - wall, 4),
                "process_peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, **model.usage,
            }
            meta["batches"].append(stat)
            print(json.dumps(stat), flush=True)
            stream.flush()
    if costs:
        raise ValueError("Unpaired input")
    write(args.out / "resources.json", meta)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--baseline", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--out", type=Path, required=True)
    run(cli.parse_args())
