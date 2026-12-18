"""Inspect only literal source extraction on additional diagnostic phrasings."""

import argparse
from contextlib import chdir
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import collect  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("revision")
parser.add_argument("outfile", type=Path)
args = parser.parse_args()
if not re.fullmatch("[a-f0-9]{40}", args.revision):
    raise ValueError("Use an exact commit SHA")
source = subprocess.check_output(["git", "archive", args.revision, "backend/app"])
inputs = HERE / "phrase-inputs.json"
observed = {}
with tempfile.TemporaryDirectory() as directory, chdir(directory):
    with tarfile.open(fileobj=io.BytesIO(source)) as archive:
        archive.extractall(directory, filter="data")
    collect.exercise(args.revision, Path("metadata.json"), [])
    from app.agent.source_scope import required_source

    for key, prompt in json.loads(inputs.read_bytes()).items():
        try:
            observed[key] = required_source(prompt, [prompt])
        except ValueError:
            observed[key] = {"result": "conflict"}
record = {
    "revision": args.revision,
    "inputs_sha256": hashlib.sha256(inputs.read_bytes()).hexdigest(),
    "observed": observed,
}
args.outfile.write_text(json.dumps(record, indent=2) + "\n")
truth = collect.read("expected-phrase.json")
assert observed.keys() == truth.keys()
print({key: value for key, value in observed.items() if value != truth[key]})
