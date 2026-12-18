"""Run the frozen transfer harness on additional phrases or edition labels. No grader changes."""

import argparse
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("file", type=Path)
    parser.add_argument("--grade-only", action="store_true")
    parser.add_argument("--panel", choices=("qualifier", "edition"), default="qualifier")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        destination = Path(directory)
        for name in (
            "web.json",
            "math.json",
            "collect.py",
            "plans.py",
            "transfer.py",
            "grade.py",
            "grade_transfer.py",
        ):
            copyfile(HERE / name, destination / name)
        copyfile(HERE / f"{args.panel}-inputs.json", destination / "transfer-inputs.json")
        copyfile(HERE / f"expected-{args.panel}.json", destination / "expected-transfer.json")
        if not args.grade_only:
            subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(destination / "transfer.py"),
                    args.revision,
                    str(args.file.resolve()),
                ],
                check=True,
            )
        subprocess.run(
            [sys.executable, "-IB", str(destination / "grade_transfer.py"), str(args.file.resolve())],
            check=True,
        )
