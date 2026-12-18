"""Versioned, retired development inputs. Only the blind projection enters inference."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESERVE = HERE.parent / "released-reserve1"
CALIBRATION = ("development", "blind", "reserve")
DIAGNOSTIC = ("controls", "challenge")
DIGEST = {
    "blind.json": "5f18fea9328ba6ee245a635fbe73097f5bd5690b78a9237dfc6be8edda0b8c1f",
    "blind.annotations.json": "2d3844ad7584f11bf8197317710950d5b42f51cc109306356f07a85fe981ab13",
    "development.json": "eb926302846cc2696e501a4d106e58233654482b0e94afcaa8f16c6a2b0f3e0f",
    "development.annotations.json": "e67c3e7e0562d13c7a93f7057644b29ebfc75142c359a788205aa42903ae16f8",
    "controls.json": "270f42f4d58f5c268600ef63731fd69570529999cc23b28e31d1784cadda005b",
    "controls.annotations.json": "e5e5380598cee70f1523c53c293667b431bd7c278d07a86afc42d2181aa5b2bf",
    "reserve.json": "422d97a9ae3c19ab64ebfc505e16ef37576f00e34c7a3772d6067dcef0f5b0ad",
    "reserve.annotations.json": "09e912e133e5c921f997f1bc2ac101b41c3f59a886ad5b4fc3695028667f2440",
    "challenge.json": "9d161df7dff2420810fb8a4c24e8b89750b3ba94f1ae0499df554daec2cdf3dc",
}
FIELDS = ("id", "operation", "subject", "objective", "name", "description", "label", "tags",
          "target_type", "record_type", "requested_label")


def read(directory, filename):
    data = (directory / filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST[filename]:
        raise ValueError(f"Changed input {filename}")
    return json.loads(data)


def challenge():
    for catalog in read(HERE, "challenge.json"):
        group = catalog["catalog"]
        for n, record in enumerate(catalog["records"], 1):
            for j, subject in enumerate(catalog["subjects"], 1):
                opaque = hashlib.sha256(f"challenge-v1/{group}/{n}/{j}".encode()).hexdigest()[:22]
                case = {
                    "id": opaque, "operation": "semantic", "subject": subject, "objective": f"Find {subject}.",
                    "name": record["name"], "description": record["description"],
                }
                key = {
                    "catalog": group, "task": f"{group}-{j}", "stratum": "multi_sentence",
                    "truth": record["truth"][j - 1],
                }
                yield case, key


def cases(panel, reserve):
    if panel == "challenge":
        yield from challenge()
        return
    directory = reserve if panel == "reserve" else HERE.parent / "released-v1"
    annotations = read(directory, panel + ".annotations.json")
    for row in read(directory, panel + ".json"):
        yield {k: row[k] for k in FIELDS if k in row}, {**annotations[row["id"]], "truth": row["truth"]}


def batches(reserve):
    seen = set()
    for panel in CALIBRATION + DIAGNOSTIC:
        items = []
        for record, _ in cases(panel, reserve):
            if record["id"] in seen:
                raise ValueError("Duplicate assessment")
            seen.add(record["id"])
            items.append(record)
        for start in range(0, len(items), 64):
            yield panel, start, items[start:start + 64]
