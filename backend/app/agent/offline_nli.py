"""Explicitly installed CPU entailment and ranking models with no download path."""

import hashlib
import math
import os
import stat
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Asset:
    repository: str
    revision: str
    model: str
    model_size: int
    model_sha: str
    tokenizer_size: int
    tokenizer_sha: str

    def files(self):
        return {
            "tokenizer.json": (self.tokenizer_size, self.tokenizer_sha),
            "onnx/" + self.model: (self.model_size, self.model_sha),
        }


PRIMARY = Asset(
    "MoritzLaurer/ModernBERT-large-zeroshot-v2.0", "a51e07b524299e309dd2b88d48b0cfa2bd9ec598",
    "model_quantized.onnx", 398_075_859, "4fcd879d3433e2fff506ac86221b4656f6a960653752ee87d087efd3a64cc128",
    3_583_228, "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30",
)
COUNTER = Asset(
    "cross-encoder/nli-deberta-v3-xsmall", "a150876415327c80daeff35ca6f68f5ed8cf5c24",
    "model_quint8_avx2.onnx", 87_377_068, "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
    8_656_624, "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
)
RERANKER = Asset(
    "mixedbread-ai/mxbai-rerank-xsmall-v1", "b5c6e9da73abc3711f593f705371cdbe9e0fe422",
    "model_quantized.onnx", 87_245_802, "15ef19a6de90be7d52b627f2c784107bd806e64826450f41fb75fa4f0179ab30",
    8_649_139, "305674b4d785287feecfb5f73f24aa75e9b57c87c579cfe24fbd207987d4b4c4",
)
ASSETS = (PRIMARY, COUNTER, RERANKER)
REVISION = "membership-v1-" + hashlib.sha256("".join(a.revision for a in ASSETS).encode()).hexdigest()[:16]
ASSET_DIR = Path(sys.prefix) / "share" / "adbot" / REVISION
_CPU = threading.BoundedSemaphore(1)
# Reserve initialization slack on a cold worker. Digest verification and
# native graph compilation are substantially slower than a single pair.
# Read and updated only under _CPU, for the process-local LRU entries.
_WARM = set()
_COLD_SECONDS = {PRIMARY: 8, COUNTER: 3, RERANKER: 4}
_WIDTH = {PRIMARY: 2, COUNTER: 3, RERANKER: 1}


class Unavailable(Exception):
    """A bounded refusal. Never substitute lexical scores for an unavailable model."""


def installed():
    return (ASSET_DIR / "installed").is_file()


def verify(handle, expected, output=None):
    size, digest = expected
    info = os.fstat(handle.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_size != size:
        raise Unavailable("Invalid semantic asset size or file type")
    checksum = hashlib.sha256()
    remaining = size + 1
    while remaining:
        data = handle.read(min(1 << 20, remaining))
        if not data:
            break
        remaining -= len(data)
        checksum.update(data)
        if output:
            output.write(data)
    if remaining != 1 or checksum.hexdigest() != digest:
        raise Unavailable("Semantic asset checksum mismatch")


def open_asset(path):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    return os.fdopen(os.open(path, flags), "rb")


@contextmanager
def _verified_model(asset):
    """Hand ORT an immutable verified snapshot, without retaining a second copy."""
    path = ASSET_DIR / asset.revision / asset.model
    expected = asset.files()["onnx/" + asset.model]
    with open_asset(path) as handle:
        if sys.platform == "linux" and hasattr(os, "memfd_create") and Path("/proc/self/fd").is_dir():
            import fcntl

            fd = os.memfd_create("verified-nli", flags=os.MFD_ALLOW_SEALING | os.MFD_CLOEXEC)
            with os.fdopen(fd, "wb") as snapshot:
                verify(handle, expected, snapshot)
                snapshot.flush()
                # Linux uapi/linux/fcntl.h constants may be missing on Python
                # builds targeting older glibc. Seals prevent later mutations.
                add_seals = getattr(fcntl, "F_ADD_SEALS", 1033)
                fcntl.fcntl(fd, add_seals, 0x01 | 0x02 | 0x04 | 0x08)
                yield f"/proc/self/fd/{fd}"
        else:
            from io import BytesIO

            buffer = BytesIO()
            verify(handle, expected, buffer)
            yield buffer.getvalue()


@lru_cache(maxsize=len(ASSETS))
def _load(asset):
    """Called only with the worker semaphore held. No repository code is executed."""
    from io import BytesIO

    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    buffer = BytesIO()
    with open_asset(ASSET_DIR / asset.revision / "tokenizer.json") as handle:
        verify(handle, asset.files()["tokenizer.json"], buffer)
    tokenizer = Tokenizer.from_buffer(buffer.getvalue())
    tokenizer.no_padding()
    tokenizer.no_truncation()
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.log_severity_level = 3
    options.enable_cpu_mem_arena = options.enable_mem_pattern = False
    with _verified_model(asset) as source:
        session = ort.InferenceSession(source, sess_options=options, providers=["CPUExecutionProvider"])
    return np, tokenizer, session


class Paused(Exception):
    """Release the CPU slot and yield to the job pause gate before another pair."""


def _prediction(asset, output):
    if output.shape != (1, _WIDTH[asset]):
        raise Unavailable("Unexpected semantic model output")
    logits = tuple(map(float, output[0]))
    if not all(map(math.isfinite, logits)):
        raise Unavailable("Nonfinite semantic model output")
    if asset == RERANKER:
        # A relevance logit has no entailment class. Preserve its scale
        # for independent calibration against the two classifier outputs.
        return round(logits[0], 9)
    weights = [math.exp(v - max(logits)) for v in logits]
    distribution = tuple(value / sum(weights) for value in weights)
    return distribution[0] if asset == PRIMARY else distribution


class LocalInference:
    """One job-local cache and a shared admission and result deadline.

    Native calls already executing cannot be killed. The async worker stops
    waiting at the deadline and retains the entire in-flight reservation.
    """

    def __init__(self, pairs, seconds):
        self.limit = min(1024, max(0, pairs))
        self.deadline = time.monotonic() + min(180, max(0, seconds))
        self.cancelled = threading.Event()
        self.admission = None
        self.scores = {}
        self.usage = {"asset": REVISION, "pairs": 0, "cache_hits": 0, "tokens": 0,
                      "cpu_ms": 0, "elapsed_ms": 0, "unavailable": 0}

    def score(self, premise, hypothesis, asset=PRIMARY):
        if self.cancelled.is_set():
            raise Unavailable("Local inference cancelled")
        if self.admission is not None and not self.admission():
            raise Paused
        if not premise.strip() or len(premise) > 1400 or not hypothesis or len(hypothesis) > 480:
            raise Unavailable("Incomplete input")
        key = (asset.revision, premise, hypothesis)
        if key in self.scores:
            self.usage["cache_hits"] += 1
            return self.scores[key]
        start = time.monotonic()
        if self.usage["pairs"] >= self.limit or start >= self.deadline or not installed():
            raise Unavailable("No available local inference budget")
        while not _CPU.acquire(timeout=max(0, min(0.1, self.deadline - time.monotonic()))):
            if self.cancelled.is_set() or time.monotonic() >= self.deadline:
                raise Unavailable("Local inference capacity exhausted")
        cpu = time.thread_time_ns()
        try:
            if self.cancelled.is_set() or time.monotonic() >= self.deadline:
                raise Unavailable("Local inference stopped")
            if self.admission is not None and not self.admission():
                raise Paused
            if asset not in _WARM and self.deadline - time.monotonic() < _COLD_SECONDS[asset]:
                raise Unavailable("Insufficient time to initialize an offline model")
            try:
                np, tokenizer, session = _load(asset)
            except Unavailable:
                # Invalid or damaged installation. A different row cannot
                # repair it, and repeated checksum work is expensive.
                self.limit = 0
                raise
            _WARM.add(asset)
            if self.cancelled.is_set() or time.monotonic() >= self.deadline:
                raise Unavailable("Local inference stopped")
            encoded = tokenizer.encode(premise, hypothesis)
            if len(encoded.ids) > 160 or self.cancelled.is_set() or time.monotonic() >= self.deadline:
                raise Unavailable("Local inference cannot cover the complete text in budget")
            if self.admission is not None and not self.admission():
                raise Paused
            self.usage["pairs"] += 1
            self.usage["tokens"] += len(encoded.ids)
            # Singleton inputs avoid batch-dependent activation quantization.
            feed = {"input_ids": np.array([encoded.ids], dtype=np.int64),
                    "attention_mask": np.array([encoded.attention_mask], dtype=np.int64)}
            if any(item.name == "token_type_ids" for item in session.get_inputs()):
                feed["token_type_ids"] = np.array([encoded.type_ids], dtype=np.int64)
            prediction = _prediction(asset, session.run(None, feed)[0])
            if self.cancelled.is_set() or time.monotonic() > self.deadline:
                raise Unavailable("Late local inference")
            self.scores[key] = prediction
            return self.scores[key]
        except (Paused, Unavailable):
            raise
        except Exception:
            self.limit = 0
            raise Unavailable("Local semantic model unavailable") from None
        finally:
            self.usage["cpu_ms"] += (time.thread_time_ns() - cpu) // 1_000_000
            self.usage["elapsed_ms"] += int((time.monotonic() - start) * 1000)
            _CPU.release()
