"""Reproduce the historical arithmetic and verify raw I/O. No model, checkout or network required."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

import package_files as package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-sha256", help="digest from the independently recorded release")
    parser.add_argument("--tests", action="store_true", help="also run offline self-tests on Linux")
    args = parser.parse_args()
    locked = package.verify_files(args.manifest_sha256)
    with package.workspace() as work:
        for name in locked:
            if name.startswith("results/") or name in {"metadata.json", "SUMMARY.md"}:
                dest = work / Path(name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(package.read(name))
        subprocess.run([sys.executable, "-B", "verify_artifacts.py"], cwd=work, check=True)
        if args.tests:
            subprocess.run([sys.executable, "-B", "-m", "unittest", "-q",
                            "test_runner", "test_first_audit", "published_tests"], cwd=work, check=True)
            subprocess.run([sys.executable, "-B", "-m", "unittest", "-q", "test_rerun"],
                           cwd=package.ROOT, check=True)
    print(f"Verified {len(locked)} release files. No inference was run.")


if __name__ == "__main__":
    main()
