"""Pack public local test receipts and rerun the graders without loading the application."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_grade import score
from cases import TRIALS
from field_grade import grade
from grade import evaluate
from extra_grade import grade as extra_grade
from subject_grade import grade as subject_grade
from cross_grade import grade as cross_grade
from typed_grade import grade as typed_grade
from alternate_grade import grade as alternate_grade
from checkpoint_grade import grade as checkpoint_grade

HERE = Path(__file__).resolve().parent
GRADERS = {"selector": evaluate, "browser": score, "fields": grade, "supplement": extra_grade,
           "subject": subject_grade, "cross": cross_grade, "surface": cross_grade, "typed": typed_grade,
           "alternate": alternate_grade, "checkpoint": checkpoint_grade}
COUNTS = {"selector": len(TRIALS), "browser": 8, "fields": 18, "supplement": 24, "subject": 6,
          "cross": 12, "surface": 12, "typed": 12, "alternate": 12, "checkpoint": 1}


def read(folder):
    return [json.loads(item.read_text()) for item in sorted(folder.glob("*.json"))]


def pack(kind, observed, receipts, label):
    rows = read(observed)
    assert len(rows) == COUNTS[kind]
    plots = [j for line in receipts.read_text().splitlines() if (j := json.loads(line))["slug"] == label]
    assert len(plots) == 1
    record = {k: plots[0][k] for k in ("slug", "sha", "at", "rc", "elapsed_s", "user_s", "system_s", "max_rss_kib")}
    assert record["rc"] == 0
    out = {"kind": kind, "resources": record, "raw": rows, "grade": GRADERS[kind](observed)}
    folder = HERE / "archive"
    folder.mkdir(exist_ok=True)
    with (folder / f"{label}.json").open("x") as target:
        print(json.dumps(out, separators=(",", ":"), sort_keys=True), file=target)


def check():
    files = sorted((HERE / "archive").glob("*.json"))
    assert files
    for path in files:
        receipt = json.loads(path.read_text())
        kind = receipt["kind"]
        assert len(receipt["raw"]) == COUNTS[kind]
        with TemporaryDirectory() as tmp:
            for item in receipt["raw"]:
                name = item["label"]
                assert name.replace("-", "").isalnum()
                with (Path(tmp) / (name + ".json")).open("x") as f:
                    print(json.dumps(item), file=f)
            verified = GRADERS[kind](Path(tmp))
            assert verified == receipt["grade"]
            print(path.name, receipt["resources"]["sha"][:9], verified.get("passes", verified.get("passed")),
                  "/", verified["total"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", nargs=4, metavar=("KIND", "FOLDER", "LEDGER", "LABEL"))
    opts = parser.parse_args()
    if opts.pack:
        kind, observed, receipts, label = opts.pack
        if not label.replace("-", "").isalnum():
            parser.error("Run name may only include letters, numbers and hyphens")
        pack(kind, Path(observed), Path(receipts), label)
    check()
