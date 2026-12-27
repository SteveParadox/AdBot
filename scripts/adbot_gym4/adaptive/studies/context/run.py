"""Isolated classifier. Pass only sanitized public observation JSONL."""

import argparse
import json
from dataclasses import asdict
import os
from pathlib import Path
import resource
import signal
import sys
from time import perf_counter, process_time

from app.agent.adaptive import propositions

from .assets import MODELS
from ..nli.predict import CrossEncoder, digest, output, verify

START = perf_counter()


class ReviewModel(CrossEncoder):
    def __init__(self, bundle, directory):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer, __version__

        self.np = np
        self.versions = {
            "numpy": np.__version__,
            "tokenizers": __version__,
            "onnxruntime": ort.__version__,
        }
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        config = ort.SessionOptions()
        config.inter_op_num_threads = config.intra_op_num_threads = 1
        config.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        config.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(
            str(directory / "onnx" / bundle.model),
            config,
            providers=["CPUExecutionProvider"],
        )
        if self.session.get_providers() != ["CPUExecutionProvider"]:
            raise ValueError("Only CPU inference is supported")
        self.labels = bundle.labels

    def forecast(self, sample):
        start, cpu = perf_counter(), process_time()
        signal.alarm(180)
        if (
            set(sample) != {"id", "passages", "entity", "objective"}
            or len(sample["passages"]) > 32
        ):
            raise ValueError("Invalid sample projection")
        if any(
            set(p) - {"text", "subject", "id", "source"} for p in sample["passages"]
        ):
            raise ValueError("Unexpected context")
        if sum(len(p["text"]) for p in sample["passages"]) > 16000:
            raise ValueError("Observation too long")
        result = {"id": sample["id"], "scores": {}}
        try:
            script = propositions.views(
                sample["objective"], sample["entity"], sample["passages"]
            )
            wanted = {}
            for name, item in script.items():
                wanted.setdefault(item, []).append(name)
            entries, usage = self.run(
                [
                    (names, list(item.indices), item.premise, item.hypothesis)
                    for item, names in wanted.items()
                ]
            )
            result["usage"] = usage
            for row in entries:
                for name in row["atom"]:
                    result["scores"][name] = {
                        "prob": dict(zip(self.labels, row["prob"], strict=True)),
                        "indices": row["refs"],
                    }
        except ValueError:
            result["error"] = "invalid-input-or-limit"
        result["cpu_us"] = round((process_time() - cpu) * 1e6)
        result["elapsed_us"] = round((perf_counter() - start) * 1e6)
        signal.alarm(0)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("cache", type=Path)
    parser.add_argument("observations", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    os.environ.update(
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false"
    )
    resource.setrlimit(resource.RLIMIT_AS, (4_000_000_000, 4_000_000_000))
    bundle = MODELS[args.model]
    directory = bundle.validate(args.cache)
    inputs = digest(args.observations)
    addr = Path(__file__)
    checks = {
        p.name: digest(p)
        for p in [
            addr,
            addr.with_name("assets.py"),
            Path(propositions.__file__),
            addr.parent.parent / "nli" / "predict.py",
        ]
    }
    before = perf_counter()
    model = ReviewModel(bundle, directory)
    meta = dict(
        model=asdict(bundle),
        version={**model.versions, "python": sys.version},
        elapsed_load=perf_counter() - before,
        code=checks,
        inputs=inputs,
    )
    with args.observations.open() as samples, args.out.open("x") as dest:
        for i, line in enumerate(samples, 1):
            dest.write(output(model.forecast(json.loads(line))))
            dest.flush()
            if i % 100 == 0:
                print(args.model, i, round(perf_counter() - before, 2), flush=True)
    meta["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    meta["wall_s"] = perf_counter() - START
    meta["cpu_s"] = process_time()
    verify(args.observations, inputs)
    bundle.validate(args.cache)
    meta["outputs"] = digest(args.out)
    args.out.with_suffix(".json").write_text(output(meta))
    print(args.model, meta["wall_s"], meta["peak_kib"])


if __name__ == "__main__":
    main()
