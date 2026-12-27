"""Replay the public reference procedure from clean worktrees. No live provider or external service."""

import argparse
from pathlib import Path
import subprocess
import sys

from .trial import HERE, RULES, canonical, digest, parse, source

ROOT = "scripts.adbot_gym4"
EXTRA = ROOT + ".adaptive"


def revision(path, required):
    commit = subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()
    if commit != required or subprocess.check_output(["git", "-C", path, "status", "--porcelain"]):
        raise ValueError("Expected a clean pinned reference worktree")
    return commit


def generate(base, comparator, study, folder, *, historical=True, supplemental=True):
    def run(*args):
        subprocess.run([sys.executable, *args], check=True)

    study_root = study / ROOT.replace(".", "/") / "generalisation"
    revision(study, RULES["research_only"])
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError("Use an empty directory")
    folder.mkdir(exist_ok=True, parents=True)
    for app, arm, slug, ref in [(base, "A", "base", "baseline"), (comparator, "B", "runtime", "comparator")]:
        sha = revision(app, RULES[ref])
        if historical:
            for split in ("development", "validation"):
                data = folder / f"{slug}-{split}.json"
                run("-m", ROOT, "run", "--revision", sha, "--split", split, "--out", data)
                run("-m", ROOT, "replay", data)
                run("-m", ROOT + ".audit", data, "--out", folder / f"{slug}-{split}-audit.json")
            for split in ("development", "calibration", "validation"):
                file = folder / f"{slug}-historical-{split}.json"
                run(study_root / "infer.py", app, base, split, file)
                run(study_root / "report.py", split, file, folder / f"{slug}-grade-{split}.json")
            run("-IB", study_root / "worker_probe.py", "--app", app, "--out", folder / f"{slug}-worker.json")
        if supplemental:
            run("-m", EXTRA + ".trace", "--app", app, "--out", folder / f"trace-{arm.lower()}.json")
            for split in parse((HERE / "panels.json").read_bytes()):
                run("-m", EXTRA + ".trial", "--public-local", "--arm", arm, "--revision", sha,
                    "--split", split, "--out", folder / f"{arm}-{split}.json")
            for split in ("smoke", "development"):
                run("-m", EXTRA + ".browsers", "--public-local", "--browser", "chromium",
                    "--split", split, "--revision", sha, "--out", folder / f"browser-{arm}-chromium-{split}.json")
    if historical:
        gym = folder / "base-gym.json"
        run("-m", "scripts.adbot_gym", "--base", RULES["baseline"], "--candidate", RULES["comparator"],
            "--split", "all", "--browser", "--out", gym)
        run("-m", "scripts.adbot_gym_verify", gym)


def summarize(folder):
    files = {}

    def get(name):
        data = (folder / (name + ".json")).read_bytes()
        files[name] = digest(data)
        return parse(data)

    ret = {"sources": files}
    for arm, slug, ref in (("A", "base", "baseline"), ("B", "runtime", "comparator")):
        sha = RULES[ref]
        worker = get(slug + "-worker")
        if worker["revision"] != sha:
            raise ValueError("Worker revision mismatch")
        report = dict(sha=sha, worker=worker["summary"], gym4={}, retrospective={}, public={}, browser={})
        ret[arm] = report
        for split in ("development", "validation"):
            run = get(f"{slug}-{split}")["trials"][0]
            report["gym4"][split] = {
                "primary": run["metrics"]["primary"], "environment": run["environment"],
                "audit": get(f"{slug}-{split}-audit")}
        for split in ("development", "calibration", "validation"):
            scores = get(f"{slug}-grade-{split}")
            report["retrospective"][split] = {
                k: scores[k] for k in ("gym", "semantic", "coverage", "match_precision", "match_recall", "unsupported")
            }
        for split in parse((HERE / "panels.json").read_bytes()):
            result = get(f"{arm}-{split}")
            if (result["arm"] != arm or result["build"]["revision"] != sha or
                    any(result["source"][k] != source()[k] for k in ("protocol.json", "grade.py"))):
                raise ValueError("Comparator binding changed")
            report["public"][split] = {k: v for k, v in result["summary"].items() if k != "by_domain"}
        for split in ("smoke", "development"):
            report["browser"][split] = get(f"browser-{arm}-chromium-{split}")["summary"]
    return ret


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--base", type=Path)
    p.add_argument("--comparator", type=Path)
    p.add_argument("--study", type=Path)
    p.add_argument("--collect-only", action="store_true")
    args = p.parse_args()
    root = args.folder.resolve()
    if not args.collect_only:
        if not all((args.base, args.comparator, args.study)):
            p.error("Supply --base, --comparator and --study worktrees")
        generate(args.base.resolve(), args.comparator.resolve(), args.study.resolve(), root)
    with (root / "reference.json").open("xb") as dest:
        dest.write(canonical(summarize(root)) + b"\n")
