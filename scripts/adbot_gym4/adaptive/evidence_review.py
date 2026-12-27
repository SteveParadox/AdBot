"""Replay the unmodified external review labels, counting cautious disagreements."""

import argparse
from collections import Counter
from pathlib import Path
import runpy
import sys

from ..frozen import canonical, digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).parents[3] / "backend"
    sys.path.insert(0, str(root))
    source = root / "tests" / "test_adaptive_interpretation_review.py"
    probe = runpy.run_path(str(source))
    results = {}
    for name in ("audit_cases", "variations"):
        cases = []
        for row in probe[name]():
            decision = probe["replay"](row)
            cases.append(
                dict(
                    id=row["name"],
                    reference=row["expected"],
                    initial=row["actual"],
                    observed=decision.status.value,
                    reasons=decision.reasons,
                )
            )
        stats = {}
        for label in ["initial", "observed"]:
            score = Counter()
            for r in cases:
                if r["reference"] == r[label]:
                    score["exact"] += 1
                elif r[label] == "supported":
                    score["positive_disagreements"] += 1
                elif r[label] == "insufficient":
                    score["withheld"] += 1
                elif r[label] not in ("contradicted", "conflict"):
                    score["errors"] += 1
                else:
                    score["other_disagreements"] += 1
            stats[label] = dict(score)
        print(name, len(cases), stats)
        results[name] = dict(cases=cases, stats=stats)
    with args.output.open("xb") as stream:
        stream.write(
            canonical(dict(runner=digest(source.read_bytes()), results=results)) + b"\n"
        )


if __name__ == "__main__":
    main()
