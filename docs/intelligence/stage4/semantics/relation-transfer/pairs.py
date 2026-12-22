"""Separate the model input from assessment metadata in the offline study."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

from supplement import additions

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "representation-study"))
from data import TRAIN, records  # noqa: E402

REVISION = "a150876415327c80daeff35ca6f68f5ed8cf5c24"
FILES = {
    "model.safetensors": "4e4fc4977f8d29d2a164255c8f69b9d6c158deeb309bb5e70445b94666ccd9e9",
    "config.json": "8d9f07bf7ba54a6fc3b1962483056f94c39dcf188db4cf61843e1c88f94b2342",
    "tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
}
LABELS = ("nonmatch", "match", "unknown")
EXTENDED = ("augmented", "joint")


def stamp(value):
    payload = json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode()
    return sha256(payload).hexdigest()


@dataclass(frozen=True)
class Pair:
    premise: str
    hypothesis: str


@dataclass(frozen=True)
class Example:
    key: str
    group: str
    task: str
    split: str
    label: int
    pair: Pair
    stratum: str


def examples(mode, *, extra=True):
    seen = set()
    panels = [records("general")]
    if extra:
        panels.append(records("supplement"))
    if mode in EXTENDED:
        panels.append(additions())
    original = set()
    for rows in panels:
        for panel, row, annotation in rows:
            assert row["id"] not in seen
            seen.add(row["id"])
            group = panel + ":" + str(annotation["catalog"])
            task = group + ":" + str(annotation.get("task", row["subject"]))
            description = row["description"].strip().casefold()
            if panel != "additional":
                original.add(description)
            if panel == "additional":
                assert description not in original
                part = "fit"
            elif panel in TRAIN or panel == "supplement":
                index = int(stamp(group), 16) % 5
                part = "fit" if index else "validation"
            else:
                part = "long" if panel == "long" else "controls"
            if mode == "objective" or mode in EXTENDED:
                hypothesis = "This offer satisfies the following request: " + row["objective"].strip()
                if mode == "joint":
                    hypothesis = "They offer " + row["subject"].strip().casefold() + ". " + hypothesis
            elif mode == "role":
                hypothesis = "They offer " + row["subject"].strip().casefold() + "."
            else:
                raise ValueError(mode)
            yield Example(row["id"], group, task, part, LABELS.index(annotation["truth"]),
                          Pair(row["description"].strip(), hypothesis), annotation.get("stratum", ""))


def partitions(mode, *, extra=True):
    data = list(examples(mode, extra=extra))
    parts = {split: [i for i, e in enumerate(data) if e.split == split]
             for split in ("fit", "validation", "long", "controls")}
    assert len(parts["long"]) == 390 and len(parts["controls"]) == 232
    locked = {e.pair.premise.casefold() for e in data if e.split != "fit"}
    purged = [i for i in parts["fit"] if data[i].pair.premise.casefold() in locked]
    parts["fit"] = sorted(set(parts["fit"]) - set(purged))
    assert not set(data[i].group for i in parts["fit"]) & set(data[i].group for i in parts["validation"])
    assert set(range(len(data))) == set(sum(parts.values(), [])) | set(purged)
    return data, parts, purged


def selection(data, indices, predictions):
    """Objective-balanced F1 used only on validation."""
    per_task = {}
    errors = 0
    for index, value in zip(indices, predictions, strict=True):
        key, truth = data[index].task, data[index].label
        pairs = per_task.setdefault(key, [])
        pairs.append((truth, value))
        errors += value == 1 and truth != 1
    f = []
    for pairs in per_task.values():
        for label in (0, 1):
            actual = sum(t == label for t, v in pairs)
            proposed = sum(v == label for t, v in pairs)
            assert actual
            f.append(2 * sum(t == v == label for t, v in pairs) / (actual + proposed))
    return sum(f) / len(f), -errors
