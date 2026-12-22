"""Run the fixed comparison from a repository worktree with local dependencies."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from cases import project

HERE = Path(__file__).resolve().parent
EXPECTED = ["aa143b84577841f609fc9bffc540724dc2fa895b65517376a9ccfb53dcfb6eb3",
            "e63794c6c97bcc4007d1befba734137314ccafebbfe2d7c76678e479143db190"]
ADAPTER = HERE / "adapter.py"


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def git(*args):
    return subprocess.check_output(["git", *args])


def unpack(rev, directory):
    source = git("archive", rev + ":backend", "app", "tests", "pyproject.toml")
    subprocess.run(["tar", "-xf", "-", "-C", directory], input=source, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("out", type=Path)
    parser.add_argument("--regression", action="store_true")
    args = parser.parse_args()
    start = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rev = git("rev-parse", "--verify", args.revision + "^{commit}").decode().strip()
    requests, answers = project()
    assert [sha256(encoded(x)).hexdigest() for x in (requests, answers)] == EXPECTED
    assert not args.out.exists()
    assert len(os.sched_getaffinity(0)) == 1 and os.nice(0) >= 13
    with TemporaryDirectory(prefix="projection-") as directory:
        base = Path(directory)
        unpack(rev, base)
        (base / "requests.json").write_bytes(encoded(requests))
        (base / "tests/test_projection_adapter.py").write_bytes(ADAPTER.read_bytes())
        runtime = {k: os.environ[k] for k in (
            "PATH", "LANG", "HOME", "PLAYWRIGHT_BROWSERS_PATH", "LD_LIBRARY_PATH",
            "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
        ) if k in os.environ}
        runtime.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", ADBOT_AI_PROVIDER="disabled",
                       ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled",
                       TMPDIR=str(base))
        suite = ["tests/test_projection_adapter.py"]
        if args.regression:
            suite = ["tests/test_qualification_report.py", "tests/test_qualification_browser.py",
                     "tests/test_output_requirements.py", "tests/test_cardinality.py"]
        driver = ("import os,sys;sys.path.insert(0,os.getcwd());import pytest;"
                  "raise SystemExit(pytest.main(sys.argv[1:]))")
        command = [sys.executable, "-IB", "-c", driver, "-p", "no:cacheprovider", "-p", "pytest_asyncio.plugin",
                   "--tb=no", "--show-capture=no", "-q", *suite]
        timer = time.monotonic()
        test = subprocess.Popen(command, cwd=base, env=runtime, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True)
        with args.out.open("x") as log:
            def write(kind, data):
                print(json.dumps({kind: data}, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
                      file=log, flush=True)

            write("start", {"rev": rev, "app": git("rev-parse", rev + ":backend/app").decode().strip(),
                            "suite": suite, "utc": start, "inputs": EXPECTED[0],
                            "adapter": sha256(ADAPTER.read_bytes()).hexdigest(),
                            "affinity": sorted(os.sched_getaffinity(0)), "nice": os.nice(0)})
            emitted = 0
            raw = base / "raw.jsonl"

            def read_records():
                nonlocal emitted
                if raw.exists():
                    for line in raw.read_text().splitlines(keepends=True)[emitted:]:
                        if line.endswith("\n"):
                            write("trial", json.loads(line))
                            emitted += 1

            while True:
                try:
                    terminal, _ = test.communicate(timeout=3)
                    break
                except subprocess.TimeoutExpired:
                    read_records()
            read_records()
            elapsed = time.monotonic() - timer
            counters = resource.getrusage(resource.RUSAGE_CHILDREN)
            summary = re.findall(r"\d+ (?:passed|failed|errors?|skipped|warnings?|deselected)\b", terminal)
            errors = [x[:160] for x in terminal.splitlines()
                      if re.fullmatch(r"(?:ERROR|FAILED) tests/test_\w+\.py::test_\w+(?:\[[wn]\d+\])?", x)]
            write("exit", {"code": test.returncode, "elapsed_s": round(elapsed, 3), "summary": summary,
                           "errors": errors, "records": emitted, "user_s": counters.ru_utime,
                           "system_s": counters.ru_stime, "peak_rss_kib": counters.ru_maxrss})
            print(rev, summary, errors[:4], test.returncode, emitted)
            if test.returncode or emitted != (0 if args.regression else len(requests)):
                # Show only exception classes and locations. Application logs stay out of receipts.
                print(sorted(set(re.findall(r"\b\w+(?:Error|Exception)\b", terminal)))[:10])
                raise SystemExit(1)


if __name__ == "__main__":
    main()
