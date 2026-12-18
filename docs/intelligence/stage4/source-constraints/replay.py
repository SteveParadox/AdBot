"""Run the same local browser controls against one git snapshot. No provider."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET


def replay(revision, controls):
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"], text=True,
    ).strip()
    with tempfile.TemporaryDirectory(prefix="document-replay-") as root:
        backend = Path(root, "backend")
        with tempfile.TemporaryFile() as buf:
            subprocess.run(["git", "archive", commit, "backend/app", "backend/pyproject.toml",
                            "backend/tests/conftest.py", "backend/tests/adaptive_probe.py",
                            "backend/tests/field_transfer_probe.py"], check=True, stdout=buf)
            buf.seek(0)
            with tarfile.open(fileobj=buf) as files:
                files.extractall(root, filter="data")
        path = "tests/test_source_constraints.py"
        (backend / path).write_bytes(controls)
        env = {key: value for key, value in os.environ.items() if not key.startswith(("ADBOT_", "PYTEST_"))}
        report = backend / "raw.xml"
        completed = subprocess.run([
            sys.executable, "-B", "-m", "pytest", "-q", "--tb=no", "--disable-warnings",
            "-o", "junit_family=legacy", "--junitxml", str(report),
            path + "::test_named_source_binds_verification",
        ], cwd=backend, env=env, stdout=subprocess.DEVNULL)
        if completed.returncode not in (0, 1):
            raise RuntimeError("The control worker did not run")
        rows = []
        for case in ET.parse(report).iter("testcase"):
            reading = case.find("./properties/property[@name='worker']")
            if reading is None or case.find("error") is not None or case.find("skipped") is not None:
                raise RuntimeError("Missing or incomplete worker observation")
            rows.append({"control": case.get("name").split("[", 1)[1].rstrip("]"),
                         "passed": case.find("failure") is None,
                         "seconds": float(case.get("time")), **json.loads(reading.get("value"))})
        if not rows or len({row["control"] for row in rows}) != len(rows):
            raise RuntimeError("Missing or duplicate controls")
        return {"commit": commit, "controls_sha256": hashlib.sha256(controls).hexdigest(),
                "python": platform.python_version(), "playwright": version("playwright"),
                "peak_child_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                "rows": rows}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("revision")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    controls = (Path(__file__).resolve().parents[4] / "backend/tests/test_source_constraints.py").read_bytes()
    data = replay(args.revision, controls)
    with args.output.open("x", encoding="utf8") as stream:
        print(json.dumps(data, indent=2), file=stream)
    print(data["commit"], len(data["rows"]), "ran", sum(r["passed"] for r in data["rows"]), "passed")
