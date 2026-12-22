"""Use the original event worker trial with independent, pre-labelled inputs."""

from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import events  # noqa: E402

PIN = "f2edc5e5e19902b0d2b781f0dfa13f850551b3f7c207a350402260496a306a43"


def cases(name="transfer", pin=PIN):
    data = (HERE / f"{name}.json").read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError("Different supplement")
    for group, question, yes, no in json.loads(data):
        yield group, question, yes, True
        yield group, question, no, False


if __name__ == "__main__":
    events.cases = cases
    rows = events.run()
    rows["panel"] = PIN
    print(json.dumps(rows, indent=2))
