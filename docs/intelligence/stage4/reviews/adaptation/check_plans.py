"""Post-run assertions for the qualitative requirements frozen in protocol.md.

Print deviations by name without combining overlapping state checks into a score.
"""

import json
from pathlib import Path
import sys


def deviations(rows):
    def status(name, completed, ready):
        trace = rows[name]
        return set(trace["completed"]) == set(completed) and set(trace["ready"]) == set(ready)

    def refused(name, total):
        flags = rows[name]
        return len(flags) == total and all(flags.values())

    root, first, second, check = "research", "collect_0", "collect_1", "verify"
    complete = [root, first, second]
    gains = rows["progress"]
    replays = ("reordered", "missing_first", "none")
    nav = rows["navigation_rejected"]
    expectations = {
        "hierarchy": rows["branches"]
        == [[root, None, []], [first, root, [root]], [second, root, [root]], [check, None, [first, second]]],
        "malformed_drafts_rejected": refused("planner_rejections", 7),
        "partial": status("partial", [root, first], [second]),
        "pending_verdict": status("prior_to_review", complete, [check]),
        "independent_verdict": status("verdict", [*complete, check], []),
        "restored_barrier": status("reordered", complete, [check]),
        "missing_sibling": status("missing_first", [root, second], [first]),
        "empty_restore": status("none", [], [root]),
        "repeat_restore": all(rows[t + "_idempotent"] for t in replays),
        "action_budget": all(rows[t]["actions"] == rows["verdict"]["actions"] for t in replays),
        "restored_constraints": refused("restore_rejections", 3),
        "missing_proof": status("missing_proof", [root, first], [second]),
        "live_after_loss": status("live_evidence_shrink", [root, first], [second]),
        "review_after_loss": status("live_after_review", [root, first], [second]),
        "interrupted_retry": rows["failure_class"] == "transient"
        and status("interrupted_replan", [root, first], ["recover_1"]),
        "restored_retry": status("after_reinspection", [root, first, "recover_1"], [second]),
        "authorization": rows["authorization_class"] == "requires_authorization"
        and rows["prohibited_click"]
        and not rows["after_denial"]["ready"],
        "retry_limit": rows["bounded_replans"],
        "first_support": gains[1]["advanced"] and gains[1]["stalls"] == 0,
        "oscillation": all(not sample["advanced"] and sample["stalls"] >= 1 for sample in gains[2:]),
        "same_step_replay": all(sample["replayed"] for sample in gains),
        "repeated_link": nav["exact"] == [False, False, True],
        "whitespace_only": nav["whitespace"] == [False, False, True],
        "new_content": nav["changed"] == [False, False, False],
    }
    return [k for k, holds in expectations.items() if not holds]


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        data = json.loads(Path(filename).read_bytes())
        print(data["revision"], deviations(data["plans"]))
