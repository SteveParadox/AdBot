"""Recreate the recorded panels. Execute from the isolated review directory with -B."""

from pathlib import Path
import json
import os
import subprocess
import sys
import time
from summary import write

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PANELS = ["counts", "completion", "facts", "branches", "carryover", "steps", "reasoning", "reports4"]
REV = [
    ("main", ROOT / "main", "ff02191853056399a96a5e8b033ed2bd6a4c2821"),
    ("i0", ROOT / "verify-i0", "f39721e14ead44839687cbe5795cd47dd8eb2938"),
]


def replay():
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    expected = {}
    for tag, root, sha in REV:
        actual = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"], text=True, cwd=root
        ).strip()
        if actual != sha:
            raise RuntimeError(f"{root} does not match the reviewed snapshot")
        expected[tag] = actual
    env = dict(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONHASHSEED="0",
        PYTHONUTF8="1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    runtime = []
    for tag, root, sha in REV:
        for panel in PANELS:
            if panel == "reports4" and tag == "main":
                continue
            started = time.monotonic()
            out = HERE / f"{panel}-{tag}.jsonl"
            with out.open("w") as stream:
                p = subprocess.Popen(
                    [sys.executable, "-B", panel + ".py", str(root)], cwd=HERE, stdout=stream, env=env
                )
                _, status, usage = os.wait4(p.pid, 0)
                p.returncode = os.waitstatus_to_exitcode(status)
                if p.returncode:
                    raise RuntimeError(f"Replay failed in {panel} on {tag}")
            record = dict(
                tag=tag,
                sha=sha,
                panel=panel,
                attempts=len(out.read_text().splitlines()),
                includes_interpreter_startup=True,
                python=sys.version.split()[0],
                wall_seconds=round(time.monotonic() - started, 4),
                cpu_seconds=round(usage.ru_utime + usage.ru_stime, 4),
                peak_rss_kib=usage.ru_maxrss,
                cpus=1,
                model_requests=0,
                network_requests=0,
            )
            runtime.append(record)
            print(tag, panel, record["attempts"], flush=True)
    (HERE / "runtime.jsonl").write_text("".join(json.dumps(x) + "\n" for x in runtime))
    write()


if __name__ == "__main__":
    replay()
