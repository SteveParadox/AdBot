"""Export aggregate original Gym metrics only after normal report verification."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


def compact(path):
    raw = path.read_bytes()
    subprocess.run(
        [sys.executable, "-m", "scripts.adbot_gym_verify", str(path)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    if raw != path.read_bytes():
        raise ValueError("Changed report")
    data = json.loads(raw)
    output = {
        k: data[k]
        for k in (
            "base",
            "candidate",
            "configuration",
            "dataset_sha256",
            "harness",
            "packages",
            "passed_selected_checks",
            "python",
            "utc",
        )
    }
    output["original_sha256"] = hashlib.sha256(raw).hexdigest()
    for arm in ("base", "candidate"):
        result = data["loopback"][arm]
        metrics = {k: v[arm]["metrics"] for k, v in data["deterministic"].items()}
        totals = [d for m in metrics.values() for d in m.values()]
        cases = result["cases"]
        output[arm + "_aggregate"] = dict(
            deterministic_passed=sum(d["passed"] for d in totals),
            deterministic_total=sum(d["total"] for d in totals),
            by_split=metrics,
            browser_passed=sum(bool(row["passed"]) for row in cases),
            browser_total=len(cases),
            chromium=result["chromium"],
            elapsed_s=result["elapsed_s"],
            simulated={
                k: v for k, v in result["simulated_worker"].items() if k != "flows"
            },
        )
    return output


if __name__ == "__main__":
    print(json.dumps(compact(Path(sys.argv[1]).resolve()), indent=2, sort_keys=True))
