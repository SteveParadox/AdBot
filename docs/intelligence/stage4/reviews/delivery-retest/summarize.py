"""Validate audit inputs and print compact suite-level observations."""
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import subprocess


HERE = Path(__file__).resolve().parent
SIZES = {"delivery": 23, "handoff": 20, "coordination": 8, "retention": 29, "review_cycle": 8}


def require(value, path):
    if not value:
        raise ValueError(f"Inconsistent audit input in {path.name}")


def validate():
    seen = {}
    versions = {}
    for path in sorted((HERE / "results").glob("*.json")):
        row = json.loads(path.read_text())
        suite, short = path.stem.rsplit("-", 1)
        sha = row["revision"]
        require(sha[:8] == short and len(sha) == 40, path)
        if sha not in versions:
            versions[sha] = subprocess.check_output(
                ["git", "rev-parse", "--verify", "--end-of-options", sha + ":backend/app"], cwd=HERE, text=True
            ).strip()
        cases = row["cases"]
        require(len(cases) == row["attempted"], path)
        if suite == "regressions":
            require(sum(status == "passed" for status in cases.values()) == row["passed"], path)
            print(short, suite, f"{row['passed']}/{row['attempted']}", row["elapsed_seconds"])
            continue
        require(versions[sha] == row["application_tree"], path)
        require(sum(c["status"] == "passed" for c in cases.values()) == row["passed"], path)
        require(row["returncode"] == int(row["passed"] < len(cases)), path)
        if suite != "delivery":
            require(row["helpers_sha256"] == sha256((HERE / "delivery.py").read_bytes()).hexdigest(), path)
        if suite == "handoff-launch":
            require([key for key, c in cases.items() if c["status"] == "unmeasured"]
                    == ["test_download[stale_open]"], path)
            continue
        require(all(c["status"] in {"passed", "failure"} for c in cases.values()), path)
        require(len(cases) == SIZES[suite] and seen.setdefault(suite, set(cases)) == set(cases), path)
        require(row["harness_sha256"] == sha256((HERE / f"{suite}.py").read_bytes()).hexdigest(), path)
        times = sorted(c["seconds"] for c in cases.values())
        print(short, suite, f"{row['passed']}/{row['attempted']}", row["elapsed_seconds"],
              round(statistics.median(times), 3), times[math.ceil(.95 * len(times)) - 1],
              row["child_cpu_seconds"], row["child_peak_rss_kib"])


if __name__ == "__main__":
    validate()
