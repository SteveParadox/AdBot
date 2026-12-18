"""Checksum use must follow adjudication. No private checksum is recorded."""
from hashlib import sha256
from pathlib import Path

import history_probe
import trial


def inputs():
    return [{"id": event} for event in ("full", "partial", "lost_source", "invalid_result")], []


def assess(row):
    expected = {"full": 2, "partial": 1}.get(row["id"], 0)
    errors = []
    if row["issued"] != bool(expected) or len(row["calls"]) != int(bool(expected)):
        errors.append("issuance")
    if expected:
        positive = "verified_complete" if expected == 2 else "verified_partial"
        if row["calls"] != [{"status": "completed" if expected == 2 else "failed",
                            "outcome": positive, "count": expected, "rows": expected}]:
            errors.append("ordering")
    if set(row["views"]) != ({"current", "stale", "legacy", "legacy_damaged"} if expected else {"current"}):
        errors.append("missing")
    for key, view in row["views"].items():
        count = expected if key in {"current", "legacy"} else 0
        if (view["marker_visible"] or not view["agree"] or view["rows"] != count or view["count"] != count
                or view["drafts"] != (2 if count == 2 else 0)
                or count and view["outcome"] != positive
                or not count and view["outcome"] in {"verified_complete", "verified_partial"}):
            errors.append(key)
    return errors


if __name__ == "__main__":
    trial.unpack = history_probe.pinned_checkpoint
    trial.project = inputs
    trial.EXPECTED = [sha256(trial.encoded(x)).hexdigest() for x in inputs()]
    trial.ADAPTER = Path(__file__).resolve().parent / "checksum_adapter.py"
    trial.main()
