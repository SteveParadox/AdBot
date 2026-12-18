"""Local discriminative experiment. One pass per input. No generation, sampling, or external requests."""

import sys
import json
import time
import resource
import hashlib
import math
from assets import MODELS, target as asset_path
from llama_cpp import Llama
import llama_cpp

INTRO = "<|im_start|>system\n"
USER = "<|im_end|>\n<|im_start|>user\n"
END = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
CONFIGS = {
    2: (
        "Answer Yes / No / Unknown based on the listing. Look for the actual function. A mention, add-on, tool for making one, or support for another product does not qualify.",
        "Listing: {evidence}\nDoes this item itself qualify as one of the {subject}?",
        "Yes No Unknown",
    ),
    3: (
        "Decide whether the evidence directly establishes membership. Reply Yes, No or Unknown.",
        "Requested: {subject}\nObserved: {evidence}\nDoes this listing itself meet every requirement?",
        "Yes No Unknown",
    ),
}


def mask(t):
    return t.replace("<|", "< |").replace("|>", "| >")


def prompt(k, row):
    system, question, opts = CONFIGS[k]
    evidence = json.dumps(
        {
            field: row[field]
            for field in ("record_type", "label", "description")
            if row.get(field)
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        INTRO
        + system
        + USER
        + question.format(
            subject=mask(row["subject"]),
            objective=mask(row["objective"]),
            evidence=mask(evidence),
        )
        + END
    ).encode()


def classify(model, k, row):
    labels = CONFIGS[k][-1]
    options = labels.split(" ") if " " in labels else list(labels)
    pairs = [model.tokenize(v.encode(), add_bos=False, special=False) for v in options]
    if not all(len(x) == 1 for x in pairs):
        raise ValueError("Labels must be single tokens")
    tokens = model.tokenize(prompt(k, row), add_bos=False, special=True)
    if len(tokens) > 280:
        return {"overlong": len(tokens)}
    wall = time.monotonic()
    start = time.process_time()
    model.reset()
    model.eval(tokens)
    logits = model._ctx.get_logits()
    raw = [float(logits[token]) for (token,) in pairs]
    if not all(map(math.isfinite, raw)):
        raise ValueError("Invalid output scores")
    ex = [math.exp(v - max(raw)) for v in raw]
    return {
        "p": [v / sum(ex) for v in ex],
        "z": raw,
        "tokens": len(tokens),
        "wall_s": round(time.monotonic() - wall, 4),
        "cpu_s": round(time.process_time() - start, 4),
    }


if __name__ == "__main__":
    size, choices = sys.argv[1:3]
    if choices != "23" or size not in MODELS:
        raise ValueError("Expected 0.8 or 2 and the protocol pair 23")
    target = asset_path(size)
    length, _, expected = MODELS[size]
    with target.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    if sha != expected or target.stat().st_size != length:
        raise ValueError("Asset verification failed")
    t = time.monotonic()
    model = Llama(
        model_path=str(target),
        n_ctx=320,
        n_batch=320,
        n_ubatch=320,
        n_threads=1,
        n_threads_batch=1,
        verbose=False,
        use_mmap=True,
        n_gpu_layers=0,
    )

    def rss():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    print(
        json.dumps(
            {
                "model": target.name,
                "sha256": sha,
                "llama": llama_cpp.__version__,
                "loaded": round(time.monotonic() - t, 4),
                "rss_kib": rss(),
                "arch": model.metadata.get("general.architecture"),
                "protocols": {k: CONFIGS[int(k)] for k in choices},
            }
        ),
        flush=True,
    )
    for i, line in enumerate(sys.stdin):
        row = json.loads(line)
        scores = {k: classify(model, int(k), row) for k in choices}
        print(
            json.dumps({"id": row["id"], "scores": scores, "rss_kib": rss()}),
            flush=True,
        )
    model.close()
