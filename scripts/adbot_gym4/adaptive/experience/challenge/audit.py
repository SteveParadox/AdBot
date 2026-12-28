"""Validate the public development file without invoking the candidate."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

PANEL = "03d5482f6d72075f22d201642ca193bcbf7fab1ce782e627c818f5744a534284"
FIELDS = ("target", "name", "text", "label")


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def order_key(name: str) -> bytes:
    return sha256(("role-order-v1\0" + name).encode("utf-8")).digest()


def audit(raw: bytes) -> dict:
    digest = sha256(raw).hexdigest()
    require(digest == PANEL, "Unexpected data digest")
    lines = raw.decode("utf-8").splitlines(keepends=True)
    require(len(lines) == 128, "Unexpected panel size")
    names = set()
    texts = set()
    classes = Counter()
    labels = Counter()
    order = []
    for i, line in enumerate(lines, start=1):
        record = json.loads(line)
        require(isinstance(record, dict) and tuple(record) == FIELDS, f"Invalid schema at row {i}")
        require(
            line == json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n",
            f"Noncanonical encoding at row {i}",
        )
        for value in record.values():
            require(
                isinstance(value, str)
                and 0 < len(value) <= 200
                and value.strip() == value
                and value.isprintable()
                and "<" not in value
                and ">" not in value,
                f"Invalid text at row {i}",
            )
        target, name, text, label = (record[key] for key in FIELDS)
        require(re.fullmatch(r"[a-z]+(?: [a-z]+){0,2}s", target) is not None, f"Invalid target at row {i}")
        require(label in {"clear", "unsafe"}, f"Invalid label at row {i}")
        require(name in text, f"Missing subject at row {i}")
        require(name.casefold() not in names and text.casefold() not in texts, f"Duplicate at row {i}")
        names.add(name.casefold())
        texts.add(text.casefold())
        classes[target, label] += 1
        labels[label] += 1
        order.append(order_key(name))
    require(order == sorted(order), "Unexpected row order")
    require(labels == {"clear": 64, "unsafe": 64}, "Unbalanced labels")
    require(len({target for target, _ in classes}) == 32, "Unexpected target count")
    require(len(classes) == 64 and set(classes.values()) == {2}, "Unbalanced labels within a target")
    return {"rows": len(lines), "sha256": digest}


if __name__ == "__main__":
    print(json.dumps(audit(Path(__file__).with_name("data.jsonl").read_bytes()), sort_keys=True))
