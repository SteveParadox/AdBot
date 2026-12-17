"""Recompute two frozen component runs without importing AdBot or launching a browser."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import sys

from probe import cases


def wilson95(passed, total):
    """Descriptive Wilson intervals for distinct probe IDs, never pooled repeats."""
    z = 1.959963984540054
    p = passed / total
    den = 1 + z*z/total
    center = (p + z*z/(2*total)) / den
    radius = z * math.sqrt((p*(1-p) + z*z/(4*total)) / total) / den
    return [round(max(0, center-radius), 4), round(min(1, center+radius), 4)]


def numbers(ids, successes, trials):
    stable = sum(successes[name] == trials for name in ids)
    return {
        "unique": len(ids),
        "passed_all_trials": stable,
        "descriptive_95_interval": wilson95(stable, len(ids)),
        "attempts": len(ids) * trials,
        "passed_attempts": sum(successes[name] for name in ids),
        "inconsistent": sorted(name for name in ids if 0 < successes[name] < trials),
    }


def summarize(path):
    raw = json.loads(path.read_bytes())
    frozen = {name: (group, expected) for name, group, _, _, expected in cases()}
    trials = raw["trials"]
    if (raw["schema"] != 1 or raw["mode"] != "inline-browser" or raw["dirty_diff_sha256"] is not None
            or raw["data_sha256"] != sha256(Path(__file__).with_name("probe.py").read_bytes()).hexdigest()
            or trials < 1 or len(frozen) != raw["unique_cases"] or len(frozen)*trials != raw["total"]):
        raise ValueError("Use a clean checkout and the same frozen fixtures")
    seen, successes, errors = set(), Counter(), Counter()
    elapsed, actions, requests = [], 0, 0
    for record in raw["measurements"]:
        name = record["probe"]
        identity = (name, record["trial"])
        if (identity in seen or not 1 <= record["trial"] <= trials
                or (record["group"], record["expected"]) != frozen[name]):
            raise ValueError("Unexpected or duplicate probe")
        seen.add(identity)
        ok = record["observed"] == frozen[name][1] and record["blocked_network_attempts"] == 0
        if record["passed"] is not ok:
            raise ValueError("Outcome disagrees with frozen expected value")
        successes[name] += ok
        if record["observed"].startswith("error:"):
            errors[record["observed"]] += 1
        elapsed.append(record["elapsed_ms"])
        actions += record["browser_actions"]
        requests += record["blocked_network_attempts"]
    if len(seen) != raw["total"] or raw["passes"] != sum(successes.values()):
        raise ValueError("Missing probes or inconsistent totals")
    stable = {name for name in frozen if successes[name] == trials}
    groups = {group for group, _ in frozen.values()}
    report = {
        "source": path.name, "receipt_sha256": sha256(path.read_bytes()).hexdigest(),
        "revision": raw["checkout"], "engine": raw["engine"], "version": raw["version"], "trials": trials,
        "all": numbers(frozen, successes, trials),
        "groups": {g: numbers([k for k, (group, _) in frozen.items() if group == g], successes, trials)
                   for g in sorted(groups)},
        "errors": dict(errors), "browser_action_phases": actions, "blocked_requests": requests,
        "latency_ms": {"median": statistics.median(elapsed), "p95": sorted(elapsed)[math.ceil(0.95*len(elapsed))-1]},
        "wall_seconds": raw["wall_seconds"], "python_cpu_seconds": raw["python_cpu_seconds"],
        "python_peak_rss_kib": raw["python_peak_rss_kib"],
    }
    return report, stable


def compare(before, after):
    a, old = summarize(before)
    b, new = summarize(after)
    if any(a[key] != b[key] for key in ("engine", "version", "trials")):
        raise ValueError("Compare equivalent browser versions and trial counts")
    return {"before": a, "after": b, "gained": sorted(new-old), "lost": sorted(old-new)}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Specify before.json and after.json")
    print(json.dumps(compare(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
