"""Replay the public solver diagnostic against any committed application archive."""

import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from math import ceil, sqrt
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
PANEL = HERE / "questions-v1.json"
REPEATS = 3
WORKER = """
import json, os, resource, secrets, sys, time
from pathlib import Path

os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_DATABASE_URL="sqlite:///:memory:")
sys.path.insert(0, str(Path.cwd() / 'backend'))
from app.cognition.solver import solve
from app.research.contracts import Question, route
from app.research import memory

queries = json.load(sys.stdin)
data = []
start = time.process_time()
for trial in queries:
    measured = []
    for text in trial:
        before = time.perf_counter_ns()
        decision = route(Question(question=text), [])[1]
        result = solve(text)
        measured.append([decision.value, result, time.perf_counter_ns() - before])
    data.append(measured)
print(json.dumps(dict(rows=data, cpu_s=round(time.process_time()-start, 6),
                      peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
"""


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE.parents[3])


def wilson(n, total):
    if not total:
        return None
    z, p = 1.96, n / total
    center = (p + z ** 2 / (2 * total)) / (1 + z ** 2 / total)
    width = z * sqrt(p * (1 - p) / total + z ** 2 / (4 * total ** 2)) / (1 + z ** 2 / total)
    return [round(max(0, center - width), 4), round(min(1, center + width), 4)]


def status(expected):
    return "abstain" if expected is None else "computed" if isinstance(expected, str) else expected["status"]


def grade(expected, decision, response):
    if expected is None:
        return response is None
    if decision != "direct" or not isinstance(response, dict) or not response.get("answer"):
        return False
    if response.get("status") != status(expected):
        return False
    return not isinstance(expected, str) or expected == response["answer"]


def summarize(rows):
    n = len(rows)
    passed = sum(row["passed"] for row in rows)
    positives = [r for r in rows if r["prediction"] == "computed"]
    wrong = sum(not r["passed"] for r in positives)
    times = sorted(r["ns"] / 1e6 for r in rows)
    return {"attempts": n, "passed": passed, "pass_wilson95": wilson(passed, n),
            "computed": len(positives), "false_successes": wrong,
            "error_given_computed_wilson95": wilson(wrong, len(positives)),
            "median_ms": round(median(times), 6), "p95_ms": round(times[ceil(.95*n)-1], 6)}


def run(revision):
    archive = git("archive", "--format=tar", revision, "backend/app")
    panel = json.loads(PANEL.read_bytes())["cases"]
    cases = [(domain, text, answer) for domain, entries in panel.items() for text, answer in entries]
    if len(cases) != len({text for _, text, _ in cases}):
        raise ValueError("Duplicate input")
    offered = [text for _, text, _ in cases]
    with TemporaryDirectory() as folder:
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            if any(item.islnk() or item.issym() for item in files):
                raise ValueError("Links are not permitted in the application archive")
            files.extractall(folder, filter="data")
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", WORKER], cwd=folder, check=True, capture_output=True,
            input=json.dumps([offered] * REPEATS).encode(), timeout=60,
            env={"HOME": folder, "TMPDIR": folder, "PATH": os.defpath, "ADBOT_AI_PROVIDER": "disabled"},
        )
        result = json.loads(child.stdout)
    rows = []
    for trial, cases_run in enumerate(result.pop("rows"), 1):
        for (domain, text, expected), (decision, response, ns) in zip(cases, cases_run, strict=True):
            rows.append({"trial": trial, "domain": domain, "question": text, "expected": expected, "route": decision,
                         "prediction": response["status"] if response else "abstain", "result": response,
                         "passed": grade(expected, decision, response), "ns": ns})
    if len(rows) != len(cases) * REPEATS:
        raise ValueError("Incomplete run")
    primary = rows[:len(cases)]
    result.update(revision=revision, panel_sha256=sha256(PANEL.read_bytes()).hexdigest(),
                  evaluator_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), python=platform.python_version(),
                  trials=REPEATS, unique_questions=len(cases), oracle_counts=Counter(status(x) for _, _, x in cases),
                  first_trial=summarize(primary), pooled=summarize(rows),
                  domains={domain: summarize([row for row in primary if row["domain"] == domain]) for domain in panel},
                  strata={label: summarize([row for row in primary if status(row["expected"]) == label])
                          for label in ("computed", "unresolved", "abstain")}, attempts=rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    revision = git("rev-parse", "--verify", "--end-of-options", args.sha + "^{commit}").decode().strip()
    result = run(revision)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "attempts"}, indent=2))
