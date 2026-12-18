"""Replay the installed classifier, recording each actual supplemental call and vote."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "calibration-v4")]
import transfer  # noqa: E402
from probes import SOURCE, checksum, receipts  # noqa: E402

ASSET = "membership-v1-f7a8bc7dd0922b01"
MODULES = ("classification", "evidence_roles", "membership", "membership_calibration",
           "membership_rerank", "membership_signals", "offline_nli", "routing")


def modules(backend, revision):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Supply the full application revision")
    result = {}
    for name in MODULES:
        relative = f"app/agent/{name}.py"
        raw = subprocess.check_output(["git", "-C", HERE, "show", f"{revision}:backend/{relative}"])
        sha = hashlib.sha256(raw).hexdigest()
        if sha != checksum(backend / relative):
            raise ValueError("Changed application sources")
        result[name] = sha
    return result


def checked(backend):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import classification, membership, offline_nli
    if (membership.POLICY_VERSION != "membership-v5" or classification.REVIEW_POLICY != "paired-v16"
            or offline_nli.REVISION != ASSET or not offline_nli.installed()):
        raise ValueError("Check source and installation")
    for key in ("ADBOT_AI_PROVIDER", "ADBOT_AI_FALLBACK_PROVIDER", "ADBOT_MEMORY_EMBEDDING_PROVIDER"):
        if os.getenv(key, "disabled") != "disabled":
            raise ValueError("Disable all provider routes")
    if os.getenv("ADBOT_OFFLINE_SEMANTICS") != "installed":
        raise ValueError("Explicit installation required")
    return membership, offline_nli


def expected():
    """Compare complete observations against the precomputed transfer proposal."""
    free = receipts()
    original = {r["id"]: r for r in map(json.loads, (SOURCE / "signals.jsonl").read_text().splitlines())}
    usage = {r["id"]: r for r in map(json.loads, (SOURCE / "timings.jsonl").read_text().splitlines())}
    calls = {}
    for row in map(json.loads, (HERE / "export/dispatch.jsonl").read_text().splitlines()):
        key = row["id"]
        if key in calls or key not in free:
            raise ValueError("Unexpected extra dispatch")
        calls[key] = row
    return original, usage, calls


class Meter:
    """Observe an ordinary inference object without supplying any scores or decisions."""

    def __init__(self, model, row):
        self.model = model
        self.row = row
        self.usage = model.usage
        self.result = None

    def score(self, *args):
        from app.agent.offline_nli import RERANKER
        answer = self.model.score(*args)
        if args[-1] == RERANKER:
            subject = " ".join(self.row["subject"].casefold().split())
            if self.result is not None or args[:2] != (f"Find {subject}.", self.row["description"]):
                raise ValueError("Unexpected supplemental request")
            self.result = answer
        return answer


def run(backend, revision, dest):
    replay = transfer.replay
    sources = modules(backend, revision)
    checked(backend)
    # Keep the original 64-record batching, capture, cost, time and pair budgets.
    assess = replay.assess

    def measured(membership, row, model):
        meter = Meter(model, row)
        signal, cost = assess(membership, row, meter)
        if meter.result is not None:
            signal["rank_logit"] = meter.result
        return signal, cost

    replay.assess = measured
    replay.batches = transfer.batches
    replay.DIGEST = transfer.INPUTS
    replay.replay(backend, revision, transfer.NEWDEV, dest)
    path = dest / "resources.json"
    metadata = json.loads(path.read_text())
    metadata["source_digests"] = sources
    path.write_text(json.dumps(metadata, indent=2) + "\n")


def verify(backend, revision, dest):
    original, costs, calls = expected()
    meta = json.loads((dest / "resources.json").read_text())
    required = {
        "revision": revision, "asset": ASSET, "inputs": transfer.INPUTS, "ai_provider": "disabled",
        "policy": "membership-v5", "review_policy": "paired-v16", "source_digests": modules(backend, revision),
        "limits": {"batch_rows": 64, "seconds": 180, "pairs": 512},
    }
    if any(meta[key] != value for key, value in required.items()):
        raise ValueError("Application metadata mismatch")
    scores = list(map(json.loads, (dest / "signals.jsonl").read_text().splitlines()))
    usage = list(map(json.loads, (dest / "timings.jsonl").read_text().splitlines()))
    results = {"rows": 0, "reranks": 0, "changed": 0, "pairs": 0, "tokens": 0, "hits": 0}
    batches = transfer.batches(transfer.NEWDEV)
    offset = 0
    for batch, (panel, start, items) in zip(meta["batches"], batches, strict=True):
        if ((batch["panel"], batch["start"], batch["rows"]) != (panel, start, len(items))
                or batch["asset"] != ASSET or batch["pairs"] > 512):
            raise ValueError("Batch configuration changed")
        measurements = usage[offset:offset + len(items)]
        for name in ("pairs", "tokens", "cache_hits", "unavailable"):
            if batch[name] != sum(r[name] for r in measurements):
                raise ValueError("Unreconciled usage")
        for item, cost in zip(items, measurements, strict=True):
            key = item["id"]
            observed = scores[offset]
            offset += 1
            before, timing, call = original.pop(key), costs.pop(key), calls.pop(key, None)
            if cost["id"] != key or cost["unavailable"] or cost["pairs"] + cost["cache_hits"] > 8:
                raise ValueError("Unsuccessful or excessive dispatch")
            if call:
                results["reranks"] += 1
                before["rank_logit"] = call["logit"]
                timing["pairs"] += 1
                timing["tokens"] += call["tokens"]
                if call["approved"]:
                    results["changed"] += 1
                    before.update(prediction="match", method="reranked_entailment")
            if before != observed:
                raise ValueError(f"Signal replay disagreement at {key}")
            if any(cost[name] != timing[name] for name in ("pairs", "tokens", "cache_hits")):
                raise ValueError(f"Dispatch disagreement at {key}")
            results["rows"] += 1
            results["pairs"] += cost["pairs"]
            results["tokens"] += cost["tokens"]
            results["hits"] += cost["cache_hits"]
    if original or costs or calls or offset != len(scores) or offset != len(usage):
        raise ValueError("Unpaired assessments")
    print(json.dumps(results), flush=True)


def partial(backend, revision, dest):
    """Check supplemental dispatch against archived features, with fresh model scores."""
    from time import process_time, monotonic
    import resource
    sources = modules(backend, revision)
    membership, nli = checked(backend)
    from app.agent import membership_rerank as review
    original, costs, calls = expected()
    model = nli.LocalInference(512, 180)
    dest.mkdir(exist_ok=True)
    eligible = 0
    start, cpu = monotonic(), process_time()
    with (dest / "checks.jsonl").open("x") as out:
        for _, _, items in transfer.batches(transfer.NEWDEV):
            for row in items:
                key = row["id"]
                raw, usage = original.pop(key), costs.pop(key)
                if "features" not in raw:
                    continue
                eligible += 1
                expected_call = calls.pop(key, None)
                proposal = membership.prepare(row)
                features = raw["features"]
                scores = membership.distribution(features)
                meter = Meter(model, row)
                probes = review.Probes(meter)
                probes.remaining -= usage["pairs"] + usage["cache_hits"]
                tokens = model.usage["tokens"]
                changed = raw["prediction"] != "match" and review.corroborates(
                    probes, proposal, features, scores, raw["audience"], raw["category"]
                )
                if expected_call is None:
                    if changed or meter.result is not None:
                        raise ValueError("Unexpected rank")
                    continue
                measured = model.usage["tokens"] - tokens
                if (meter.result != expected_call["logit"] or changed != expected_call["approved"]
                        or measured != expected_call["tokens"]):
                    raise ValueError(f"Supplemental replay disagreement at {key}")
                result = {"id": key, "fresh_logit": meter.result, "tokens": measured, "approved": changed}
                print(json.dumps(result, separators=(",", ":")), file=out)
    if original or costs or calls:
        raise ValueError("Unmatched eligibility records")
    data = {
        "mode": "archived_nli_fresh_reranking", "assessed": eligible, "usage": model.usage,
        "revision": revision, "source_digests": sources, "wall_s": monotonic() - start,
        "cpu_s": process_time() - cpu, "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    with (dest / "resources.json").open("x") as out:
        print(json.dumps(data, indent=2), file=out)
    print(json.dumps(model.usage))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=["run", "verify", "partial"], default="run")
    args = cli.parse_args()
    arguments = args.backend, args.revision, args.out
    if args.mode == "run":
        run(*arguments)
    if args.mode == "partial":
        partial(*arguments)
    else:
        verify(*arguments)
