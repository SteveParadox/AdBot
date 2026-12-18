"""Reassess public author diagnostics with fixed primary signals and live local ranking."""
import argparse
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "attachment")]
import contrast  # noqa: E402
from probes import checksum  # noqa: E402
from runtime import Meter, checked, modules  # noqa: E402

CHECKS = {
    "contrasts": ("contrast", "76621000e87df0b5495d98b51abcf66791ef690d6d0a061833f1c42d77e178ff"),
    "variations": ("variations", "213958d5f9021d47b5c43df1bef4faec6016c631c7b0ba2d8b748397142154ab"),
}


def table(path):
    return {v["id"]: v for v in map(json.loads, path.read_text().splitlines())}


def main(backend, revision, out):
    verified = modules(backend, revision)
    membership, nli = checked(backend)
    from app.agent import membership_rerank

    out.mkdir(exist_ok=True)
    start, cpu = time.monotonic(), time.process_time()
    results = {"revision": revision, "source_digests": verified, "mode": "archived_nli_fresh_reranking"}
    with (out / "votes.jsonl").open("x") as log:
        for panel, (directory, fingerprint) in CHECKS.items():
            source = HERE.parent / f"attachment/results/followup-{directory}"
            if checksum(source / "signals.jsonl") != fingerprint:
                raise ValueError("Archived case changed")
            signals = table(source / "signals.jsonl")
            timings = table(source / "timings.jsonl")
            model = nli.LocalInference(512, 180)
            count = estimated = initial = revised = new_unsupported = 0
            for item, label in contrast.cases(panel):
                count += 1
                key = item["id"]
                obs = signals.pop(key)
                usage = timings.pop(key)
                previous = candidate = obs["prediction"]
                record = {"id": key, "panel": panel, "truth": label["truth"], "baseline": previous}
                if "features" in obs:
                    estimated += 1
                    review = membership.prepare(item)
                    features, audience, category = obs["features"], obs["audience"], obs["category"]
                    scores = membership.distribution(features)
                    if membership.verdict(features, scores, audience, category) != previous:
                        raise ValueError("Baseline verdict changed")
                    meter = Meter(model, item)
                    probes = membership_rerank.Probes(meter)
                    probes.remaining -= usage["pairs"] + usage["cache_hits"]
                    if not 0 <= probes.remaining <= 2:
                        raise ValueError("Invalid dispatch count")
                    if previous != "match" and membership_rerank.corroborates(
                        probes, review, features, scores, audience, category
                    ):
                        candidate = "match"
                    record["fresh_logit"] = meter.result
                record["candidate"] = candidate
                initial += previous == label["truth"]
                revised += candidate == label["truth"]
                new_unsupported += previous != "match" and candidate == "match" != label["truth"]
                print(json.dumps(record, separators=(",", ":")), file=log)
            if signals or timings:
                raise ValueError("Unpaired case")
            results[panel] = {
                "n": count, "estimated": estimated, "initial_correct": initial, "revised_correct": revised,
                "new_unsupported": new_unsupported, "fresh_usage": model.usage,
            }
    results.update(wall_s=time.monotonic() - start, cpu_s=time.process_time() - cpu)
    with (out / "summary.json").open("x") as f:
        print(json.dumps(results, indent=2), file=f)
    for key in CHECKS:
        print(key, results[key])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    main(args.backend, args.revision, args.out)
