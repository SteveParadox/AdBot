"""Measure three explicitly installed classification models. No training or labels here."""
import argparse
from io import BytesIO
import os
from pathlib import Path
import resource
import sys

import numpy as np
import onnx
import onnxruntime as ort
from tokenizers import Tokenizer

from data import digest, projection


def instrument(asset, nli):
    # Verify exactly the same graph and tokenizer as the worker before reading.
    buf = BytesIO()
    with nli.open_asset(nli.ASSET_DIR / asset.revision / "tokenizer.json") as f:
        nli.verify(f, asset.files()["tokenizer.json"], buf)
    tokenizer = Tokenizer.from_buffer(buf.getvalue())
    tokenizer.no_padding()
    tokenizer.no_truncation()
    with nli._verified_model(asset) as source:
        model = onnx.load(source, load_external_data=False) if isinstance(source, str) else onnx.load_model_from_string(source)
    names = ("/Div_output_0", "/head/norm/Mul_output_0") if asset == nli.PRIMARY else (
        "/pooler/Gather_output_0", "/pooler/Mul_1_output_0")
    assert all(sum(output in node.output for node in model.graph.node) == 1 for output in names)
    for name in names:
        model.graph.output.append(onnx.helper.make_tensor_value_info(name, onnx.TensorProto.FLOAT, [None, None]))
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.log_severity_level = 3
    options.enable_cpu_mem_arena = options.enable_mem_pattern = False
    return tokenizer, ort.InferenceSession(model.SerializeToString(), sess_options=options, providers=["CPUExecutionProvider"])


def evaluate(backend, mode, part, output, smoke):
    from time import monotonic_ns, process_time_ns
    sys.path.insert(0, str(backend))
    from app.agent import membership as m, offline_nli as nli

    assert Path(m.__file__).resolve().parents[2] == backend and m.POLICY_VERSION == "membership-v11"
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    assert nli.installed() and os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed"
    start, cpu = monotonic_ns(), process_time_ns()
    asset = {"role": nli.COUNTER, "offering": nli.PRIMARY, "topic": nli.RERANKER}[mode]
    rows = projection(part)
    assert len(rows) <= 3200
    tokenizer, session = instrument(asset, nli)
    load_ms = ((monotonic_ns() - start) // 10**6, (process_time_ns() - cpu) // 10**6)
    print(len(rows), mode, part, digest(rows), "load wall/cpu ms", *load_ms, flush=True)
    observed, indices, unavailable, counts = [], [], [], []
    for i, (text, subject) in enumerate(rows):
        if smoke and i >= smoke:
            break
        tick, proc = monotonic_ns(), process_time_ns()
        if mode == "topic":
            pair = (f"Find {subject}.", text)
        elif mode == "offering":
            pair = (text, f"This offering is {m._kind(subject)}.")
        else:
            pair = (text, m.role_claim(subject))
        encoded = tokenizer.encode(*pair)
        if len(encoded.ids) > 160:
            unavailable.append(i)
            continue
        feed = {"input_ids": np.array([encoded.ids], dtype=np.int64),
                "attention_mask": np.array([encoded.attention_mask], dtype=np.int64)}
        result = session.run(None, feed)
        assert len(result) == 3 and all(x.ndim == 2 and x.shape[0] == 1 and np.isfinite(x).all() for x in result)
        observed.append([x[0] for x in result])
        indices.append(i)
        counts.append((len(encoded.ids), (monotonic_ns() - tick) // 1000, (process_time_ns() - proc) // 1000))
        if i % 100 == 0:
            print(i, [len(x[0]) for x in result], resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
        assert monotonic_ns() - start < 10800 * 10**9
    print("totals", len(indices), "skipped", len(unavailable), "tokens, wall us, cpu us", np.sum(counts, axis=0),
          resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    if not smoke:
        with output.open("xb") as f:
            np.savez_compressed(f, digest=digest(rows), mode=mode, part=part, indices=indices, unavailable=unavailable,
                                asset=asset.revision, usage=counts, load_ms=load_ms,
                                **dict(zip(("logits", "pool", "head"), zip(*observed, strict=True), strict=True)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("backend", type=Path)
    cli.add_argument("mode", choices=("role", "topic", "offering"))
    cli.add_argument("part", choices=("general", "edited", "supplement"))
    cli.add_argument("output", type=Path)
    cli.add_argument("--smoke", type=int, default=0)
    args = cli.parse_args()
    evaluate(args.backend.resolve(), args.mode, args.part, args.output, args.smoke)
