"""Pair already-scored controls against an extraction-boundary diagnostic."""
import json
from pathlib import Path
import sys


def compare(root):
    baseline = {r["code"]: r for r in map(json.loads, (root / "cross.jsonl").read_text().splitlines())}
    diagnostics = [json.loads(line) for line in (root / "trace-interval.ndjson").read_text().splitlines()]
    assert len(diagnostics) == 3
    assert {r["code"] for r in diagnostics} == {"X10", "X11", "X12"}
    by_code = {}
    for row in diagnostics:
        code = row["code"]
        prior = baseline[code]
        fields = ("revision", "status", "outcome", "complete", "quality", "credited", "units",
                  "minimum", "products", "price_disputes", "semantic", "sources", "unexpected")
        assert all(row[k] == prior[k] for k in fields), code
        assert sorted(row["observed"]) == sorted(prior["observed"])
        assert not row["unexpected"]
        source = row["collection"]
        recorded = {quote for i, quote in row["observed"] if i == source["origin"]}
        assert source["origin"] == 1
        blocks = [b for b in source["blocks"] if b["volatile"]]
        by_code[code] = {
            "outcome": row["outcome"],
            "volatile_text_blocks": blocks,
            "retained_quotations": sorted(source["retained_quotes"]),
            "published_quotations": sorted(recorded),
            "observations_matched_first_trial": True,
        }
    return by_code


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2, sort_keys=True))
