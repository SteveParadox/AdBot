"""Supplemental local workflow trials. Keep the host's answer file outside the worker."""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import os

from .trial import HERE, RULES, load
from .browser_grade import score, summarize
from .. import sandbox
from ..frozen import canonical, digest, parse

HORIZON = HERE.parent / "horizon_assessment"
PROTOCOL = HERE / "workflows.json"
BRIDGE = {
    "worker.py": HERE / "browser_worker.py",
    "browser_app.py": HERE / "browser_app.py",
    "lab.py": HERE / "lab.py",
    "environment.py": HORIZON / "worker.py",
    "simulation.py": HORIZON / "simulation.py",
    "supervisor.py": HORIZON / "monitor.py",
    "bounded_supervisor.py": HERE.parent / "supervisor.py",
}


def project(case, key, browser, enabled):
    if len({p["path"] for p in case["pages"]}) != len(case["pages"]):
        raise ValueError("Nonunique paths")
    return dict(start=case["start"], pages=[dict(path=p["path"], html=p["html"]) for p in case["pages"]],
                objective=case["objective"], interrupt_after=key["interrupt_after"],
                limits=RULES["limits"]["long_horizon" if key["long"] else "browser"],
                browser=browser, enabled=enabled)


def launch(folder, sha, local):
    root = folder / "submission"
    if local:
        build = {"app_tree": sandbox.checkout(root, sha), "revision": sha, "local": True}
    else:
        build = sandbox.stage(folder, sha, None)
        for name in sandbox.WORKER:
            (root / name).unlink()
    files = {name: sandbox._copy(path, root / name).hex() for name, path in BRIDGE.items()}
    build["worker"] = digest(canonical(files))
    build["grader"] = digest((HERE / "browser_grade.py").read_bytes())
    build["protocol"] = digest((HERE / "protocol.json").read_bytes())
    return build


def run_batch(folder, requests, local):
    if not local:
        answer, seconds = sandbox.isolated(folder, requests)
        return answer["worker"], dict(answer["supervisor"], wall_s=seconds)
    env = {k: v for k, v in os.environ.items() if k in {
        "PATH", "PLAYWRIGHT_BROWSERS_PATH", "LD_LIBRARY_PATH", "XDG_DATA_DIRS",
        "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS", "LANG"}}
    env["HOME"] = str(folder)
    output = subprocess.check_output([sys.executable, "-IB", str(folder / "submission" / "worker.py")],
                                     input=canonical(requests), cwd=folder, env=env, timeout=600)
    return parse(output), {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True)
    parser.add_argument("--browser", choices=["chromium", "firefox", "webkit"], required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--manifest", type=Path, default=PROTOCOL)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--adaptive", action="store_true")
    parser.add_argument("--public-local", action="store_true")
    parser.add_argument("--batch", type=int, default=10)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.public_local and (args.folder or args.manifest != PROTOCOL or args.split not in ("smoke","development")):
        raise ValueError("Only public commissioning data allowed in host mode")
    if not 1 <= args.batch <= 40:
        raise ValueError("Invalid batch size")
    meta = parse(args.manifest.read_bytes())[args.split]
    cases, keys = load(args.folder or HERE / "workflows" / args.split, meta)
    schedule = [project(case, key, args.browser, args.adaptive) for case, key in zip(cases, keys, strict=True)]
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        build = launch(folder, args.revision, args.public_local)
        binding = dict(build=build, commitment=meta, inputs=digest(canonical(schedule)), engine=args.browser,
                       enabled=args.adaptive, split=args.split)
        report = dict(binding=binding, raw=[], batches=[])
        if args.resume and args.out.exists():
            report = parse(args.out.read_bytes())
            if report["binding"] != binding:
                raise ValueError("Incompatible checkpoint")
        elif args.out.exists():
            raise FileExistsError(args.out)
        for start in range(len(report["raw"]), len(cases), args.batch):
            batch = schedule[start:start+args.batch]
            raw, counters = run_batch(folder, batch, args.public_local)
            if len(raw) != len(batch):
                raise ValueError("Missing worker responses")
            report["raw"].extend(raw)
            report["batches"].append(counters)
            report["scores"] = [score(schedule[i], keys[i], entry) for i, entry in enumerate(report["raw"])]
            report["summary"] = summarize(report["scores"])
            tmp = args.out.with_suffix(".pending")
            tmp.write_bytes(canonical(report) + b"\n")
            tmp.replace(args.out)
            print(len(report["scores"]), report["summary"]["exact"], flush=True)


if __name__ == "__main__":
    main()
