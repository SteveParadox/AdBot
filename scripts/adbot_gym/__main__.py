"""Pair two *committed* local Git revisions on the same offline fixtures."""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import io
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from xml.etree import ElementTree

from .browser import SUITE
from .grade import grade, latency, paired, require, summarize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SPLITS = ("development", "validation", "heldout")
TIMEOUT = 60
BROWSER_TIMEOUT = 360


def dataset():
    suite = json.loads((HERE / "v1.json").read_text(encoding="utf-8"))
    cases = suite["cases"]
    require(suite["version"] == 1 and 0 < len(cases) <= 500)
    require({c["split"] for c in cases} == set(SPLITS))
    require(len({c["id"] for c in cases}) == len(cases))
    require(len({json.dumps(c["input"], sort_keys=True) for c in cases}) == len(cases))
    return cases


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def resolve(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def checkout(root, sha, *paths):
    data = git("archive", "--format=tar", sha, *paths)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        require(not any(item.islnk() or item.issym() for item in archive))
        archive.extractall(root, filter="data")


def inputs(cases):
    return json.dumps([{"kind": c["kind"], "input": c["input"]} for c in cases]).encode()


def launch(backend, worker, timeout, data=b""):
    # Never copy operator credentials, dotenv files, pytest options or proxies.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "LD_LIBRARY_PATH", "PLAYWRIGHT_BROWSERS_PATH")
           if k in os.environ}
    env.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright"))
    env.update(HOME=str(backend), TMPDIR=str(backend), ADBOT_PUBLIC_RATE_PER_MINUTE="10000")
    # Only ship the adapter. It receives no grader module, labels or case IDs.
    adapter = backend.parent / worker
    adapter.write_bytes((HERE / worker).read_bytes())
    capture = backend / "worker.log"
    started = time.monotonic()
    with capture.open("wb") as out, (backend / "stderr.log").open("wb") as err:
        with subprocess.Popen([sys.executable, "-I", "-B", str(adapter)], cwd=backend,
                              stdin=subprocess.PIPE, stdout=out, stderr=err, env=env,
                              start_new_session=True) as process:
            try:
                process.communicate(input=data, timeout=timeout)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                raise
    elapsed = max(.001, round(time.monotonic() - started, 3))
    require(capture.stat().st_size <= 4_000_000)
    return process.returncode, elapsed, capture.read_bytes()


def unique_keys(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def deterministic(sha, split, cases):
    with tempfile.TemporaryDirectory(prefix="adbotgym-") as tmp:
        checkout(tmp, sha, "backend/app")
        code, elapsed, msg = launch(Path(tmp) / "backend", "worker.py", TIMEOUT, inputs(cases))
        if code:
            raise RuntimeError(f"Worker exited {code} on {sha} {split}, no valid measurement")
        reply = json.loads(msg, object_pairs_hook=unique_keys)
        require(set(reply) == {"rows", "peak_python_bytes"} and type(reply["peak_python_bytes"]) is int)
        rows = [grade(c, r) for c, r in zip(cases, reply["rows"], strict=True)]
        return {"split": split, "elapsed_s": elapsed, "cases_per_wall_second": round(len(rows) / elapsed, 3),
                "peak_python_bytes": reply["peak_python_bytes"], "metrics": summarize(rows), "cases": rows}


def classify(test):
    if test.find("skipped") is not None:
        return "unavailable"
    if test.find("error") is not None:
        return "setup_or_teardown"
    failed = test.find("failure")
    if failed is None:
        return None
    detail = failed.get("message", "")
    if "Executable doesn" in detail or "failed to launch" in detail:
        return "environment"
    if "model_calls" in detail or "budget" in detail:
        return "resource"
    if "verification" in detail or "evidence" in detail:
        return "verification"
    return "fixture_assertion"


def integration(sha, base):
    with tempfile.TemporaryDirectory(prefix="adbotgym-") as tmp:
        checkout(tmp, sha, "backend/app")
        checkout(tmp, base, "backend/tests", "backend/testsupport", "backend/pyproject.toml")
        # Pin the local website to baseline even if the candidate changes it.
        checkout(tmp, base, "backend/app/fixture.py")
        backend = Path(tmp) / "backend"
        code, elapsed, _ = launch(backend, "browser.py", BROWSER_TIMEOUT)
        if code not in (0, 1):
            raise RuntimeError(f"Browser worker unavailable ({code}) on {sha}")
        usage = json.loads((backend / "usage.json").read_text(encoding="utf-8"))
        flows = [json.loads(line) for line in (backend / "flow.jsonl").read_text(encoding="utf-8").splitlines()]
        tests = []
        for test in ElementTree.parse(backend / "results.xml").iter("testcase"):
            name = test.attrib["name"]
            failure = classify(test)
            tests.append({"id": name, "passed": failure is None, "failure": failure,
                          "pytest_s": float(test.attrib["time"]), **usage["tasks"].get(name, {})})
        for cases in SUITE.values():
            for case, n in cases.items():
                require(sum(r["id"].split("[", 1)[0] == "test_" + case for r in tests) == n)
        require(len(tests) == sum(sum(c.values()) for c in SUITE.values()))
        require((code == 0) == all(r["failure"] in (None, "unavailable") for r in tests))
        return {"elapsed_s": elapsed, "chromium": usage["chromium"], "cases": tests,
                "simulated_worker": worker_summary(tests, flows)}


def worker_summary(tests, flows):
    variants = {"initial", "search", "navigation", "dynamic"}
    require(len(flows) == len(variants) and {r["variant"] for r in flows} == variants)
    cases = {r["id"]: r for r in tests}
    totals = {"input_tokens": 0, "output_tokens": 0, "calls": 0, "verified_within_budget": 0}
    for flow in flows:
        task = cases[f"test_evidence_driven_worker_flow[{flow['variant']}]"]
        require(flow["calls"] == task["calls"] and flow["tokens"] == task["input_tokens"] + task["output_tokens"])
        require(flow["status"] == task["status"])
        if task["passed"]:
            require(task["status"] == "completed" and task["claimed_complete"] and task["evidence"] == 1)
            totals["verified_within_budget"] += 1
        for key in ("calls", "input_tokens", "output_tokens"):
            totals[key] += task[key]
    return {**totals, "count": len(flows), "elapsed_s": latency([x["seconds"] for x in flows]),
            "tasks_per_execution_second": round(len(flows) / sum(x["seconds"] for x in flows), 3), "flows": flows}


def manifest():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [HERE / "v1.json", *sorted(HERE.glob("*.py"))]}


def summary(report):
    report.pop("proposal", None)
    comparisons = [v["comparison"] for v in report["deterministic"].values()]
    if "loopback" in report:
        comparisons.append(report["loopback"]["comparison"])
    report["passed_selected_checks"] = all(not (p["baseline_errors"] or p["candidate_failures"]) for p in comparisons)
    complete = "loopback" in report and set(report["deterministic"]) == set(SPLITS)
    gains = [item for pair in comparisons for item in pair["improvements"]]
    if complete and report["passed_selected_checks"] and gains and report["candidate"] != report["base"]:
        digest = hashlib.sha256(json.dumps(report, sort_keys=True, allow_nan=False).encode()).hexdigest()
        report["proposal"] = {"candidate": report["candidate"], "prior": report["base"], "evidence_sha256": digest,
                              "improved_cases": gains, "status": "requires_independent_review"}


def compare(base, candidate, splits, browser):
    harness = manifest()
    cases = dataset()
    suite_digest = harness["v1.json"]
    report = {
        "version": 1, "dataset_sha256": suite_digest, "harness": harness,
        "utc": datetime.now(timezone.utc).isoformat(), "base": base, "candidate": candidate,
        "platform": platform.platform(), "python": platform.python_version(),
        "packages": {p: version(p) for p in ("SQLAlchemy", "pytest", "pydantic", "playwright")},
        "configuration": {"provider": "disabled", "database": "fresh SQLite per split", "vectors": False,
                          "model_calls": 0, "tokens": 0, "billed_cost_usd": 0, "split_timeout_s": TIMEOUT,
                          "plan_steps": 20, "retrieval_limit": 3, "history_context_tokens": 600},
        "deterministic": {},
    }
    for split in splits:
        selected = [c for c in cases if c["split"] == split]
        before, after = [deterministic(sha, split, selected) for sha in (base, candidate)]
        report["deterministic"][split] = {"base": before, "candidate": after,
                                          "comparison": paired(before["cases"], after["cases"])}
    if browser:
        before, after = [integration(sha, base) for sha in (base, candidate)]
        require(before["chromium"] == after["chromium"])
        pair = paired(before["cases"], after["cases"])
        report["loopback"] = {
            "base": before, "candidate": after, "comparison": pair,
            "configuration": {"fixtures": base, "timeout_s": BROWSER_TIMEOUT, "billed_cost_usd": 0,
                              "worker": {"provider": "local fixture-model-not-live-llm", "retries": 0,
                                         "steps": 12, "tokens": 100000, "max_output_tokens": 800,
                                         "usage": "simulated serialized byte estimates"},
                              "directory": {"provider": "disabled", "steps": [3, 20], "tokens": 2000}},
        }
    require(harness == manifest())
    summary(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Baseline commit or local ref for the frozen fixtures")
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--split", choices=[*SPLITS, "all"], default="development")
    parser.add_argument("--browser", action="store_true", help="Include loopback Chromium and simulated provider tests")
    parser.add_argument("--out", required=True, type=Path, help="New JSON report path. Never overwrites.")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output path")
    splits = SPLITS if args.split == "all" else (args.split,)
    base, candidate = resolve(args.base), resolve(args.candidate)
    try:
        report = compare(base, candidate, splits, args.browser)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, ElementTree.ParseError,
            subprocess.SubprocessError) as exc:
        report = {"base": base, "candidate": candidate, "passed_selected_checks": False,
                  "status": "incomplete", "error": type(exc).__name__, "harness": manifest()}
        print(f"AdBotGym incomplete ({type(exc).__name__}). Check dependencies, fixture revisions and ports.",
              file=sys.stderr)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    if report.get("status") == "incomplete":
        return 2
    print(json.dumps({k: v["comparison"] for k, v in report["deterministic"].items()}))
    if args.browser:
        print(json.dumps(report["loopback"]["comparison"]))
    return 0 if report["passed_selected_checks"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
