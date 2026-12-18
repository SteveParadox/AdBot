"""Bounded CPU encoder study. No network during scoring, no raw vectors on disk."""

import argparse
import collections
import hashlib
import json
import math
import os
import re
import resource
import statistics
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MODELS = json.loads((HERE / "assets.json").read_text())
TOKEN_LIMIT = 160


def file_bytes(path, spec):
    if path.stat().st_size != spec["bytes"]:
        raise ValueError("asset size mismatch")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("asset digest mismatch")
    return data


def install(root, spec):
    """Separate installation. Never fetch during inference."""
    folder = root / spec["model"]
    folder.mkdir(parents=True, exist_ok=True)
    for name, part in spec["files"].items():
        path = folder / name
        if not path.exists():
            url = "https://huggingface.co/{}/resolve/{}/{}".format(
                spec["model"], spec["revision"], part["path"]
            )
            with urllib.request.urlopen(url, timeout=180) as response:
                data = response.read(part["bytes"] + 1)
            if (
                len(data) != part["bytes"]
                or hashlib.sha256(data).hexdigest() != part["sha256"]
            ):
                raise ValueError("unverified download")
            with path.open("xb") as out:
                out.write(data)
        file_bytes(path, part)


def project(backend, dest):
    """Only the observed request and evidence reach the detached encoder."""
    sys.path[:0] = [str(backend.resolve()), str(HERE.parent / "calibration-v4")]
    from app.agent import membership
    from transfer import NEWDEV, batches

    if membership.POLICY_VERSION != "membership-v4.2":
        raise ValueError("Use the frozen reference checkout")
    with dest.open("x") as out:
        for _, _, items in batches(NEWDEV):
            for item in items:
                if item["operation"] != "semantic":
                    continue
                review = membership.prepare(item)
                if isinstance(review, membership.Review) and not review.label_only:
                    data = {
                        "id": item["id"],
                        "query": review.subject,
                        "document": review.evidence,
                        "kind": membership._kind(review.subject),
                    }
                    print(json.dumps(data, ensure_ascii=False), file=out)


def unit(v):
    lengths = np.linalg.norm(v, axis=-1, keepdims=True)
    if np.min(lengths) < 1e-8 or not np.isfinite(lengths).all():
        raise ArithmeticError("invalid embedding")
    return v / lengths


class Encoder:
    def __init__(self, model, root):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        spec = MODELS[model]
        root = root / spec["model"]
        files = spec["files"]
        name = next(k for k in files if k.endswith(".onnx"))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(
            file_bytes(root / name, files[name]),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_buffer(
            file_bytes(root / "tokenizer.json", files["tokenizer.json"])
        )
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.cls = model == "bge"
        self.names = [i.name for i in self.session.get_inputs()]
        self.count = collections.Counter()
        self.cache = collections.OrderedDict()

    def encode(self, text, cache=False):
        if cache and text in self.cache:
            self.count["cache_hits"] += 1
            return self.cache[text]
        t = self.tokenizer.encode(text)
        if len(t.ids) > TOKEN_LIMIT or not text or len(t.ids) < 3:
            raise ValueError("out of bounds")
        inputs = {
            "input_ids": t.ids,
            "attention_mask": t.attention_mask,
            "token_type_ids": t.type_ids,
        }
        if not set(self.names) <= set(inputs):
            raise RuntimeError("unrecognized model input")
        hidden = self.session.run(
            None, {k: np.array([inputs[k]], dtype=np.int64) for k in self.names}
        )[0][0]
        if hidden.ndim != 2 or len(hidden) != len(t.ids):
            raise RuntimeError("unexpected embedding shape")
        self.count.update(dict(texts=1, tokens=len(t.ids)))
        pooled = unit(hidden[0] if self.cls else np.mean(hidden, axis=0))
        mask = [
            i
            for i, (s, e) in enumerate(t.offsets)
            if e > s and any(c.isalnum() for c in text[s:e])
        ]
        if not mask:
            raise ValueError("empty after punctuation")
        result = pooled, unit(hidden[mask]), [t.ids[i] for i in mask]
        if cache:
            self.cache[text] = result
            if len(self.cache) > 64:
                self.cache.popitem(last=False)
        return result

    def measure(self, query, document, kind):
        q, terms, keys = self.encode(query, True)
        d, body, observed = self.encode(document)
        known = set(re.findall(r"\w+", document.casefold()))
        words = set(re.findall(r"\w+", query.casefold()))
        content = terms @ body.T
        best = content.max(axis=1)
        novel = [v for v, k in zip(best, keys, strict=True) if k not in observed]
        roles = [
            float(d @ self.encode(s, True)[0])
            for s in (
                f"This provides the same function as {kind}.",
                f"This mentions {kind}.",
                f"This is an accessory for {kind}.",
            )
        ]
        return {
            "pooled": float(q @ d),
            "overlap": len(known & words) / len(words),
            "mean": float(best.mean()),
            "minimum": float(best.min()),
            "reverse": float(content.max(axis=0).mean()),
            "novel": float(np.mean(novel)) if novel else 0.0,
            "equivalent": roles[0],
            "mention": roles[1],
            "dependent": roles[2],
            "vs_mention": roles[0] - roles[1],
            "vs_dependent": roles[0] - roles[2],
        }


def collect(args):
    started = time.perf_counter()
    cpu = time.process_time()
    encoder = Encoder(args.model, args.root)
    load_cpu = time.process_time() - cpu
    seen = set()
    timings = []
    base = args.output
    observations = args.requests.read_bytes()
    with base.with_suffix(".jsonl").open("x") as f:
        for line in observations.splitlines():
            item = json.loads(line)
            identifier = item.pop("id")
            if identifier in seen:
                raise ValueError("duplicate record")
            seen.add(identifier)
            t = time.monotonic_ns()
            c = time.process_time_ns()
            previous = encoder.count.copy()
            try:
                features = encoder.measure(**item)
            except (ArithmeticError, ValueError):
                features = {}
                encoder.count["abstentions"] += 1
            usage = dict(encoder.count - previous)
            elapsed = (time.monotonic_ns() - t) // 1000
            timings.append(elapsed)
            data = {
                "id": identifier,
                "values": {k: round(v, 7) for k, v in features.items()},
                "wall_us": elapsed,
                "cpu_us": (time.process_time_ns() - c) // 1000,
                "usage": usage,
            }
            print(json.dumps(data, separators=(",", ":"), allow_nan=False), file=f)
    import onnxruntime
    import tokenizers

    stats = {
        "model": args.model,
        "projection_sha256": hashlib.sha256(observations).hexdigest(),
        "n": len(seen),
        "max_tokens": TOKEN_LIMIT,
        "totals": dict(encoder.count),
        "init_cpu_s": load_cpu,
        "wall_s": time.perf_counter() - started,
        "cpu_s": time.process_time() - cpu,
        "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "median_us": statistics.median(timings),
        "p95_us": sorted(timings)[math.ceil(0.95 * len(seen)) - 1],
        "versions": {
            "numpy": np.__version__,
            "ort": onnxruntime.__version__,
            "tokenizers": tokenizers.__version__,
        },
    }
    with base.with_suffix(".json").open("x") as f:
        print(json.dumps(stats, indent=2), file=f)
    print(args.model, len(seen), dict(encoder.count), stats["rss_kib"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("install", "project", "collect"))
    parser.add_argument("--backend", type=Path, default=HERE.parents[4] / "backend")
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--requests", type=Path)
    parser.add_argument("--output", type=Path)
    cli = parser.parse_args()
    if cli.mode == "install":
        for db in MODELS.values():
            install(cli.root, db)
    elif cli.mode == "project":
        project(cli.backend, cli.requests)
    elif (
        len(os.sched_getaffinity(0)) == 1
        and os.environ.get("ADBOT_AI_PROVIDER") == "disabled"
    ):
        collect(cli)
    else:
        parser.error("Pin one processor and disable the provider")
