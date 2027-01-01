"""Single extra entailment reading on a fixed subset for the cost ablation."""

import json
from pathlib import Path
import os
import resource
import sys
import time
from semantic_onnx import ASSETS, LocalPairs
from material import binding, payload, MODEL_REVISIONS
from signals import pairs

if __name__ == "__main__":
    observations = [payload(item) for item in json.load(sys.stdin)]
    if ASSETS["modernbert"][1] != MODEL_REVISIONS["modernbert"]:
        raise ValueError("Unexpected asset revision")
    start_cpu = time.process_time()
    start = time.perf_counter()
    engine = LocalPairs(Path(os.environ["PAIR_ASSETS"]), model="modernbert")
    loaded = time.perf_counter()
    for i, row in enumerate(observations):
        begin = time.perf_counter_ns()
        value = engine.score([pairs(row, "modernbert")[1]], deadline=loaded + 1800)[0][0]
        print(json.dumps(dict(score=value, us=(time.perf_counter_ns() - begin) // 1000)), flush=True)
    print(
        json.dumps(
            dict(
                binding=binding(observations, "modernbert"),
                cold_s=loaded - start,
                warm_s=time.perf_counter() - loaded,
                cpu_s=time.process_time() - start_cpu,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                calls=engine.calls,
                tokens=engine.tokens,
            )
        ),
        file=sys.stderr,
    )
