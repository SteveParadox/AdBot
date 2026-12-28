"""Reproduce the public role-ranking fit, scoring, order and admission checks."""

from argparse import ArgumentParser
import gzip
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from .alignment_score import load, PUBLIC, BLIND, fit, score
from .replicate import MODEL, assess


def expect_invalid(check):
    try:
        check()
    except ValueError:
        return
    raise AssertionError("A changed measurement was accepted")


def reproduce(archive, root):
    base = Path(__file__).parent
    for name in (*PUBLIC, "challenge", "composition", "register"):
        panel = root / name
        panel.mkdir()
        for mode in ("syntax", "nli"):
            data = gzip.decompress((archive / name / (mode + ".json.gz")).read_bytes())
            (panel / (mode + ".json")).write_bytes(data)
    all_panels = {
        name: load(base / name / "data.jsonl", root / name, key)
        for name, key in PUBLIC.items()
    }
    model = root / "model.json"
    fit(all_panels, model)
    if sha256((archive / "model.json").read_bytes()).hexdigest() != MODEL:
        raise ValueError("Invalid archive predictor")
    if sha256(model.read_bytes()).hexdigest() != MODEL:
        raise ValueError("Changed fit, compare system libraries and pinned versions")
    score(model, all_panels["unfamiliar"], root / "validation.json", all_panels)
    test = base / "challenge" / "data.jsonl"
    independent = load(test, root / "challenge", BLIND)
    score(model, independent, root / "blind.json", all_panels)
    later = base / "composition" / "data.jsonl"
    assess(root, later, root / "repeat.json")
    assess(root, base / "register" / "data.jsonl", root / "final.json", "register")
    for f in ("validation.json", "blind.json", "repeat.json", "final.json"):
        if (root / f).read_bytes() != (archive / f).read_bytes():
            raise AssertionError("Metrics or assignments changed")
    # These are public controls. Refuse a swapped partition, a changed fit,
    # reordered evidence, a different feature extractor and missing results.
    expect_invalid(lambda: load(later, root / "composition", BLIND))
    model.write_bytes(model.read_bytes() + b" ")
    expect_invalid(lambda: assess(root, later, root / "repeat.json"))
    data = root / "challenge" / "syntax.json"
    original = json.loads(data.read_text())
    for mutation in (
        {"results": list(reversed(original["results"]))},
        {"results": original["results"][:-1]},
        {"code": "0" * 64},
    ):
        data.write_text(json.dumps(original | mutation))
        expect_invalid(lambda: load(test, root / "challenge", BLIND))
    print("Verified original fit, four reports and five rejection controls")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory() as work:
        reproduce(args.archive, Path(work))
