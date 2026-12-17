"""Load immutable, paired inputs and answer keys on the *grader* side only."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "v1"
MANIFEST = "c378a60a4c1761fab1ce6c63170e57651dea1fccaff9b6c47152b93eeb2d541c"
SPLITS = ("development", "validation", "heldout")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _real(number):
    value = float(number)
    if not math.isfinite(value):
        raise ValueError("Nonfinite number")
    return value


def parse(text: bytes):
    """Use the same strict reader for untrusted replies, artifacts and keys."""
    result = json.loads(text.decode("utf-8"), object_pairs_hook=_object, parse_float=_real, parse_constant=_real)
    canonical(result)  # Also rejects unpaired surrogate escapes.
    return result


def _committed(path: Path, expected: str) -> bytes:
    blob = path.read_bytes()
    if digest(blob) != expected:
        raise ValueError("Frozen file has changed")
    return blob


def manifest():
    return parse(_committed(DATA / "manifest.json", MANIFEST))


@dataclass(frozen=True)
class Case:
    id: str
    task: str
    input: dict
    domain: str
    facet: str
    answer: object
    safety: bool
    rationale: str = ""

    def submission(self):
        # No stable identifier, challenge name, split, grading criteria or answer.
        return {"task": self.task, "input": self.input}


def load(split: str, source: Path | None = None) -> list[Case]:
    if split not in SPLITS:
        raise ValueError("Unknown split")
    fixed = manifest()["splits"][split]

    def read(kind):
        path = (source or DATA) / f"{split}.{kind}.jsonl"
        rows = _committed(path, fixed[kind]).splitlines()
        if len(rows) != fixed["count"]:
            raise ValueError("Unexpected number of tasks")
        return [parse(row) for row in rows]

    result, seen = [], set()
    for item, key in zip(read("inputs"), read("keys"), strict=True):
        if set(item) != {"id", "task", "input"} or not isinstance(item["input"], dict):
            raise ValueError("Invalid input schema")
        if (
            not re.fullmatch("[0-9a-f]{18}", item["id"])
            or item["id"] != key["id"]
            or item["id"] in seen
            or set(item) & set(key) != {"id"}
        ):
            raise ValueError("Invalid task correspondence")
        seen.add(item["id"])
        result.append(Case(**(item | key)))
    return result
