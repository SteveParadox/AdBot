"""Run the same isolated delivery probes against a trusted, committed backend tree."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=HERE, text=True).strip())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def run(revision, suite):
    sha = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    app = git("rev-parse", sha + ":backend/app").decode().strip()
    tree = git("archive", "--format=tar", sha, "backend")
    code = (HERE / (suite + ".py")).read_bytes()
    with TemporaryDirectory(prefix="delivery-review-") as folder:
        root = Path(folder)
        with tarfile.open(fileobj=io.BytesIO(tree)) as files:
            if any(item.islnk() or item.issym() for item in files):
                raise ValueError("Links not permitted in the backend archive")
            files.extractall(folder, filter="data")
        path = root / "backend" / "tests" / "test_delivery_retest.py"
        if path.exists():
            raise ValueError("Test filename in use")
        path.write_bytes(code)
        if suite != "delivery":
            path.with_name("audit_helpers.py").write_bytes((HERE / "delivery.py").read_bytes())
        raw = root / "observations.jsonl"
        receipt = root / "out.xml"
        env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(HOME=str(root), TMPDIR=str(root), REVIEW_RECEIPTS=str(raw),
                   PYTHONHASHSEED="41", ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled")
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.monotonic()
        process = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "--tb=short",
                                  "-p", "no:cacheprovider", "--junitxml", str(receipt), str(path)],
                                 env=env, cwd=root / "backend", capture_output=True, timeout=900)
        elapsed = round(time.monotonic() - start, 3)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        if not receipt.exists():
            raise ValueError(f"Test runner failed with exit {process.returncode}")
        entries = [json.loads(line) for line in raw.read_text().splitlines()] if raw.exists() else []
        values = {entry.pop("case"): entry for entry in entries}
        if len(values) != len(entries):
            raise ValueError("Duplicate case")
        cases = {}
        for test in ElementTree.parse(receipt).iter("testcase"):
            name = test.get("name")
            state = "passed" if not list(test) else list(test)[0].tag
            case = values.pop(name, None)
            if not case:
                state = "unmeasured"
            if state == "unmeasured":
                # Emit locations and exception types only. No credentials or task data.
                lines = (test[0].text or "").splitlines() if list(test) else []
                for line in lines:
                    if line.startswith("tests/test_delivery_retest.py:"):
                        print("setup failure", name, line.split(":")[1], flush=True)
                        break
            cases[name] = {"status": state, "seconds": float(test.get("time")), **(case or {})}
        assert not values
        return {
            "revision": sha, "application_tree": app, "harness_sha256": hashlib.sha256(code).hexdigest(),
            "helpers_sha256": hashlib.sha256((HERE / "delivery.py").read_bytes()).hexdigest(),
            "python": sys.version.split()[0], "returncode": process.returncode,
            "elapsed_seconds": elapsed,
            "child_cpu_seconds": round(after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, 3),
            "child_peak_rss_kib": after.ru_maxrss, "cases": cases,
            "passed": sum(c["status"] == "passed" for c in cases.values()), "attempted": len(cases),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    parser.add_argument("--suite", choices=("delivery", "coordination", "handoff", "retention", "review_cycle"), default="delivery")
    args = parser.parse_args()
    result = run(args.revision, args.suite)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(result["revision"][:12], result["passed"], "/", result["attempted"])
    for name, case in result["cases"].items():
        if case["status"] != "passed":
            print(name, case["status"])
