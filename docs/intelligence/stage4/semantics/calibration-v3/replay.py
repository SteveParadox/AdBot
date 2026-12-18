"""Exercise one frozen application checkout. Record raw verdicts and the exact signals used."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import resource
import sys
import time

from panels import DIGEST, HERE, RESERVE, batches

MAX_PAIRS = 512
SECONDS = 180


class Capture:
    """Retain at most eight local scores in memory for a single record."""

    def __init__(self, model):
        self.model = model
        self.usage = model.usage
        self.scores = {}
        self.recording = True

    def score(self, *args):
        if not self.recording:
            return self.scores[args]
        result = self.model.score(*args)
        self.scores[args] = result
        if len(self.scores) > 8:
            raise ValueError("Pair bound exceeded")
        return result


def assess(membership, row, model):
    capture = Capture(model)
    start, cpu = time.monotonic_ns(), time.process_time_ns()
    before = model.usage.copy()
    decision, = membership.evaluate([row], model=capture)
    cost = {
        "id": row["id"], "elapsed_us": (time.monotonic_ns() - start) // 1000,
        "cpu_us": (time.process_time_ns() - cpu) // 1000,
        **{k: model.usage[k] - before[k] for k in ("pairs", "tokens", "cache_hits", "unavailable")},
    }
    if decision["id"] != row["id"] or decision["method"] == "unavailable" or cost["unavailable"]:
        raise ValueError(f"Unavailable assessment {row['id']}")
    if cost["pairs"] + cost["cache_hits"] > 8:
        raise ValueError("Assessment exceeded eight probes")
    signal = {k: decision[k] for k in ("id", "prediction", "method")}
    if row["operation"] == "semantic":
        # Reconstruct only from the just-observed calls. A changed question
        # raises, and the fitted model cannot request any further inference.
        capture.recording = False
        review = membership.prepare(row)
        if isinstance(review, membership.Review) and not review.label_only:
            features, audience, category = membership.signals(capture, review)
            if audience != "nonmatch":
                signal.update(features=features, audience=audience, category=category)
    return signal, cost


def replay(backend, revision, reserve, out):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import classification, membership, membership_calibration, offline_nli

    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Supply the full application revision")
    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("Unexpected application path")
    providers = ("ADBOT_AI_PROVIDER", "ADBOT_AI_FALLBACK_PROVIDER", "ADBOT_MEMORY_EMBEDDING_PROVIDER")
    if (any(os.getenv(p, "disabled") != "disabled" for p in providers)
            or os.getenv("ADBOT_OFFLINE_SEMANTICS") != "installed" or not offline_nli.installed()):
        raise ValueError("Replay requires the verified offline classifiers and disabled providers")
    files = ("classification", "evidence_roles", "membership", "membership_calibration",
             "membership_signals", "offline_nli", "routing")
    metadata = {
        "revision": revision, "policy": membership.POLICY_VERSION, "review_policy": classification.REVIEW_POLICY,
        "asset": offline_nli.REVISION, "ai_provider": "disabled", "inputs": DIGEST,
        "limits": {"batch_rows": 64, "pairs": MAX_PAIRS, "seconds": SECONDS},
        "feature_schema": list(membership_calibration._WEIGHTS),
        "source_digests": {
            key: hashlib.sha256((backend / "app" / "agent" / (key + ".py")).read_bytes()).hexdigest()
            for key in files
        },
        "python": platform.python_version(), "system": (platform.system(), platform.machine()),
        "packages": {p: importlib.metadata.version(p) for p in ("numpy", "onnxruntime", "tokenizers")},
        "batches": [],
    }
    out.mkdir(parents=True, exist_ok=True)
    with (out / "signals.jsonl").open("x") as raw, (out / "timings.jsonl").open("x") as costs:
        for panel, offset, batch in batches(reserve):
            model = offline_nli.LocalInference(MAX_PAIRS, SECONDS)
            begin, cpu = time.monotonic(), time.process_time()
            for item in batch:
                signal, cost = assess(membership, item, model)
                raw.write(json.dumps(signal, separators=(",", ":"), allow_nan=False) + "\n")
                costs.write(json.dumps(cost, separators=(",", ":"), allow_nan=False) + "\n")
            usage = {
                "panel": panel, "start": offset, "rows": len(batch),
                "wall_s": round(time.monotonic() - begin, 3), "cpu_s": round(time.process_time() - cpu, 3),
                "process_peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                **model.usage,
            }
            metadata["batches"].append(usage)
            raw.flush()
            costs.flush()
            print(json.dumps(usage), flush=True)
    (out / "resources.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, default=HERE.parents[4] / "backend")
    cli.add_argument("--revision", required=True)
    cli.add_argument("--reserve", type=Path, default=RESERVE)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    replay(args.backend, args.revision, args.reserve, args.out)
