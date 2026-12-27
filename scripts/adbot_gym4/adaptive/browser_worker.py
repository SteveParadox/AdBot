"""Reuse the horizon worker's GET-only host. Only the current objective reaches a child."""

from hashlib import sha256
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from environment import Environment, serve  # noqa: E402


def run(case):
    env = Environment(dict(training=None, provider="off", routes={
        doc["path"]: [dict(code=200, html=doc["html"])] for doc in case["pages"]
    }))
    began = time.monotonic()
    cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    with serve(env, model=False) as port:
        request = {key: case[key] for key in ("objective", "limits", "browser", "enabled", "start", "interrupt_after")}
        request["port"] = port
        try:
            result = subprocess.run(
                [sys.executable, "-IB", str(HERE / "browser_app.py")], input=json.dumps(request).encode(),
                cwd="/tmp", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
                timeout=request["limits"]["seconds"] + 45)
            app = json.loads(result.stdout)
        except (subprocess.SubprocessError, ValueError) as exc:
            app = {"error": type(exc).__name__}
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(
        port=port, app=app, http=env.requests, elapsed_ms=round(1000*(time.monotonic()-began), 2),
        cpu_ms=round(1000*(used.ru_utime+used.ru_stime-cpu.ru_utime-cpu.ru_stime), 2),
        max_child_kib=used.ru_maxrss,
        input_digest=sha256(json.dumps(case, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
    )


if __name__ == "__main__":
    json.dump([run(case) for case in json.load(sys.stdin)], sys.stdout, allow_nan=False)
