"""Interleave baseline and final claim-aware panels on one CPU to check timing drift."""
import argparse
from collections import defaultdict
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tarfile
import tempfile
import time

from recheck import FINAL
from replay import BASE, HERE, git
from summarize import durations

ORDER = (("before", "after"), ("after", "before")) * 2


def run(out):
    out.mkdir(parents=True)
    cpu = str(min(os.sched_getaffinity(0)))
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    revisions = {"before": BASE, "after": FINAL}
    series, trials = defaultdict(list), []
    reference = None
    for pair, order in enumerate(ORDER, 1):
        for label in order:
            path = out / f"probe-{pair}-{label}.log"
            with tempfile.TemporaryDirectory() as tmp, path.open("xb") as stream:
                raw = git("archive", "--format=tar", revisions[label], "backend/app")
                with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
                    archive.extractall(tmp, filter="data")
                begun = time.perf_counter()
                initial = resource.getrusage(resource.RUSAGE_CHILDREN)
                subprocess.run(["taskset", "-c", cpu, sys.executable, "-IB", str(HERE / "with_claims.py"), label],
                               cwd=Path(tmp) / "backend", env=env, stdout=stream,
                               stderr=subprocess.STDOUT, check=True, timeout=600)
                used = resource.getrusage(resource.RUSAGE_CHILDREN)
                elapsed = time.perf_counter() - begun
            lines = [line for line in path.read_bytes().splitlines(keepends=True) if line.startswith(b"{")]
            rows = [json.loads(line) for line in lines]
            if len(rows) != 93 or any(row["snapshot"] != label or row["grade"] != "pass" for row in rows):
                raise ValueError(f"Unexpected or failed panel at {path.name}")
            trace = [(row["case"], row["criterion"], row["wire"]) for row in rows]
            if reference is not None and trace != reference:
                raise ValueError(f"Changed request traces or criteria at {path.name}")
            reference = trace
            for row in rows:
                series[row["case"]].append(row["elapsed_ms"])
            trials.append({
                "pair": pair, "version": label, "sha256_json_lines": sha256(b"".join(lines)).hexdigest(),
                "process_wall_s": round(elapsed, 3), "user_s": round(used.ru_utime - initial.ru_utime, 3),
                "system_s": round(used.ru_stime - initial.ru_stime, 3),
                **durations([row["elapsed_ms"] for row in rows]),
            })
    if len(series) != 93:
        raise ValueError("Duplicate case identifier")
    totals = {key: durations([values[i] for values in series.values() for i, trial in enumerate(trials)
                              if trial["version"] == key]) for key in revisions}
    data = {"cpu": cpu, "revisions": revisions, "trials": trials, "overall": totals, "case_ms_in_trial_order": series}
    (out / "timing.json").write_text(json.dumps(data, indent=1, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
