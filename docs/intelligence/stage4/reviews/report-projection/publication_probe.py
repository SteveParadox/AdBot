"""Post-commit consistency trace, separate from the frozen acceptance controls."""
from hashlib import sha256
from pathlib import Path

import history_probe
import trial


def inputs():
    events = ("control", "lost", "negative", "changed_limit", "shortfall", "open_gap",
              "field", "digest", "uncertain", "withdrawn")
    return [{"id": event} for event in events], []


if __name__ == "__main__":
    trial.unpack = history_probe.pinned_checkpoint
    trial.project = inputs
    trial.EXPECTED = [sha256(trial.encoded(x)).hexdigest() for x in inputs()]
    trial.ADAPTER = Path(__file__).resolve().parent / "publication_adapter.py"
    trial.main()
