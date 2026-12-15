"""Run with PYTHONPATH=backend against either tree. No network or inference."""

import os
import statistics
import time

os.environ.setdefault("ADBOT_API_KEYS", "local-deterministic-benchmark-000000000000")

from app.agent.planning import TaskPlan, accept_model_plan, initial_plan, specification  # noqa: E402


def benchmark(size):
    state = initial_plan(specification("Find product information", [], {}, ["example.org"]))
    kinds = ["research"] * (size - 2) + ["collect", "verify"]
    draft = TaskPlan(
        intent=state["plan"]["intent"],
        subtasks=[
            {
                "id": f"n{i}",
                "description": "Read data",
                "expected_result": "Supported information",
                "kind": kind,
                "dependencies": [f"n{j}" for j in range(i)],
            }
            for i, kind in enumerate(kinds)
        ],
    )
    wall, cpu = [], []
    for _ in range(6):
        start, process = time.perf_counter(), time.process_time()
        accept_model_plan(state, draft, 50)
        cpu.append((time.process_time() - process) * 1000)
        wall.append((time.perf_counter() - start) * 1000)
    print(size, "ms wall", round(statistics.median(wall[1:]), 4),
          "ms cpu", round(statistics.median(cpu[1:]), 4), flush=True)


if __name__ == "__main__":
    for count in (10, 14, 18):
        benchmark(count)
