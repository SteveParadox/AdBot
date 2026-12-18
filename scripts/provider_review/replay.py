"""Run or check the frozen model admission review with no provider connections."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile


PROBE = Path(__file__).resolve().with_name("probe.py")
PORTABLE_SHA = "6c33ce716ad588d882fd21c4f32a8c2994acc39a17fe75986a8f1e131400b337"
ORIGINAL_SHA = "409fd89ee46a2476a14909f74dc97a66358e8cf952a06c366d582f83f1a33359"
REVISIONS = {
    "main": "ff02191853056399a96a5e8b033ed2bd6a4c2821",
    "before": "18d23d9b786c69de1093ca932056ae10d40c5a8d",
    "after": "287d73dbae35a94ea5698c1322f99bb0241586c9",
}
TRIALS = (1, 2, 3)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def run(out, candidate):
    root = PROBE.parents[2]
    refs = dict(REVISIONS)
    if candidate:
        refs["after"] = subprocess.check_output([
            "git", "rev-parse", "--verify", "--end-of-options", candidate + "^{commit}",
        ], cwd=root, text=True).strip()
    out.mkdir(parents=True)
    environment = {"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8",
                   "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    write_json(out / "manifest.json", {
        "revisions": refs, "original_sha256": ORIGINAL_SHA, "portable_sha256": PORTABLE_SHA,
        "python": sys.version.split()[0], "sqlite": sqlite3.sqlite_version,
        **{pkg: version(pkg) for pkg in ("httpx", "pydantic", "sqlalchemy")},
    })
    cpu = str(min(os.sched_getaffinity(0)))
    with tempfile.TemporaryDirectory(prefix="provider-review-") as temp:
        for name, commit in refs.items():
            archive = subprocess.check_output(
                ["git", "archive", "--format=tar", commit, "backend/app"], cwd=root,
            )
            with tarfile.open(fileobj=BytesIO(archive)) as contents:
                contents.extractall(Path(temp) / name, filter="data")
        for trial in TRIALS:
            for name in (list(refs) if trial % 2 else reversed(refs)):
                print(f"Running {name} trial {trial}", flush=True)
                with (out / f"{name}-{trial}.jsonl").open("xb") as output:
                    subprocess.run(
                        ["taskset", "-c", cpu, sys.executable, "-I", "-B", str(PROBE), name],
                        cwd=Path(temp) / name / "backend", env=environment, stdout=output, check=True,
                    )


def totals(rows):
    wire = [request for row in rows for request in row["wire"]]
    return {
        "grades": dict(Counter(row["grade"] for row in rows)),
        "failed_by_severity": dict(Counter(row["severity_if_failed"] for row in rows if row["grade"] == "fail")),
        "mock_requests": len(wire),
        "body_bytes": sum(request["size"] for request in wire),
    }


def summary(out):
    manifest = json.loads((out / "manifest.json").read_bytes())
    if manifest["original_sha256"] != ORIGINAL_SHA or manifest["portable_sha256"] != PORTABLE_SHA:
        raise ValueError("Review manifest does not match the frozen probe")
    first, digests, criteria = {}, {}, None
    for name in REVISIONS:
        for trial in TRIALS:
            path = out / f"{name}-{trial}.jsonl"
            content = path.read_bytes()
            digests[path.name] = sha256(content).hexdigest()
            rows = [json.loads(line) for line in content.splitlines()]
            if (len(rows) != 93 or len({r["case"] for r in rows}) != len(rows)
                    or any(r["snapshot"] != name or r["grade"] not in {"pass", "fail", "unsupported"} for r in rows)):
                raise ValueError(f"Incomplete or invalid run in {path.name}")
            labels = [(r["case"], r["criterion"], r["group"], r["severity_if_failed"]) for r in rows]
            if criteria is None:
                criteria = labels
            if labels != criteria:
                raise ValueError(f"Different cases or criteria in {path.name}")
            reference = first.setdefault(name, rows)
            for a, b in zip(reference, rows, strict=True):
                if a["grade"] != b["grade"] or a["wire"] != b["wire"]:
                    raise ValueError(f"Unstable outcome or wire trace for {a['case']} in {path.name}")
    common = set.intersection(*({r["case"] for r in rows if r["grade"] != "unsupported"} for rows in first.values()))
    return {
        "distinct_cases": len(criteria), "trials": len(TRIALS), "shared_cases": len(common),
        "raw_sha256": digests,
        "per_trial": {name: totals(rows) for name, rows in first.items()},
        "shared_per_trial": {name: totals([r for r in rows if r["case"] in common]) for name, rows in first.items()},
        "grades_by_group": {
            group: {name: dict(Counter(r["grade"] for r in rows if r["group"] == group))
                    for name, rows in first.items()}
            for group in sorted({label[2] for label in criteria})
        },
        "transitions": {
            label[0]: {name: rows[i]["grade"] for name, rows in first.items()}
            for i, label in enumerate(criteria)
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New result directory or existing one with --check")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Validate existing data without executing an application")
    group.add_argument("--candidate", help="Evaluate another local commit while retaining both baselines")
    args = parser.parse_args()
    if sha256(PROBE.read_bytes()).hexdigest() != PORTABLE_SHA:
        raise ValueError("The portable review harness changed")
    if not args.check:
        run(args.directory, args.candidate)
    report = summary(args.directory)
    path = args.directory / "summary.json"
    if args.check:
        if json.loads(path.read_bytes()) != report:
            raise ValueError("Stored summary differs from the raw observations")
    else:
        write_json(path, report)
    print(json.dumps(report["per_trial"], sort_keys=True))
    return int(report["per_trial"]["after"]["grades"] != {"pass": report["distinct_cases"]})


if __name__ == "__main__":
    sys.exit(main())
