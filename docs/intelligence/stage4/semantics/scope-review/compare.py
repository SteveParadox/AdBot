"""Report changed decisions, not just changes in total counts."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return {row["id"]: row["prediction"] for row in json.loads(path.read_text())["results"]}


def comparison(panel, mode):
    with (HERE / f"{panel}.tsv").open() as source:
        labels = {row["id"]: row["expected"] for row in csv.DictReader(source, delimiter="\t")}
    if panel == "supplement":
        old = HERE / "v19" / f"{panel}-{mode}-scope18-replay.json"
    else:
        prefix = "" if panel == "panel" else "followup-"
        old = HERE / f"{prefix}{mode}-scope18.json"
    a = read(old)
    b = read(HERE / "v19" / f"{panel}-{mode}-union40c.json")
    assert a.keys() == b.keys() == labels.keys()
    return {
        "gained": [k for k, v in labels.items() if a[k] != v == b[k]],
        "lost": [k for k, v in labels.items() if a[k] == v != b[k]],
        "other_changes": [k for k, v in labels.items() if a[k] != b[k] and v not in (a[k], b[k])],
    }


if __name__ == "__main__":
    for name in ("panel", "followup", "supplement"):
        for setting in ("disabled", "installed"):
            print(name, setting, comparison(name, setting))
