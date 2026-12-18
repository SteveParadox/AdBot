"""Compare a frozen local application on retired data. Replays are always non-blind."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

import package_files as package


def save(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("revision")
    p.add_argument("mode", choices=("installed", "disabled", "legacy"))
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--image", required=True)
    p.add_argument("--asset-dir", type=Path)
    args = p.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        p.error("A full Git revision is required")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", args.image):
        p.error("An immutable image ID is required")
    if (args.mode == "installed") != bool(args.asset_dir):
        p.error("Supply --asset-dir exactly when using installed mode")
    out = args.out.resolve()
    if out.is_relative_to(package.ROOT):
        p.error("Select a new output directory outside the frozen release")
    package.verify_files()
    pins = package.manifest(package.read("runner.sha256"))
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    tag = {"evaluation_status": "non-blind regression", "eligible_for_unseen_gate": False,
           "historical_panel": "reserve", "revision": args.revision, "mode": args.mode}
    save(out / "NON_BLIND_REGRESSION.json", tag)
    raw = out / "non-blind-raw"
    with package.workspace() as work:
        command = [sys.executable, "-B", "evaluate_limited.py", "reserve", args.revision, args.mode,
                   "--repo", str(args.repo.resolve()), "--out", str(raw), "--image", args.image,
                   "--worker-sha256", pins["worker_limited.py"], "--evaluator-sha256", pins["evaluate_limited.py"],
                   "--asset-dir", str(args.asset_dir.resolve() if args.asset_dir else work / "no-model")]
        result = subprocess.run(command, cwd=work, capture_output=True)
    if result.returncode:
        save(out / "FAILED.json", {**tag, "exit_code": result.returncode})
        raise SystemExit("Non-blind regression failed. No grade accepted.")
    score = (raw / "score.json").read_bytes()
    data = json.loads(score)
    package.check(data["panel_sha256"] == package.PANEL and data["revision"] == args.revision and
                  data["mode"] == args.mode, "unexpected result")
    save(out / "regression.json", {**tag, "score_sha256": package.sha(score), "summary": data["summary"]})
    print(json.dumps({**tag, "macro_f1": data["summary"]["primary_semantic_macro_f1"]["actual"]}))


if __name__ == "__main__":
    main()
