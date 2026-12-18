"""Separate complete and partial evidence-consistency probes on one original fixture."""
from hashlib import sha256
from pathlib import Path

import history_probe
import trial


def inputs():
    events = ["initial", "projected_value", "no_binding", "working_quote", "observed_value",
              "objective", "extra_requirement", "reviewed_total", "no_capture", "boolean_count",
              "unconfirmed_effect", "extra_draft", "reported_quote", "lost_seal", "restored"]
    return [{"id": name, "events": events} for name in ("full", "partial")], []


def faults(key, snapshots):
    """Positive states must survive. Every isolated contradiction must suppress delivery."""
    found = []
    for event, snapshot in snapshots.items():
        full, normal = key == "full", event in {"initial", "restored"}
        if normal:
            count = 2 if full else 1
            expected = "verified_complete" if full else "verified_partial"
        else:
            count = 0
            expected = "external_outcome_unknown" if event == "unconfirmed_effect" else "unresolved"
        drafts = 2 if normal and full else 0
        if not (snapshot["same_receipt"] and snapshot["same_result"] and snapshot["outcome"] == expected
                and type(snapshot["count"]) is int and snapshot["count"] == snapshot["rows"] == count
                and snapshot["drafts"] == snapshot["step_drafts"] == snapshot["step_rows"] == drafts
                and snapshot["verified"] == (normal and full)
                and bool(snapshot["quoted"]) == normal
                and (normal or not snapshot["raw_partial"])):
            found.append(event)
    return found


if __name__ == "__main__":
    trial.unpack = history_probe.pinned_checkpoint
    trial.project = inputs
    trial.EXPECTED = [sha256(trial.encoded(x)).hexdigest() for x in inputs()]
    trial.ADAPTER = Path(__file__).resolve().parent / "summary_adapter.py"
    trial.main()
