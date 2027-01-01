"""Read-only experimental review queue. Return all input positions, never a verdict."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
from time import monotonic

# Resolve the checked-in sibling worker without a global environment change.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "semantic_experiment"))

DIGEST = {
    "pair": "f82aa0b69ebb45ec00b407500bad45ee3d40ebacf7a1c64c3b6e4721e10ad32c",
    "context": "e68588139f9c04de319db87fb02191a3d1891dd3916209c08db9c6d5eec5ae44",
}


def terms(value):
    return re.findall(r"[^\W_]+", value.casefold())


def lexical(rows):
    query = set(terms(rows[0]["objective"]))
    docs = [Counter(terms(row["description"])) for row in rows]
    average = max(1.0, sum(doc.total() for doc in docs) / len(docs))
    freq = Counter(word for doc in docs for word in doc if word in query)
    for doc in docs:
        k = 1.2 * (0.25 + 0.75 * doc.total() / average)
        yield sum(
            math.log(1 + (len(docs) - freq[t] + 0.5) / (freq[t] + 0.5))
            * doc[t]
            * 2.2
            / (doc[t] + k)
            for t in sorted(query.intersection(doc))
        )


def permutations(rows, scores):
    if len(rows) != len(scores) or not all(math.isfinite(v) for v in scores):
        raise ValueError("Incomplete or invalid priority scores")
    return sorted(range(len(rows)), key=lambda i: (-scores[i], i))


def params(mode):
    raw = (Path(__file__).parent / (mode + ".json")).read_bytes()
    if sha256(raw).hexdigest() != DIGEST[mode]:
        raise ValueError("Review coefficients changed")
    return json.loads(raw)


def learned(rows, nli, rerank, context=None):
    import numpy as np
    from decision import features, logits, probabilities

    x = np.asarray(
        [features(r, n, b) for r, n, b in zip(rows, nli, rerank, strict=True)]
    )
    if context is not None:
        s = np.asarray(context).clip(1e-6, 1 - 1e-6)
        x = np.c_[x, s, np.log(s) - np.log1p(-s)]
    model = params("context" if context is not None else "pair")
    return probabilities(logits(x, model) / model["temperature"])[:, 0].tolist()


def queue(rows, mode="lexical", assets=None, seconds=120):
    if (
        not isinstance(rows, list)
        or not 1 <= len(rows) <= 128
        or not 0 < seconds <= 300
    ):
        raise ValueError("Invalid review budget")
    for row in rows:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(k), str) or not row[k].strip() or len(row[k]) > limit
            for k, limit in (
                ("description", 1400),
                ("objective", 1600),
                ("subject", 160),
            )
        ):
            raise ValueError("Missing or oversized observation")
        if any(row[k] != rows[0][k] for k in ("objective", "subject")):
            raise ValueError("Mixed requests")
    if mode not in ("lexical", "pair", "context"):
        raise ValueError("Unknown review mode")
    start = monotonic()
    deadline = start + seconds
    calls = tokens = 0
    scores = list(lexical(rows))
    used = "lexical"
    reason = None
    if mode != "lexical":
        try:
            if assets is None:
                raise FileNotFoundError
            from semantic_onnx import LocalPairs
            from signals import pairs

            outputs = {}
            for key in (
                "deberta",
                "reranker",
                *(["modernbert"] if mode == "context" else []),
            ):
                if monotonic() >= deadline:
                    raise TimeoutError
                engine = LocalPairs(assets, key)
                try:
                    outputs[key] = [
                        engine.score(
                            pairs(r, key)[1:2]
                            if key == "modernbert"
                            else pairs(r, key),
                            deadline=deadline,
                        )
                        for r in rows
                    ]
                finally:
                    calls += engine.calls
                    tokens += engine.tokens
                    del engine
            extra = (
                [v[0][0] for v in outputs["modernbert"]] if mode == "context" else None
            )
            ranked = learned(rows, outputs["deberta"], outputs["reranker"], extra)
            if monotonic() >= deadline:
                raise TimeoutError
            scores = ranked
            used = mode
        except (ImportError, OSError, ValueError, RuntimeError, TimeoutError) as error:
            # Do not publish a partially scored prefix or disclose private content.
            reason = type(error).__name__
    return dict(
        order=permutations(rows, scores),
        mode=used,
        fallback=reason,
        calls=calls,
        tokens=tokens,
        elapsed_ms=round((monotonic() - start) * 1000, 3),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=["lexical", "pair", "context"], default="lexical"
    )
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--seconds", type=int, default=120)
    args = parser.parse_args()
    raw = sys.stdin.buffer.read(1_000_001)
    if len(raw) > 1_000_000:
        parser.error("Input too large")
    print(json.dumps(queue(json.loads(raw), args.mode, args.assets, args.seconds)))
