"""Research-only offline CPU scoring. No provider, application imports or model downloads."""

import hashlib
import math
import os
from pathlib import Path
import stat
from time import monotonic

# Hugging Face revision, graph name, byte lengths and SHA-256. See model-selection.md.
ASSETS = {
    "minilm": (
        "sentence-transformers/all-MiniLM-L6-v2",
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        "model_quint8_avx2.onnx",
        23046789,
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
        466247,
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    "reranker": (
        "mixedbread-ai/mxbai-rerank-xsmall-v1",
        "b5c6e9da73abc3711f593f705371cdbe9e0fe422",
        "model_quantized.onnx",
        87245802,
        "15ef19a6de90be7d52b627f2c784107bd806e64826450f41fb75fa4f0179ab30",
        8649139,
        "305674b4d785287feecfb5f73f24aa75e9b57c87c579cfe24fbd207987d4b4c4",
    ),
    "deberta": (
        "cross-encoder/nli-deberta-v3-xsmall",
        "a150876415327c80daeff35ca6f68f5ed8cf5c24",
        "model_quint8_avx2.onnx",
        87377068,
        "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
        8656624,
        "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
    ),
    "modernbert": (
        "MoritzLaurer/ModernBERT-large-zeroshot-v2.0",
        "a51e07b524299e309dd2b88d48b0cfa2bd9ec598",
        "model_quantized.onnx",
        398075859,
        "4fcd879d3433e2fff506ac86221b4656f6a960653752ee87d087efd3a64cc128",
        3583228,
        "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30",
    ),
}


def _read(path, size, digest):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as src:
        st = os.fstat(src.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != size:
            raise ValueError("Invalid asset type or size")
        data = src.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Local model failed integrity check")
    return data


class LocalPairs:
    """Call in a dedicated experiment worker. No global caches. The supplied assets must already exist."""

    def __init__(self, asset_root, model="deberta", *, batch_size=1):
        if model not in ASSETS or type(batch_size) is not int or not 1 <= batch_size <= 8:
            raise ValueError("Unsupported model or batch size")
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.model, self.batch_size = model, batch_size
        self.tokens = self.rows = self.calls = 0
        self.np = np
        _, revision, graph, size, sha, tsize, tsha = ASSETS[model]
        base = Path(asset_root) / revision
        self.tokenizer = Tokenizer.from_buffer(_read(base / "tokenizer.json", tsize, tsha))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(
            _read(base / graph, size, sha), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {field.name for field in self.session.get_inputs()}

    def _run(self, rows, deadline):
        np = self.np
        if not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= 64:
            raise ValueError("Supply one to 64 observations")
        for i in range(0, len(rows), self.batch_size):
            batch = rows[i : i + self.batch_size]
            if deadline is not None and monotonic() >= deadline:
                raise TimeoutError("Expired before inference")
            encoded = []
            for row in batch:
                if not isinstance(row, (list, tuple)) or len(row) != (1 if self.model == "minilm" else 2):
                    raise ValueError("Unexpected input shape")
                if any(type(v) is not str or not v.strip() or len(v) > 4096 for v in row):
                    raise ValueError("Empty or oversized semantic input")
                seq = self.tokenizer.encode(*row)
                if len(seq.ids) > 256:
                    raise ValueError("Oversized evidence. No truncation performed")
                encoded.append(seq)
            self.tokens += sum(len(seq.ids) for seq in encoded)
            width = max(len(seq.ids) for seq in encoded)
            for seq in encoded:
                seq.pad(width, pad_id=50283 if self.model == "modernbert" else 0)
            feed = {
                key: np.asarray([getattr(seq, source) for seq in encoded], dtype=np.int64)
                for key, source in (
                    ("input_ids", "ids"),
                    ("attention_mask", "attention_mask"),
                    ("token_type_ids", "type_ids"),
                )
                if key in self.inputs
            }
            self.rows += len(batch)
            self.calls += 1
            output = self.session.run(None, feed)[0]
            if deadline is not None and monotonic() >= deadline:
                raise TimeoutError("Late inference")
            if not np.isfinite(output).all() or len(output) != len(batch):
                raise ValueError("Invalid semantic result")
            yield output, feed["attention_mask"]

    def score(self, pairs, *, deadline=None):
        """DeBERTa returns (entailment, neutral, contradiction). ModernBERT returns
        (entailment, non-entailment, 0), with no learned contradiction probability.
        Reranker returns raw relevance logits.
        """
        width = {"reranker": 1, "deberta": 3, "modernbert": 2}[self.model]
        results = []
        for scores, _ in self._run(pairs, deadline):
            if scores.ndim != 2 or scores.shape[1] != width:
                raise ValueError("Unexpected logit shape")
            for logits in scores.tolist():
                if self.model == "reranker":
                    results.append(logits[0])
                else:
                    top = max(logits)
                    weights = [math.exp(x - top) for x in logits]
                    p = [x / sum(weights) for x in weights]
                    results.append((p[1], p[2], p[0]) if width == 3 else (p[0], p[1], 0.0))
        return results

    def encode(self, sentences, *, deadline=None):
        """Attention-masked mean pooling and row-normalization, in input order."""
        if self.model != "minilm" or not isinstance(sentences, (tuple, list)) or len(sentences) > 64:
            raise ValueError("Supply one to 64 sentences to MiniLM")
        out = []
        np = self.np
        for states, mask in self._run([(text,) for text in sentences], deadline):
            if states.shape != (*mask.shape, 384):
                raise ValueError("Unexpected embedding shape")
            pooled = np.sum(states * mask[:, :, None], axis=1) / np.sum(mask, axis=1)[:, None]
            norms = np.linalg.norm(pooled, axis=1, keepdims=True)
            if not (norms > 0).all() or not np.isfinite(norms).all():
                raise ValueError("Invalid embedding")
            out.append(pooled / norms)
        return np.concatenate(out, axis=0)
