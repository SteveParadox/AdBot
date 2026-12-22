"""Deterministic-only attribution. No provider, model or asset initialization."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "calibration-v4"))
import transfer  # noqa: E402

LONG = {
    "development.annotations.json": "0ba3911759d0e9b5a71f1b3a24639d1e1878f1535b87d366ccd99c958c5c9b37",
    "development.json": "fc01a7f3aea55f115a61b222c3bf9a6f04e34539a09bb69a2469ec0d641f602a",
}


def read(directory, name):
    raw = (directory / name).read_bytes()
    if sha256(raw).hexdigest() != LONG[name]:
        raise ValueError(f"Changed observations in {name}")
    return json.loads(raw)


def released_inputs(directory):
    labels = read(directory, "development.annotations.json")
    for row in read(directory, "development.json"):
        item = {k: row[k] for k in transfer.panels.FIELDS if k in row}
        yield "long", item, {**labels[row["id"]], "truth": row["truth"]}
    for panel in transfer.ALL:
        for row, label in transfer.cases(panel, transfer.NEWDEV):
            yield panel, row, label


def outcomes(directory):
    from app.agent.membership import Review, prepare
    from app.agent.membership_signals import read, retracted, _CLAUSES, _ATTRIBUTED, _terms
    from app.agent.qualifiers import qualified_text

    seen = set()
    for panel, row, label in released_inputs(directory):
        if row["operation"] != "semantic":
            continue
        key = row["id"]
        assert key not in seen and "truth" not in row
        seen.add(key)
        prepared = prepare(row)
        if isinstance(prepared, Review):
            method = "exclusion_review" if prepared.exclusion_only else "review"
        else:
            method = prepared["method"]
        subject, text = row["subject"].casefold(), row.get("description", "")
        reading = read(row, subject)
        parts = _CLAUSES.split(text.casefold(), maxsplit=1)
        flags = {
            "field": qualified_text(text, subject, name=row.get("name", "")) is None,
            "retracted": retracted(text),
            "read_conflict": reading.conflict,
            "secondary": reading.secondary,
            "needs_detail": reading.needs_detail,
            "repeated": len(parts) == 2 and _terms(parts[0]) & _terms(parts[1]),
            "attributed": len(parts) == 2 and _ATTRIBUTED.search(parts[1]),
        }
        yield {
            "id": key, "panel": panel, "truth": label["truth"], "method": method,
            "prediction": "deferred" if isinstance(prepared, Review) else prepared["prediction"],
            "cues": sorted(k for k, value in flags.items() if value),
        }


def summarize(rows):
    methods = sorted({r["method"] for r in rows})
    errors = [r for r in rows if r["method"] == "conflict" and r["truth"] != "unknown"]
    return {
        "total": len(rows),
        "method": {name: Counter(r["truth"] for r in rows if r["method"] == name) for name in methods},
        "conflict_on_decidable": len(errors),
        "cooccurring_cues": Counter(k for r in errors for k in r["cues"]),
        "fixed_correct": sum(r["prediction"] == r["truth"] for r in rows),
        "fixed_incorrect": sum(r["prediction"] not in {"deferred", r["truth"]} for r in rows),
        "deferred": sum(r["prediction"] == "deferred" for r in rows),
    }


def examine(backend, directory):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership

    assert Path(membership.__file__).resolve().parents[2] == backend.resolve()
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "app"], cwd=backend, check=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=backend).strip()
    rows = list(outcomes(directory))
    assert len(rows) == 1783
    return {
        "revision": revision,
        "long": summarize([r for r in rows if r["panel"] == "long"]),
        "prior": summarize([r for r in rows if r["panel"] != "long"]),
        "rows": rows,
    }


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--long", type=Path, default=HERE.parent / "released-longcatalog")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    observations = examine(args.backend, args.long)
    with args.out.open("x") as stream:
        for item in observations.pop("rows"):
            print(json.dumps(item, separators=(",", ":")), file=stream)
    print(json.dumps(observations, indent=2))
