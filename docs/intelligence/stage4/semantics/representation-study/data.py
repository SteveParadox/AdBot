"""Open only publicly released material, never a live acceptance panel."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / p) for p in ("calibration-v4", "objective-transfer", "layout-transfer")]
from collect import PANEL, load  # noqa: E402
from observe import transform  # noqa: E402
from transfer import ALL, TRAIN, NEWDEV, cases  # noqa: E402


def records(part):
    if part == "supplement":
        with (HERE.parent / "relations-training/training.jsonl").open() as fp:
            for line in fp:
                row = json.loads(line)
                yield "supplement", row, {k: row[k] for k in ("catalog", "stratum", "truth", "subject")}
        return
    if part != "general" and part != "edited":
        raise ValueError(part)
    for panel in ALL:
        for row, annotation in cases(panel, NEWDEV):
            if row["operation"] == "semantic":
                if part == "edited":
                    _, row = transform(row)
                yield panel, row, annotation
    if part == "general":
        annotations = load(PANEL, "development.annotations.json")
        for row in load(PANEL):
            if row["operation"] == "semantic":
                yield "long", row, {**annotations[row["id"]], "truth": row["truth"]}


def projection(part):
    rows = [(r["description"], " ".join(r["subject"].casefold().split())) for _, r, _ in records(part)]
    if part != "supplement":
        assert len(rows) == 1393 + 390 * (part == "general")
    return rows


def digest(rows):
    return sha256(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


def metadata(part):
    return [{"id": row["id"], "panel": panel, "catalog": panel + ":" + str(meta["catalog"]),
             "task": panel + ":" + str(meta.get("task", row["subject"])), "stratum": meta.get("stratum"),
             "truth": meta["truth"], "train": panel in TRAIN} for panel, row, meta in records(part)]
