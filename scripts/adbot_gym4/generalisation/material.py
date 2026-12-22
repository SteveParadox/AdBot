"""Read only explicitly released, historical material. Never open sealed Gym splits."""

import hashlib
import json
from pathlib import Path
import subprocess

REVISION = "ffda589da8e6f9dc9c1a1e76b635940998506355"
ROOT = "docs/intelligence/stage4/semantics/"
SPLITS = {
    "training": ["relations-training/training.jsonl", "relations-training2/training.jsonl"],
    "development": ["released-v1/development.json", "released-v1/controls.json"],
    "calibration": ["released-reserve1/reserve.json"],
    "validation": ["released-newdev/original/development.json", "released-longcatalog/development.json"],
}
FIELDS = ("name", "subject", "objective", "description", "label", "tags", "operation", "requested_label")


def public(split):
    for path in SPLITS[split]:
        content = subprocess.check_output(["git", "show", REVISION + ":" + ROOT + path])
        rows = json.loads(content) if path.endswith(".json") else map(json.loads, content.splitlines())
        for i, r in enumerate(rows):
            if r.get("operation", "semantic") == "semantic":
                yield dict(
                    r,
                    operation="semantic",
                    name=r.get("name", ""),
                    domain=r.get("domain", r.get("catalog")),
                    origin=path,
                    id=hashlib.sha256(f"{path}/{i}".encode()).hexdigest()[:16],
                )


def records(source):
    return list(public(source)) if source in SPLITS else list(map(json.loads, Path(source).read_text().splitlines()))


def payload(record):
    return {k: record[k] for k in FIELDS if k in record}


def payload_digest(items):
    """Bind the ordered observable fields, excluding IDs, strata and answers."""
    encoded = json.dumps(
        [payload(item) for item in items], sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


# Pinned revisions used by the research worker. Bump the protocol on any
# change to query construction, sequence policy or batch composition.
MODEL_REVISIONS = {
    "deberta": "a150876415327c80daeff35ca6f68f5ed8cf5c24",
    "reranker": "b5c6e9da73abc3711f593f705371cdbe9e0fe422",
    "modernbert": "a51e07b524299e309dd2b88d48b0cfa2bd9ec598",
}


def binding(items, model):
    return {
        "ordered_payload_sha256": payload_digest(items),
        "revision": MODEL_REVISIONS[model],
        "protocol": "evidence-pairs-v1-singleton",
    }
