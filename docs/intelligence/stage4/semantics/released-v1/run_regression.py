"""Rerun a retired catalog as a non-blind regression. This never certifies unseen generalization."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

LOCK = "9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0"
ROOT = Path(__file__).resolve().parent
STATUS = "non-blind regression"
SPLITS = {"calibration": "development", "primary": "blind", "companion": "controls"}


def verify():
    manifest = (ROOT / "runner.sha256").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != LOCK:
        raise ValueError("Changed runner manifest")
    pins = {}
    for line in manifest.decode().splitlines():
        fingerprint, name = line.split()
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != fingerprint:
            raise ValueError("Changed evaluation dependency")
        pins[name] = fingerprint
    return pins


def exclusive(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=SPLITS)
    p.add_argument("revision")
    p.add_argument("mode", choices=("installed", "disabled", "legacy"))
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--image", required=True)
    p.add_argument("--asset-dir", type=Path)
    args = p.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        p.error("Full SHA required")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", args.image):
        p.error("Immutable image ID required")
    if (args.mode == "installed") != (args.asset_dir is not None):
        p.error("Supply --asset-dir only for installed mode")
    pins = verify()
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    tag = {
        "evaluation_status": STATUS, "eligible_for_unseen_gate": False, "panel": args.panel,
        "historical_filename": SPLITS[args.panel], "revision": args.revision, "mode": args.mode,
    }
    exclusive(output / "NON_BLIND_REGRESSION.json", tag)
    print(f"Starting {STATUS} on {args.panel}. Ineligible for the unseen gate.", flush=True)
    raw = output / "non-blind-raw"
    command = [
        sys.executable, "-B", str(ROOT / "evaluate_limited.py"), SPLITS[args.panel],
        args.revision, args.mode, "--repo", str(args.repo.resolve()), "--out", str(raw),
        "--image", args.image, "--worker-sha256", pins["worker_limited.py"],
        "--evaluator-sha256", pins["evaluate_limited.py"],
    ]
    if args.asset_dir:
        command += ["--asset-dir", str(args.asset_dir.resolve())]
    run = subprocess.run(command, capture_output=True)
    if run.returncode:
        exclusive(output / "FAILED.json", {**tag, "exit_code": run.returncode})
        raise SystemExit("Non-blind regression failed. No score accepted.")
    score = (raw / "score.json").read_bytes()
    data = json.loads(score)
    summary = {
        **tag, "score_sha256": hashlib.sha256(score).hexdigest(),
        "recorded_panel_sha256": data["panel_sha256"], "summary": data["summary"],
    }
    exclusive(output / "regression.json", summary)
    print(json.dumps({**tag, "macro_f1": data["summary"]["primary_semantic_macro_f1"]["actual"]}))


if __name__ == "__main__":
    main()
