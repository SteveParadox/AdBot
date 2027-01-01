"""Supply only observable fields to a fresh application process."""

import json
from pathlib import Path
import os
import secrets
import subprocess
import sys
import tempfile
from material import payload, records, payload_digest

WORKER = """
import json,sys,time,resource
sys.path[:0]=sys.argv[1:]
from components import membership
result=[]
for item in json.load(sys.stdin):
    start=time.perf_counter_ns()
    prediction,=membership([item])
    row={k:prediction.get(k) for k in ("prediction","evidence","method")}
    result.append(dict(row,elapsed_us=(time.perf_counter_ns()-start)//1000))
print(json.dumps(dict(rows=result,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
"""


def predict(root, harness, items):
    items = [payload(item) for item in items]
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(
            HOME=tmp,
            PATH=os.environ["PATH"],
            ADBOT_API_KEYS=secrets.token_hex(32),
            ADBOT_AI_PROVIDER="disabled",
            ADBOT_AI_FALLBACK_PROVIDER="disabled",
            ADBOT_DATABASE_URL=f"sqlite:///{tmp}/eval.db",
            HF_HUB_OFFLINE="1",
        )
        command = [
            sys.executable,
            "-IB",
            "-c",
            WORKER,
            str(root.resolve() / "backend"),
            str(harness.resolve() / "scripts/adbot_gym4"),
        ]
        return json.loads(
            subprocess.check_output(command, input=json.dumps(items), text=True, env=env, cwd=tmp, timeout=600)
        )


if __name__ == "__main__":
    root, harness, source, dest = sys.argv[1:]
    items = records(source)
    data = predict(Path(root), Path(harness), list(map(payload, items)))
    data.update(
        ordered_payload_sha256=payload_digest(items),
        backend_dirty=bool(subprocess.check_output(["git", "-C", root, "status", "--porcelain", "--", "backend"])),
        backend_tree=subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD:backend"], text=True).strip(),
        revision=subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip(),
    )
    for q, answer in zip(items, data["rows"], strict=True):
        answer["id"] = q["id"]
    Path(dest).write_text(json.dumps(data, ensure_ascii=False) + "\n")
