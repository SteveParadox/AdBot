"""Evaluate known-domain controls separately to protect unseen-domain statistics."""
import argparse
import re
from pathlib import Path

from compose import emit, read
from grade import ROOT, attach, digest, file_bytes, grade, parse, project, require

FILES = ["PROTOCOL.md", "CONTROL_POLICY.md", "compose.py", "grade.py", "controls.py", "controls.txt",
         "controls.json", "controls.annotations.json"]


def load(pin):
    raw = file_bytes(ROOT / "controls.manifest.json")
    require(digest(raw) == pin, "manifest changed")
    files = parse(raw)
    require(set(files) == set(FILES), "input set changed")
    data = {}
    for name in FILES:
        content = file_bytes(ROOT / name)
        require(digest(content) == files[name], "input changed")
        if name.endswith(".json"):
            data[name] = parse(content)
    return data["controls.json"], data["controls.annotations.json"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "project", "score"))
    parser.add_argument("pin", nargs="?")
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--candidate")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        path = ROOT / "controls.manifest.json"
        emit(path, {name: digest(file_bytes(ROOT / name)) for name in FILES})
        pin = digest(file_bytes(path))
        require(read("controls") == load(pin), "fixture differs")
        print("controls", pin)
        return
    rows, annotations = load(args.pin)
    if args.mode == "project":
        result = project(rows)
    else:
        require(args.predictions and re.fullmatch(r"[a-f0-9]{40}", args.candidate or ""), "invalid run")
        raw = file_bytes(args.predictions)
        observed = attach(rows, annotations, parse(raw))
        controls = [r for r in observed if r["stratum"] == "generic_control"]
        result = {
            "panel": "controls", "manifest_sha256": args.pin, "revision": args.candidate,
            "predictions_sha256": digest(raw), **grade(observed),
            "designated_negative_predictions": {
                label: sum(r["prediction"] == label for r in controls) for label in ("match", "nonmatch", "unknown")
            },
        }
    emit(args.out, result)


if __name__ == "__main__":
    main()
