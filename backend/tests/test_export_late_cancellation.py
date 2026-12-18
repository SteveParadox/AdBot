"""A stop delivered during the last SQL flush must still withdraw publication."""
import threading

import pytest

from app.agent import publication
from app.extraction import exporter
from test_export_pages import records, uncommitted  # noqa: F401


def test_stop_during_final_receipt_flush_rolls_back(records, monkeypatch):  # noqa: F811
    key, token = records()
    stop = threading.Event()
    flush = publication.commit_fence

    def withdraw(*args, **kwargs):
        flush(*args, **kwargs)
        stop.set()

    monkeypatch.setattr(publication, "commit_fence", withdraw)
    with pytest.raises(InterruptedError):
        exporter.export(key, token, stop)
    assert stop.is_set()
    uncommitted(key)
