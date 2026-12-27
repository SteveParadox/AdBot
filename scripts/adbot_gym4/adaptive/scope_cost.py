"""Development-only timing from a cold syntax cache. One compilation per unique objective per round."""

import argparse
from pathlib import Path
import resource
import time

from app.agent.adaptive.requirements import compile_request
from app.agent.adaptive import syntax
from ..frozen import canonical
from .scope import prepare


def time_role(texts):
    rows = []
    for q in texts:
        start = time.perf_counter_ns()
        try:
            spec = compile_request(q)
            spec.serialize()
        except ValueError:
            failed = True
        else:
            failed = False
        rows.append(dict(us=(time.perf_counter_ns() - start) // 1000, failed=failed))
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    texts = list(
        dict.fromkeys(
            x["objective"]
            for split in ("phase1", "language")
            for x in prepare(split)[0][0]
        )
    )
    cold = time_role(texts[:1])[0]
    start = time.process_time()
    measured = [time_role(texts) for _ in range(5)]
    elapsed = time.process_time() - start
    usage = resource.getrusage(resource.RUSAGE_SELF)
    times = sorted(x["us"] for trial in measured for x in trial)
    result = dict(
        syntax=syntax.REVISION,
        objectives=len(texts),
        cold=cold,
        rounds=len(measured),
        cpu=elapsed,
        max_rss_kib=usage.ru_maxrss,
        p50_us=times[(len(times) - 1) // 2],
        p95_us=times[(len(times) * 95 - 1) // 100],
        samples=measured,
    )
    with args.output.open("xb") as out:
        out.write(canonical(result) + b"\n")
    print({k: v for k, v in result.items() if k != "samples"})
