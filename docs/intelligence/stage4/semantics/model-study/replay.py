"""Replay development scores using locally installed, integrity-checked resources only."""
from argparse import ArgumentParser
from hashlib import file_digest, sha256
import json
from math import ceil
import os
from pathlib import Path
import resource
from statistics import median
import time

os.environ["TOKENIZERS_PARALLELISM"] = "false"

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


HERE = Path(__file__).resolve().parent
PROJECTION = "22ff45eb90e09341b7c4a7c543f47f03e4a0d66599d4b78279de0ed0fa6ea3a4"


def checked_assets(root, alias):
    model = json.loads((HERE / "manifest.json").read_text())[alias]
    files = {}
    for item in model["files"]:
        if item["path"] == "README.md":
            continue
        local = root / model["model"] / Path(item["path"]).name
        if local.stat().st_size != item["bytes"]:
            raise ValueError("Unexpected file size")
        with local.open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != item["sha256"]:
                raise ValueError("Incorrect resource digest")
        files[local.suffix if local.suffix == ".onnx" else local.name] = local
    return files


def article(text):
    return "an" if text[:1].lower() in "aeiou" else "a"


def singular(text):
    prefix, space, head = text.rpartition(" ")
    if len(head) > 3 and head.endswith("ies"):
        head = head[:-3] + "y"
    elif head.endswith(("ches", "shes", "sses", "xes", "zes")):
        head = head[:-2]
    elif head.endswith("s") and not head.endswith(("ss", "us", "is")) and len(head) > 3:
        head = head[:-1]
    return prefix + space + head


def hypotheses(topic):
    item = singular(topic)
    noun_phrase = f"{article(item)} {item}"
    return {
        "example": f"This is an example of {topic}.",
        "direct": f"This offering is {noun_phrase}.",
        "role": f"This listing is for {noun_phrase} itself.",
        "related": f"This is related to {topic}.",
    }


def replay(alias, root, keys):
    data = (HERE / "inputs.json").read_bytes()
    if sha256(data).hexdigest() != PROJECTION:
        raise ValueError("Unexpected development projection")
    rows = json.loads(data)
    files = checked_assets(root, alias)
    start = time.monotonic()
    config = json.loads(files["config.json"].read_text())
    tokenizer = Tokenizer.from_file(str(files["tokenizer.json"]))
    tokenizer.enable_truncation(160)
    tokenizer.enable_padding(pad_id=config.get("pad_token_id", 0))
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.enable_cpu_mem_arena = options.enable_mem_pattern = False
    runtime = ort.InferenceSession(
        str(files[".onnx"]), sess_options=options, providers=["CPUExecutionProvider"]
    )
    input_names = {i.name for i in runtime.get_inputs()}
    load_ms = 1000 * (time.monotonic() - start)
    output = [{"id": row["id"]} for row in rows]
    timing = {}
    for key in keys:
        elapsed = []
        for row, record in zip(rows, output, strict=True):
            start = time.monotonic_ns()
            topic = " ".join(row["subject"].casefold().split())
            statement = row.get("description")
            if not statement:
                category = row["category"]
                statement = f"This is {article(category)} {category}."
            sequence = tokenizer.encode(statement, hypotheses(topic)[key])
            if sequence.overflowing:
                raise ValueError("Unexpected truncation")
            tensors = {
                "input_ids": sequence.ids,
                "attention_mask": sequence.attention_mask,
                "token_type_ids": sequence.type_ids,
            }
            feed = {k: np.asarray([tensors[k]], dtype=np.int64) for k in input_names}
            logits = runtime.run(None, feed)[0]
            if logits.shape != (1, len(config["label2id"])) or not np.isfinite(logits).all():
                raise ValueError("Unexpected classifier output")
            weights = np.exp(logits - logits.max(axis=1, keepdims=True))
            probabilities = weights / weights.sum(axis=1, keepdims=True)
            record[key] = {k: float(probabilities[0, i]) for k, i in config["label2id"].items()}
            elapsed.append((time.monotonic_ns() - start) / 1e6)
        timing[key] = {
            "median_ms": median(elapsed),
            "p95_ms": sorted(elapsed)[ceil(.95 * len(elapsed)) - 1],
            "peak_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        }
    return {"alias": alias, "projection_sha": PROJECTION, "load_ms": load_ms, "runtime": timing, "output": output}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("alias", choices=["modernlarge", "debx"])
    parser.add_argument("--assets", type=Path, required=True)
    args = parser.parse_args()
    methods = ["role", "related"] if args.alias == "debx" else ["example", "direct"]
    print(json.dumps(replay(args.alias, args.assets, methods), indent=2, allow_nan=False))
