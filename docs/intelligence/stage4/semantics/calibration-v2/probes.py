"""Compare five offline alternatives to one primary probe. No weight fitting."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import resource
import sys
import time

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from extract import PANEL, SPLITS, membership, source  # noqa: E402
from calibrate import FEATURES, classify, metrics, read_records  # noqa: E402

MODELS = ("modernlarge", "gte", "bge", "mp", "bgem", "debv2")
MANIFEST_SHA = "f999d1923680a8256900796443fc9efd7e608ba1ed3f330438cdf3afb51c7f6b"


def assets(root, manifest, alias):
    raw = manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA:
        raise ValueError("Unexpected study manifest")
    entry = json.loads(raw)[alias]
    files = {}
    for item in entry["files"]:
        path = root / entry["model"] / Path(item["path"]).name
        if path.name == "README.md":
            continue
        if path.stat().st_size != item["bytes"]:
            raise ValueError("Asset size differs from the study manifest")
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != item["sha256"]:
                raise ValueError("Asset checksum differs from the study manifest")
        files["model" if path.suffix == ".onnx" else path.name] = path
    return files


class Probe:
    def __init__(self, files, alias):
        self.alias = alias
        self.config = json.loads(files["config.json"].read_text())
        self.tokenizer = Tokenizer.from_file(str(files["tokenizer.json"]))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_cpu_mem_arena = options.enable_mem_pattern = False
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(files["model"]), sess_options=options, providers=["CPUExecutionProvider"])
        self.cache = {}
        self.tokens = 0

    def encode(self, *inputs):
        if inputs in self.cache:
            return self.cache[inputs]
        sequence = self.tokenizer.encode(*inputs)
        if len(sequence.ids) > 160:
            raise ValueError("Overlength study text")
        self.tokens += len(sequence.ids)
        parts = {"input_ids": sequence.ids, "attention_mask": sequence.attention_mask, "token_type_ids": sequence.type_ids}
        feed = {arg.name: np.asarray([parts[arg.name]], dtype=np.int64) for arg in self.session.get_inputs()}
        logits = self.session.run(None, feed)[0][0]
        if self.alias in {"bge", "mp"}:
            # MPNet mean pooling and sum pooling coincide after unit normalization.
            vector = logits[0] if self.alias == "bge" else logits.sum(0)
            result = vector / np.linalg.norm(vector)
        elif self.alias == "gte":
            result = float(1 / (1 + np.exp(-logits[0])))
        elif self.alias == "modernlarge":
            weights = [math.exp(v - max(map(float, logits))) for v in map(float, logits)]
            result = weights[0] / sum(weights)
        else:
            weights = np.exp(logits - logits.max())
            result = float((weights / weights.sum())[self.config["label2id"]["entailment"]])
        self.cache[inputs] = result
        return result

    def score(self, subject, description):
        if self.alias == "gte":
            return self.encode(subject, description)
        if self.alias in {"bge", "mp"}:
            if self.alias == "bge":
                subject = "Represent this sentence for searching relevant passages: " + subject
            return float(self.encode(subject) @ self.encode(description))
        singular = min(membership._forms(subject), key=lambda text: (len(text), text))
        return self.encode(description, f"This offering is {membership._article(singular)} {singular}.")


def measure(directory, root, manifest, dest):
    rows = [(r["id"], " ".join(r["subject"].casefold().split()), r["description"])
            for panel in SPLITS for r in source(directory, panel + ".json") if r["operation"] == "semantic"]
    data = {item: {"id": item} for item, _, _ in rows}
    resources = {}
    for name in MODELS:
        begin, cpu = time.monotonic(), time.process_time()
        probe = Probe(assets(root, manifest, name), name)
        for item, subject, description in rows:
            data[item][name] = probe.score(subject, description)
        resources[name] = {
            "assessments": len(rows), "model_inputs": len(probe.cache), "tokens": probe.tokens,
            "cpu_s": round(time.process_time() - cpu, 3), "wall_s": round(time.monotonic() - begin, 3),
            "process_peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }
        print(name, resources[name], flush=True)
        del probe
    (dest / "probe_resources.json").write_text(json.dumps(resources, indent=2) + "\n")
    with (dest / "probes.jsonl").open("x") as file:
        for record in data.values():
            file.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")


def auc(rows, key, positives="match", negatives="nonmatch", subset=False):
    pos = [r[key] for r in rows if r["truth"] == positives and (not subset or r["stratum"] == "paraphrase")]
    neg = [r[key] for r in rows if r["truth"] == negatives and (not subset or r["stratum"] == "adjacent")]
    if not pos or not neg:
        return None
    wins = sum((a > b) + .5 * (a == b) for a in pos for b in neg)
    return {"positives": len(pos), "negatives": len(neg), "auc": wins / (len(pos) * len(neg))}


def report(directory, scores, signals, dest):
    inputs = {}
    for record in map(json.loads, scores.read_text().splitlines()):
        if (set(record) != {"id", *MODELS} or record["id"] in inputs
                or not all(math.isfinite(record[k]) for k in MODELS)):
            raise ValueError("Unexpected probe record")
        inputs[record["id"]] = record
    # Compare one additional bounded signal at a time using the same
    # catalog splits and policy gates. No candidate weights are saved.
    labeled = read_records(directory, signals)
    additions = {}
    for alias in MODELS[1:]:
        for row in labeled:
            if "features" in row:
                row["features"][alias] = membership.log_odds(inputs[row["id"]][alias])
        classify(labeled, (*FEATURES, alias))
        additions[alias] = {
            panel: metrics([r for r in labeled if r["panel"] == panel]) for panel in SPLITS
        }
    (dest / "additional_probe.json").write_text(json.dumps(additions, indent=2, allow_nan=False) + "\n")
    results = {}
    for panel in SPLITS:
        annotations = source(directory, panel + ".annotations.json")
        rows = [{"truth": r["truth"], "stratum": annotations[r["id"]]["stratum"], **inputs.pop(r["id"])}
                for r in source(directory, panel + ".json") if r["operation"] == "semantic"]
        results[panel] = {
            name: {"match_vs_nonmatch": auc(rows, name), "match_vs_unknown": auc(rows, name, negatives="unknown"),
                   "paraphrase_vs_adjacent": auc(rows, name, subset=True)}
            for name in MODELS
        }
    if inputs:
        raise ValueError("Unexpected probe rows")
    (dest / "probe_diagnostics.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--data", type=Path, default=PANEL)
    cli.add_argument("--assets", type=Path)
    cli.add_argument("--manifest", type=Path, default=HERE.parent / "model-study" / "manifest.json")
    cli.add_argument("--signals", type=Path, default=HERE / "results" / "signals.jsonl")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    storage = HERE / "results"
    if args.assets:
        measure(args.data, args.assets, args.manifest, args.out)
        storage = args.out
    report(args.data, storage / "probes.jsonl", args.signals, args.out)
