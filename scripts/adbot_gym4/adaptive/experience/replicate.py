"""Repeat the frozen review ordering protocol on a new public development panel."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from .alignment_score import PUBLIC, load, score
from .ownership import COMPOSITION, REGISTER

MODEL = "d7bccf05299371349cd0634350cdd3ee023b209d4a39b49cdccc27d69ad71aad"


def assess(folder: Path, inputs: Path, output: Path, panel="composition"):
    model = folder / "model.json"
    if sha256(model.read_bytes()).hexdigest() != MODEL:
        raise ValueError("Invalid published parameters")
    public = {
        name: load(Path(__file__).parent / name / "data.jsonl", folder / name, digest)
        for name, digest in PUBLIC.items()
    }
    test = load(
        inputs,
        folder / panel,
        {"composition": COMPOSITION, "register": REGISTER}[panel],
    )
    score(model, test, output, public)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--panel", choices=("composition", "register"), default="composition"
    )
    args = parser.parse_args()
    assess(args.folder, args.inputs, args.output, args.panel)
