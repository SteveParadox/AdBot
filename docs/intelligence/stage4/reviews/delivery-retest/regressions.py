"""Re-run the eight related repository regression files at the supplied exact SHA."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree


FILES = [
    "test_worker_refill", "test_worker_shutdown", "test_worker_admission", "test_export_recovery",
    "test_agent_export_authority", "test_publication_authority", "test_stage4_redelivery", "test_worker_cancellation",
]


def main(revision, destination):
    root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()
    sha = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"],
                                  text=True, cwd=root).strip()
    with TemporaryDirectory(prefix="delivery-regression-") as folder:
        directory = Path(folder)
        source = subprocess.check_output(["git", "archive", "--format=tar", sha, "backend"], cwd=root)
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            if any(item.islnk() or item.issym() for item in archive):
                raise ValueError("Expected a backend without links")
            archive.extractall(directory, filter="data")
        env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(HOME=folder, TMPDIR=folder, ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled")
        report = directory / "tests.xml"
        start = time.monotonic()
        attempt = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "--tb=short", "-m", "not browser",
                                  "--junitxml", str(report), *[f"tests/{name}.py" for name in FILES]],
                                 cwd=directory / "backend", capture_output=True, env=env, timeout=900)
        elapsed = round(time.monotonic() - start, 3)
        result = {"revision": sha, "returncode": attempt.returncode, "elapsed_seconds": elapsed, "files": FILES}
        cases = {}
        for node in ElementTree.parse(report).iter("testcase"):
            name = node.get("classname") + "." + node.get("name")
            if name in cases:
                raise ValueError("Test name collision")
            cases[name] = "passed" if not list(node) else list(node)[0].tag
        result.update(cases=cases, passed=sum(v == "passed" for v in cases.values()), attempted=len(cases))
        with Path(destination).open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(sha[:12], result["passed"], "/", result["attempted"])
        if attempt.returncode:
            raise SystemExit(attempt.returncode)


if __name__ == "__main__":
    main(*sys.argv[1:])
