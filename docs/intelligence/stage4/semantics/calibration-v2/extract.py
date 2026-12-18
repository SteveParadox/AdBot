"""Replay the pinned offline classifiers on the retired public calibration inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import resource
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4] / "backend"))

from app.agent import membership, offline_nli  # noqa: E402


PANEL = HERE.parent / "released-v1"
DIGEST = {
    "blind.json": "5f18fea9328ba6ee245a635fbe73097f5bd5690b78a9237dfc6be8edda0b8c1f",
    "blind.annotations.json": "2d3844ad7584f11bf8197317710950d5b42f51cc109306356f07a85fe981ab13",
    "development.json": "eb926302846cc2696e501a4d106e58233654482b0e94afcaa8f16c6a2b0f3e0f",
    "development.annotations.json": "e67c3e7e0562d13c7a93f7057644b29ebfc75142c359a788205aa42903ae16f8",
    "controls.json": "270f42f4d58f5c268600ef63731fd69570529999cc23b28e31d1784cadda005b",
    "controls.annotations.json": "e5e5380598cee70f1523c53c293667b431bd7c278d07a86afc42d2181aa5b2bf",
}
SPLITS = ("blind", "development", "controls")
FIELDS = ("id", "operation", "subject", "objective", "name", "description", "label", "tags", "target_type", "record_type")


def source(directory, name):
    payload = (directory / name).read_bytes()
    if hashlib.sha256(payload).hexdigest() != DIGEST[name]:
        raise ValueError(f"Unexpected calibration input {name}")
    return json.loads(payload)


def assess(row, model):
    review = membership.prepare(row)
    if not isinstance(review, membership.Review):
        return {"fixed": review["prediction"], "method": review["method"]}
    if review.label_only:
        return {"fixed": membership._label_verdict(model, review), "method": "category"}
    features, audience, corroborated = membership.signals(model, review)
    if audience == "nonmatch":
        return {"fixed": "nonmatch", "method": "scope"}
    return {"features": features, "audience": audience, "category": corroborated}


def extract(directory, dest):
    dest.mkdir(exist_ok=True, parents=True)
    metadata = {
        "asset": offline_nli.REVISION, "policy": membership.POLICY_VERSION,
        "limits": {"records": 64, "pairs": 512, "seconds": 180}, "batches": [],
    }
    with (dest / "signals.jsonl").open("x") as out, (dest / "timings.jsonl").open("x") as timings:
        for split in SPLITS:
            rows = [{k: row[k] for k in FIELDS if k in row}
                    for row in source(directory, split + ".json") if row["operation"] == "semantic"]
            for start in range(0, len(rows), 64):
                model = offline_nli.LocalInference(512, 180)
                batch = rows[start:start + 64]
                begin, cpu = time.monotonic(), time.process_time()
                for row in batch:
                    wall_start, cpu_start = time.monotonic_ns(), time.process_time_ns()
                    before = model.usage.copy()
                    record = {"id": row["id"], **assess(row, model)}
                    cost = {
                        "id": row["id"], "elapsed_us": (time.monotonic_ns() - wall_start) // 1000,
                        "cpu_us": (time.process_time_ns() - cpu_start) // 1000,
                        **{k: model.usage[k] - before[k] for k in ("pairs", "tokens", "cache_hits", "unavailable")},
                    }
                    out.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
                    timings.write(json.dumps(cost, separators=(",", ":")) + "\n")
                usage = {
                    "split": split, "start": start, "rows": len(batch),
                    "wall_s": round(time.monotonic() - begin, 3), "cpu_s": round(time.process_time() - cpu, 3),
                    "process_peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    **model.usage,
                }
                metadata["batches"].append(usage)
                print(json.dumps(usage), flush=True)
                out.flush()
    (dest / "resources.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--data", type=Path, default=PANEL)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    extract(args.data, args.out)
