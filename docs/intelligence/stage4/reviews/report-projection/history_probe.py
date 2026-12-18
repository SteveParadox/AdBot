"""Post hoc trace. Isolated API worker with a synthetic runner and an owner client."""
from hashlib import sha256
from pathlib import Path

import trial


def inputs():
    return ([{"id": "clean", "event": None}, {"id": "failed-source", "event": "failed_source"},
             {"id": "invalid-result", "event": "invalid_proposal"}], [])


if __name__ == "__main__":
    trial.project = inputs
    trial.EXPECTED = [sha256(trial.encoded(x)).hexdigest() for x in inputs()]
    trial.ADAPTER = Path(__file__).resolve().parent / "history_adapter.py"
    trial.main()
