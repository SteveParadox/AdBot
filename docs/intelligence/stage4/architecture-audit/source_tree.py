"""Load only the trusted local application and fixture helpers from a full checkout or Git revision."""

import argparse
import atexit
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

for name in tuple(os.environ):
    if name.startswith("ADBOT_"):
        del os.environ[name]

parser = argparse.ArgumentParser()
parser.add_argument("--revision")
requested = parser.parse_args().revision


def git(*args):
    return subprocess.check_output(["git", *args])


if requested is not None:
    if not re.fullmatch("[0-9a-f]{40}", requested):
        raise ValueError("Supply the full identifier of a trusted local commit")
    revision = git("rev-parse", "--verify", requested + "^{commit}").decode().strip()
    temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
    atexit.register(temp.cleanup)
    backend = Path(temp.name) / "backend"
    data = git("archive", "--format=tar", revision, "backend/app", "backend/tests/conftest.py",
               "backend/tests/test_agent.py")
    with tarfile.open(fileobj=BytesIO(data)) as archive:
        archive.extractall(path=temp.name, filter="data")
else:
    revision = git("rev-parse", "HEAD").decode().strip()
    git("diff", "--exit-code", "--quiet", "HEAD", "--", "backend")
    backend = Path.cwd() / "backend"
sys.path[:0] = [str(backend / "tests"), str(backend)]
