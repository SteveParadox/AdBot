"""Post hoc trace. Isolated API worker with a synthetic runner and an owner client."""
from hashlib import sha256
from pathlib import Path

import trial

FIXTURE = "20601bb0cf4b2bb3f5aa53898d64b62001a6038b"
unpack_revision = trial.unpack


def pinned_checkpoint(revision, directory):
    # The proposal fixture gained extra event and memory assertions during the review.
    # Hold its exact step shape fixed while running the selected revision's application.
    unpack_revision(revision, directory)
    checkpoint = "tests/test_report_handoff.py"
    (directory / checkpoint).write_bytes(trial.git("show", f"{FIXTURE}:backend/{checkpoint}"))


def inputs():
    return ([{"id": "clean", "event": None}, {"id": "failed-source", "event": "failed_source"},
             {"id": "invalid-result", "event": "invalid_proposal"}], [])


if __name__ == "__main__":
    trial.unpack = pinned_checkpoint
    trial.project = inputs
    trial.EXPECTED = [sha256(trial.encoded(x)).hexdigest() for x in inputs()]
    trial.ADAPTER = Path(__file__).resolve().parent / "history_adapter.py"
    trial.main()
