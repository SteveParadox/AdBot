"""Check the supplemental prose that survived to the exported worker observations."""
import json
from pathlib import Path
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def inspect(archive, name):
    if name in {"records", "prose"}:
        requests = runpy.run_path(str(HERE / "cases.py"))["CASES"]
    else:
        requests = runpy.run_path(str(HERE / name / "evaluate.py"))["RECORDS"]
    by_code = {r["code"]: r for r in map(json.loads, archive.read_text().splitlines())}
    assert {r.code for r in requests} == set(by_code)
    count = 0
    missing = []
    for request in requests:
        worker = by_code[request.code]
        for origin, listing in enumerate(request.listings):
            if not listing.prose:
                continue
            observed = {s for i, s in worker["observed"] if i == origin}
            for sentence in re.split(r"(?<=[.!?])\s+", listing.prose):
                count += 1
                if sentence not in observed:
                    missing.append({
                        "code": request.code, "source": origin, "sentence": sentence,
                        "publication": worker["outcome"],
                    })
    return {"submitted_sentences": count, "exact_quotes": count - len(missing), "absent": missing}


def audit(root):
    return {name: inspect(root / (name + ".jsonl"), name)
            for name in ("cross", "check2", "transfer", "records", "prose")}


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
