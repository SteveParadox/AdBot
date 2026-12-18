"""Run frozen local ranking checks. Only query and full description enter a pair."""
import argparse
import collections
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import statistics
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "attachment/results/candidate"
MANIFEST = HERE.parent / "model-study/manifest.json"
DIGEST = {
    "signals": "7542e96037efb0f09467c7687ba9f282c40c8967076c399cc407ef5925358a5e",
    "timings": "9df1f99e3889ea1b03721a16d055dbb99c8a068af197570555fdd9a236d832c4",
}
RANK = ("marco", "rr", "gte")
MODELS = (*RANK, "nli", "debx", "debc", "debbase", "modernlarge")
LIMIT = 160


def checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def receipts():
    tables = {}
    for kind, fingerprint in DIGEST.items():
        path = SOURCE / f"{kind}.jsonl"
        if checksum(path) != fingerprint:
            raise ValueError("Unexpected reference population")
        tables[kind] = {row["id"]: row for row in map(json.loads, path.read_text().splitlines())}
    timings = tables["timings"]
    if len(timings) != 1522 or timings.keys() != tables["signals"].keys():
        raise ValueError("Missing reference receipts")
    budget = {}
    for key, obs in tables["signals"].items():
        usage = timings[key]
        slots = 8 - usage["pairs"] - usage["cache_hits"]
        if usage["unavailable"] or slots < 0:
            raise ValueError("Invalid dispatch")
        if "features" in obs:
            if slots > 2:
                raise ValueError("Missing reference probe")
            if slots:
                budget[key] = slots
    return budget


def project(backend, dest):
    sys.path[:0] = [str(backend.resolve()), str(HERE.parent / "calibration-v4")]
    from app.agent import membership
    from transfer import NEWDEV, batches

    if membership.POLICY_VERSION != "membership-v4.2.1":
        raise ValueError("Unexpected reference version")
    budget = receipts()
    with dest.open("x") as out:
        for _, _, items in batches(NEWDEV):
            for item in items:
                if (key := item["id"]) not in budget:
                    continue
                review = membership.prepare(item)
                if not isinstance(review, membership.Review) or review.label_only:
                    raise ValueError("Expected descriptive review")
                row = {"id": key, "query": review.subject, "description": review.evidence, "free": budget.pop(key)}
                print(json.dumps(row, ensure_ascii=False), file=out)
        if budget:
            raise ValueError("Missing projected descriptions")
    print(checksum(dest))


def ngrams(text):
    folded = " " + " ".join(text.casefold().split()) + " "
    return {folded[i:i + 3] for i in range(len(folded) - 2)}


def overlap(subject, description):
    query = ngrams(subject)
    return len(query & ngrams(description)) / max(1, len(query))


def requests(retrieval, subject, description):
    if retrieval:
        return [
            (f"Find {subject}.", description),
            (f"Find something used with {subject}.", description),
        ]
    return [
        (description, f"This meets the request for {subject}."),
        (description, f"This is a different item related to {subject}."),
    ]


class Encoder:
    def __init__(self, model, assets):
        import onnxruntime as ort
        import tokenizers

        self.meta = json.loads(MANIFEST.read_text())[model]
        if self.meta["license"] not in {"apache-2.0", "mit"}:
            raise ValueError("License has not been reviewed")
        self.versions = {"ort": ort.__version__, "numpy": np.__version__, "tokenizers": tokenizers.__version__}
        self.retrieval = model in RANK
        root = assets / self.meta["model"]
        names = {}
        for spec in self.meta["files"]:
            path = root / Path(spec["path"]).name
            if path.stat().st_size != spec["bytes"] or checksum(path) != spec["sha256"]:
                raise ValueError("Asset digest changed")
            names[path.name] = path
        self.tokenizer = tokenizers.Tokenizer.from_file(str(names["tokenizer.json"]))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(max_length=LIMIT)
        self.labels = json.loads(names["config.json"].read_text())["label2id"]
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_cpu_mem_arena = options.enable_mem_pattern = False
        options.log_severity_level = 3
        graph = next(value for key, value in names.items() if key.endswith(".onnx"))
        self.session = ort.InferenceSession(str(graph), sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}

    def encode(self, subject, description, free):
        result = []
        if free not in {1, 2}:
            raise ValueError("Invalid pair budget")
        for left, right in requests(self.retrieval, subject, description)[:free]:
            pair = self.tokenizer.encode(left, right)
            if pair.overflowing or not 0 < len(pair.ids) <= LIMIT:
                break
            arrays = {
                "input_ids": pair.ids,
                "attention_mask": pair.attention_mask,
                "token_type_ids": pair.type_ids,
            }
            feed = {name: np.array([arrays[name]], dtype=np.int64) for name in self.inputs}
            logits = self.session.run(None, feed)[0]
            if logits.shape != (1, len(self.labels)) or not np.isfinite(logits).all():
                raise ValueError("Invalid score")
            values = logits[0].astype(np.float64)
            if self.retrieval:
                score = float(values[0])
            else:
                target = self.labels["entailment"]
                score = float(values[target] - np.logaddexp.reduce(np.delete(values, target)))
            if not math.isfinite(score):
                raise ValueError("Invalid score")
            result.append([round(score, 9), len(pair.ids)])
        return result


def compute(model, assets, source, dest):
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    work = [json.loads(line) for line in source.read_text().splitlines()]
    dest.mkdir(exist_ok=True)
    cpu, wall = time.process_time(), time.monotonic()
    encoder = Encoder(model, assets)
    setup = time.process_time() - cpu
    durations, totals = [], collections.Counter()
    path = dest / f"{model}.jsonl"
    with path.open("x") as handle:
        for item in work:
            start = time.monotonic_ns()
            subject, doc, slots = item["query"], item["description"], item["free"]
            scores = encoder.encode(subject, doc, slots)
            similarity = overlap(subject, doc)
            durations.append((time.monotonic_ns() - start) // 1000)
            totals.update(pairs=len(scores), tokens=sum(t for _, t in scores), skipped=slots - len(scores))
            record = {"id": item["id"], "overlap": similarity, "values": scores, "elapsed_us": durations[-1]}
            print(json.dumps(record, separators=(",", ":"), allow_nan=False), file=handle)
    result = {
        "model": model, "projection_sha256": checksum(source), "results_sha256": checksum(path),
        "n": len(work), "input_limit": LIMIT, "totals": dict(totals), "versions": encoder.versions,
        "setup_cpu_s": setup, "cpu_s": time.process_time() - cpu, "wall_s": time.monotonic() - wall,
        "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "median_us": statistics.median(durations),
        "p95_us": sorted(durations)[math.ceil(.95 * len(durations)) - 1],
    }
    with (dest / f"{model}.json").open("x") as handle:
        print(json.dumps(result, indent=2, allow_nan=False), file=handle)
    print(model, dict(totals), round(result["cpu_s"], 2), round(result["wall_s"], 2), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    step = commands.add_parser("project")
    step.add_argument("backend", type=Path)
    step.add_argument("out", type=Path)
    step = commands.add_parser("compute")
    step.add_argument("model", choices=MODELS)
    step.add_argument("assets", type=Path)
    step.add_argument("source", type=Path)
    step.add_argument("dest", type=Path)
    args = cli.parse_args()
    if args.action == "project":
        project(args.backend, args.out)
    else:
        compute(args.model, args.assets, args.source, args.dest)
