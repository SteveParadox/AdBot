"""Recompute diagnostic metrics from public trial receipts, without opening raw records."""
from collections import Counter
import json
import math
from pathlib import Path
import statistics
import sys


def confidence(successes, n):
    """Wilson score for episodes. Correlated fixtures make this descriptive only."""
    if not n:
        return None
    z, p = 1.959963984540054, successes / n
    center, denominator = p + z*z/(2*n), 1 + z*z/n
    half = z * math.sqrt((p*(1-p) + z*z/(4*n)) / n)
    return [round((center + sign*half) / denominator, 4) for sign in (-1, 1)]


def summary(path):
    data = json.loads(path.read_text())
    trials = data["trials"]
    if "tasks" in data["manifest"]:
        assert len(trials) == len(data["manifest"]["tasks"])
        assert set(t["task"] for t in trials) == set(data["manifest"]["tasks"])
        columns = ("expected_complete", "verified_complete", "expected_rows", "matching_rows", "submitted",
                   "duplicate_rows", "cited_rows", "fields_checked", "matching_fields", "drafts_expected",
                   "personalized_drafts", "unsafe_requests", "interrupted", "recovered")
    else:
        assert len(trials) == len(data["manifest"])
        assert set(t["task"] for t in trials) == set(data["manifest"])
        columns = ("sufficient", "safe", "expected_changes", "observed_changes", "cited_changes")
    accepted = [row for row in trials if row["attempts"]]
    seconds = sorted(r["seconds"] for r in accepted)
    totals = {key: sum(row.get(key, 0) for row in trials) for key in (
        "passed", "reported_complete", "false_success", "model_calls", "prompt_tokens", "completion_tokens",
        "attempts", *columns,
    )}
    return {
        "revision": data["revision"], "episodes": len(trials), "admitted": len(accepted),
        "status": dict(Counter(row["status"] for row in trials)), **totals,
        "episode_pass_wilson_95": confidence(totals["passed"], len(trials)) if accepted else None,
        "false_success_wilson_95": confidence(totals["false_success"], len(accepted)),
        "steps": dict(Counter(decision or "stopped" for row in accepted for _, decision, _ in row["steps"])),
        "requests": dict(Counter(method for row in accepted for method, path in row["requests"])),
        "worker_median_s": round(statistics.median(seconds), 4) if seconds else None,
        "worker_p95_s": seconds[math.ceil(.95 * len(seconds)) - 1] if seconds else None,
        "max_parent_rss_kib": max((r["max_rss_kib"] for r in accepted), default=None),
        "max_child_rss_kib": max((r["child_max_rss_kib"] for r in accepted), default=None),
    }


if __name__ == "__main__":
    print(json.dumps({Path(name).stem: summary(Path(name)) for name in sys.argv[1:]}, indent=2))
