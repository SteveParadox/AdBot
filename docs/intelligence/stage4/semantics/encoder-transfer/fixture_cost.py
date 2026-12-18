"""Profile classification alone on the retired synthetic directory's source fields."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from runtime import checked, modules  # noqa: E402


def profile(backend, revision):
    modules(backend, revision)
    membership, nli = checked(backend)
    from testsupport.directory_fixture import EXPECTED, RECORD_COUNT, tools

    # The fields below are reserved here for the synthetic evaluation.
    # Production classification receives only the projected observations.
    subject = "conversational ai platforms"
    pattern = (r'<a href="/execution-fixture/tool/(\d+)"[^>]*>([^<]+)</a>(?:</h2>|<div>)?'
               r'<span itemprop="category">([^<]+)</span><(?:p|div)>([^<]+)<')
    entries = {}
    for page in range(1, 9):
        for key, title, label, text in re.findall(pattern, tools(page=page)):
            row = {"id": key, "name": title, "label": label, "description": text, "subject": subject}
            if entries.setdefault(key, row) != row:
                raise ValueError("A repeated record changed")
    if len(entries) != RECORD_COUNT:
        raise ValueError("Incomplete synthetic projection")
    model = nli.LocalInference(256, 180)

    class Calls:
        def __init__(self):
            self.calls = Counter()
            self.usage = model.usage

        def score(self, left, right, asset=nli.PRIMARY):
            self.calls[asset.repository] += 1
            return model.score(left, right, asset)

    counts = Calls()
    start = time.monotonic()
    observed = list(entries.values())
    results = []
    for i in range(0, len(entries), 32):
        results.extend(membership.evaluate(observed[i:i + 32], model=counts))
    report = {
        "unique": len(results), "calls": counts.calls, "usage": model.usage, "elapsed_s": time.monotonic() - start,
        "methods": Counter(r["method"] for r in results), "verdicts": Counter(r["prediction"] for r in results),
    }
    actual = {entries[r["id"]]["name"] for r in results if r["prediction"] == "match"}
    if (actual != EXPECTED or len(results) != RECORD_COUNT or report["verdicts"]["unknown"]
            or sum(counts.calls.values()) != model.usage["pairs"] + model.usage["cache_hits"]):
        raise ValueError("Unexpected record set or original charge mismatch")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    args = cli.parse_args()
    print(json.dumps(profile(args.backend, args.revision)))
