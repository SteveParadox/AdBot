"""Host entry point for the supplemental, objective-only semantic trial."""

from __future__ import annotations

import argparse
import importlib.metadata
from collections import Counter
import os
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

from .. import sandbox
from ..frozen import canonical, digest, parse
from .grade import RULES, grade, ratio

HERE = Path(__file__).resolve().parent


def load(folder, commitments):
    indices = {}
    for filename in ("inputs", "keys"):
        data = (folder / f"{filename}.jsonl").read_bytes()
        if digest(data) != commitments[filename]:
            raise ValueError("Manifest mismatch")
        lines = list(map(parse, data.splitlines()))
        records = {r["id"]: r for r in lines}
        if len(lines) != len(records) or len(lines) != commitments["count"] or not lines:
            raise ValueError("Repeated or missing cases")
        indices[filename] = records
    if indices["inputs"].keys() != indices["keys"].keys():
        raise ValueError("Unpaired annotations")
    order = sorted(indices["inputs"])
    random.Random(RULES["seed"]).shuffle(order)
    return [[indices[name][i] for i in order] for name in ("inputs", "keys")]


def project(case):
    limits = RULES["limits"]["semantic"]
    def keep(row):
        projection = {k: row[k] for k in ("subject", "source", "text", "lineage") if k in row}
        if not all(isinstance(projection.get(k), str) for k in ("subject", "source", "text")):
            raise ValueError("Unusable passage")
        return projection

    passages = list(map(keep, case["passages"]))
    if (not 0 < len(passages) <= limits["max_passages"] or len(case["objective"]) > 4000 or
            sum(len(p["text"]) for p in passages) > limits["max_text"]):
        raise ValueError("Input exceeds registered capacity")
    return {k: case[k] for k in ("entity", "objective")} | {"passages": passages}


def source():
    return {f.name: digest(f.read_bytes()) for f in (HERE / "protocol.json", HERE / "grade.py",
                                                     HERE / "subject.py", Path(__file__))}


def trial(cases, sha, arm, *, local=False):
    if arm in {"A", "B"} and sha != RULES[{"A": "baseline", "B": "comparator"}[arm]]:
        raise ValueError("Historical comparator must use the registered SHA")
    request = {"arm": arm, "cases": [project(case) for case in cases]}
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        if local:
            # Only for public checks, trusted app and host. No evaluation paths in the environment.
            app = folder / "submission"
            tree = sandbox.checkout(app, sha)
            env = {"PATH": os.defpath, "HOME": temp, "HF_HUB_OFFLINE": "1"}
            cmd = [sys.executable, "-IB", str(HERE / "subject.py"), str(app)]
            raw = subprocess.check_output(cmd, input=canonical(request), cwd=temp, env=env, timeout=600)
            build = dict(app_tree=tree, revision=sha, local=True, pydantic=importlib.metadata.version("pydantic"))
            reply = {"worker": parse(raw)}
        else:
            build = sandbox.stage(folder, sha, None)
            worker = folder / "submission" / "worker.py"
            worker.unlink()
            build["subject_sha256"] = sandbox._copy(HERE / "subject.py", worker).hex()
            reply, wall = sandbox.isolated(folder, request)
            build["wall_s"] = wall
    rows = reply["worker"].pop("rows")
    if len(rows) != len(cases) or any(type(r.get("elapsed_us")) is not int or r["elapsed_us"] < 0 for r in rows):
        raise ValueError("Incomplete measurements")
    return dict(arm=arm, source=source(), build=build, environment=reply, rows=rows)


def comparison(left, right):
    if (left.get("split") != right.get("split") or left["commitments"] != right["commitments"]
            or left["source"]["grade.py"] != right["source"]["grade.py"]
            or left["source"]["protocol.json"] != right["source"]["protocol.json"]):
        raise ValueError("Incompatible measurements")
    changes = Counter()
    by_domain = {}
    for a, b in zip(left["judged"], right["judged"], strict=True):
        if (a["id"], a["gold"], a["domain"]) != (b["id"], b["gold"], b["domain"]):
            raise ValueError("Different cases")
        change = {(True, False): "lost", (False, True): "gained", (False, False): "both_failed",
                  (True, True): "both_passed"}[a["supported"], b["supported"]]
        changes[change] += 1
        by_domain.setdefault(a["domain"], Counter())[change] += 1
    return dict(changes=changes, by_domain=by_domain, pair_accuracy=ratio(changes["both_passed"], sum(changes.values())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True)
    parser.add_argument("--manifest", type=Path, default=HERE / "panels.json")
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--arm", choices=RULES["arms"])
    parser.add_argument("--public-local", action="store_true")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    commitments = parse(args.manifest.read_bytes())[args.split]
    folder = args.folder or HERE / "public" / args.split
    cases, keys = load(folder, commitments)
    if args.replay:
        report = parse(args.replay.read_bytes())
        if (report["commitments"] != commitments or report["split"] != args.split or
                any(report["source"][name] != source()[name] for name in ("protocol.json", "grade.py"))):
            raise ValueError("Replay mismatch")
        summary, judged = grade(cases, keys, report["rows"])
        if canonical([summary, judged]) != canonical([report["summary"], report["judged"]]):
            raise ValueError("Grade changed")
    else:
        if args.public_local and (args.folder or args.manifest != HERE / "panels.json" or
                                  args.split not in ("phase1", "phase2", "phase3", "phase4", "calibration")):
            raise ValueError("Host execution is for the public commissioning population only")
        if not args.arm or not args.out or not args.revision:
            parser.error("Supply --arm, --out and --revision")
        report = trial(cases, args.revision, args.arm, local=args.public_local)
        summary, judged = grade(cases, keys, report["rows"])
        report.update(split=args.split, commitments=commitments, summary=summary, judged=judged)
        with args.out.open("xb") as out:
            out.write(canonical(report) + b"\n")
    print(args.split, report["arm"], summary["correct"], summary["macro_f1"], summary["methods"])


if __name__ == "__main__":
    main()
