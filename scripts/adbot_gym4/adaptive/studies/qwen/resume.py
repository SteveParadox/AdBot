"""Continue a timed public run from the exact prediction prefix. Reads no answer keys."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import random
import resource
import signal
import time

import run as r


def plan(cases):
    indices = list(cases)
    control = indices.copy()
    random.Random(r.SEED).shuffle(control)
    return [("compact", key) for key in indices] + [("control", key) for key in control]


def continuation(initial):
    reg = json.loads((initial / "registration.json").read_bytes())
    if reg["sources"] != r.sources() or reg["samples"] != r.SAMPLES or reg["seed"] != r.SEED:
        raise ValueError("registration mismatch")
    cases, files = {}, {}
    for split, count in r.SAMPLES.items():
        path = r.trial.HERE / "public" / split / "inputs.jsonl"
        files[split] = r.digest(path)
        lines = path.read_bytes().splitlines()
        if len(lines) != count:
            raise ValueError("input count")
        for i, line in enumerate(lines):
            cases[split, i] = r.trial.project(r.trial.parse(line))
    path = initial / "predictions.jsonl"
    prefix = path.read_bytes()
    records = [json.loads(line) for line in prefix.splitlines()]
    order = plan(cases)
    seen = [(x["arm"], (x["split"], x["i"])) for x in records]
    if seen != order[:len(records)] or len(records) >= len(order):
        raise ValueError("invalid prefix or nothing remains")
    if not prefix.endswith(b"\n"):
        raise ValueError("incomplete initial file")
    metadata = dict(utc=r.now(), source=r.digest(Path(__file__)),
                    scheduling=r.digest(r.HERE / "SCHEDULING.md"),
                    prefix_rows=len(records), prefix_sha256=r.digest(path))
    if (initial / "freeze.json").exists():
        frozen = json.loads((initial / "freeze.json").read_bytes())
        if frozen["sha256"] != {name:r.digest(initial/name) for name in
                                ("registration.json", "runtime.json", "predictions.jsonl")}:
            raise ValueError("initial freeze mismatch")
        runtime = json.loads((initial / "runtime.json").read_bytes())
        if runtime["inputs"] != files:
            raise ValueError("changed inputs")
        metadata.update(initial_freeze=frozen, initial_runtime=runtime)
    return reg, cases, files, prefix, records, order, metadata


def main(args):
    if os.nice(0) < 15 or not 0 < args.extra_s <= 5400:
        raise ValueError("priority or extra duration")
    reg, cases, files, prefix, records, order, amendment = continuation(args.initial)
    start = datetime.fromisoformat(reg["utc"]).timestamp()
    baseline = reg["memory"]
    if args.checkpoint_sha:
        marker = args.initial / "checkpoint.json"
        checkpoint = json.loads(marker.read_bytes())
        if (r.digest(marker) != args.checkpoint_sha
                or checkpoint["registration_sha256"] != r.digest(args.initial / "registration.json")
                or checkpoint["prefix_sha256"] != amendment["prefix_sha256"]
                or checkpoint["prefix_rows"] != len(records)
                or checkpoint["inputs"] != files
                or checkpoint["status"] != "incomplete_cgroup_oom"):
            raise ValueError("invalid checkpoint")
        baseline = checkpoint["observed_memory"]
        fresh = r.memory()
        if (fresh["limit_mib"]-fresh["used_mib"] < 4096
                or any(fresh[k] != baseline[k] for k in ("oom","oom_kill"))):
            raise MemoryError("insufficient headroom or more OOM events")
        amendment.update(checkpoint_sha256=args.checkpoint_sha,
                         followup=r.digest(r.HERE / "FOLLOWUP.md"), fresh_memory=fresh)
    elif time.time() < start + reg["wall_limit_s"] - 6:
        raise ValueError("initial process may still be running")
    deadline = start + reg["wall_limit_s"] + args.extra_s
    amendment["extra_s"] = args.extra_s
    out = args.out
    out.mkdir(exist_ok=False)
    (out / "registration.json").write_bytes((args.initial / "registration.json").read_bytes())
    if args.checkpoint_sha:
        (out / "checkpoint.json").write_bytes(marker.read_bytes())
    r.save(out, "continuation.json", amendment)
    print(r.now(), "continuation", len(records), amendment["prefix_sha256"], flush=True)

    peak = 0
    def monitor():
        nonlocal peak
        status = r.memory()
        peak = max(peak, status.get("used_mib", 0))
        if any(status.get(k, 0) > baseline.get(k, 0) for k in ("oom", "oom_kill")):
            raise MemoryError("OOM increment")
        return status

    monitor()
    signal.signal(signal.SIGALRM, r.timeout)
    elapsed = Counter()
    for record in records:
        elapsed[record["split"], record["i"]] += record["result"]["elapsed_us"]
    path = out / "predictions.jsonl"
    path.write_bytes(prefix)
    resumed = time.monotonic()
    with r.local.local_server(args.server, args.model, threads=1, timeout=178) as (client, meta), path.open("a") as f:
        if meta["weights"] != r.local.SHA256:
            raise RuntimeError("wrong model")
        print(r.now(), "ready", meta["cold_s"], flush=True)
        for arm, key in order[len(records):]:
            status = monitor()
            remaining = min(deadline-time.time()-5, 179 - elapsed[key]/1e6)
            if remaining < 0.1 and deadline - time.time() < 6:
                if arm == "control":
                    break
                item = dict(error="overall_wall_cap", elapsed_us=0, calls=0)
            else:
                item = r.predict(client, cases[key], arm, remaining)
            elapsed[key] += item["elapsed_us"]
            row = dict(arm=arm, split=key[0], i=key[1], result=item)
            records.append(row)
            print(r.dump(row), file=f, flush=True)
            if len(records) % 10 == 0 or len(records) in (len(cases), len(cases)+1) or "error" in item:
                print(r.now(), len(records), arm, key, item.get("error", "ok"),
                      item["elapsed_us"], status, flush=True)
    totals = Counter()
    for row in records:
        totals[row["arm"]] += 1
        if "error" in row["result"]:
            totals[row["arm"] + "_errors"] += 1
    if totals["compact"] != len(cases):
        raise RuntimeError("incomplete primary")
    r.save(out, "runtime.json", dict(utc=r.now(), inputs=files, totals=totals,
                                    continuation_sha256=r.digest(out / "continuation.json"),
                                    model=meta, elapsed_s=round(time.time()-start, 3),
                                    continuation_s=round(time.monotonic()-resumed, 3),
                                    continuation_self=r.cpu(resource.RUSAGE_SELF), memory=monitor(),
                                    continuation_children=r.cpu(resource.RUSAGE_CHILDREN),
                                    continuation_peak_sampled_cgroup_mib=peak))
    r.save(out, "freeze.json", dict(utc=r.now(), sha256={p:r.digest(out/p) for p in
                                                   ["registration.json", "predictions.jsonl", "runtime.json"]}))
    print(r.now(), "frozen", r.digest(path), totals, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--extra-s", type=int, default=5400)
    parser.add_argument("--checkpoint-sha")
    main(parser.parse_args())
