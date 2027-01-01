"""Build numeric evidence features without loading grades in the scorer."""

from pathlib import Path
import json
import os
import re
import resource
import sys
import time

from semantic_onnx import ASSETS, LocalPairs
from material import binding, payload, MODEL_REVISIONS


def pairs(row, model):
    text = row["description"]
    subject = row["subject"].strip()
    goal = row["objective"]
    if model == "reranker":
        return [(goal, text)]
    claim = re.sub(
        r"^(?:please )?(?:show|give|find|locate|return|list|select|identify|retrieve|collect|"
        r"i need|i want|i am looking for|look for) (?:me )?(?:a list of |all |every )?",
        "",
        goal,
        flags=re.I,
    )
    return [
        (text, f"This listing offers {subject}."),
        (text, f"This listing offers {claim.rstrip('.?!')}."),
        (text, f"It is unclear whether this listing meets the request: {goal}"),
    ]


def infer(rows, assets, model):
    rows = [payload(record) for record in rows]
    if ASSETS[model][1] != MODEL_REVISIONS[model]:
        raise ValueError("Unexpected asset revision")
    start_cpu = time.process_time()
    start = time.perf_counter()
    engine = LocalPairs(assets, model=model)
    loaded = time.perf_counter()
    deadline = loaded + 1800
    scores = []
    for index, row in enumerate(rows):
        begin = time.perf_counter_ns()
        results = engine.score(pairs(row, model), deadline=deadline)
        scores.append({"output": results, "us": (time.perf_counter_ns() - begin) // 1000})
        if index % 250 == 0:
            print(index, round(time.perf_counter() - loaded, 2), file=sys.stderr, flush=True)
    return {
        "model": model,
        "binding": binding(rows, model),
        "cold_s": loaded - start,
        "warm_s": time.perf_counter() - loaded,
        "cpu_s": time.process_time() - start_cpu,
        "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "calls": engine.calls,
        "tokens": engine.tokens,
        "rows": scores,
    }


if __name__ == "__main__":
    data = json.load(sys.stdin)
    json.dump(infer(data, Path(os.environ["PAIR_ASSETS"]), sys.argv[1]), sys.stdout)
