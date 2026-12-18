"""Shared minute boundaries under delayed admission, clock skew and late replies."""
from types import SimpleNamespace

import pytest

from app import provider_quota as ledger
from app.db import ProviderQuota, transaction


def test_blocked_writer_uses_minute_after_lock(monkeypatch):
    key = "waiting-writer"
    previous = ledger.reserve(key, 20, 1, 100, now=59.50)
    clock = [59.75]
    original = ledger.locked

    def write_lock(session, row_key):
        row = original(session, row_key)
        # Simulate acquiring a lock at the next minute boundary.
        clock[0] = 60.05
        return row

    monkeypatch.setattr(ledger, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(ledger, "locked", write_lock)
    assert ledger.reserve(key, 17, 1, 100) == (1, 17)
    ledger.settle(key, previous, 5)
    with transaction() as session:
        row = session.get(ProviderQuota, key)
        assert (row.window, row.requests, row.tokens) == (1, 1, 17)


def test_slow_worker_cannot_rewind_a_newer_minute():
    key = "clock-offset"
    first = ledger.reserve(key, 10, 1, 100, now=59.70)
    second = ledger.reserve(key, 70, 1, 100, now=60.01)
    with pytest.raises(ledger.QuotaBlocked) as blocked:
        ledger.reserve(key, 10, 1, 100, now=59.75)
    assert blocked.value.retry_after >= 0.25
    # An earlier canceled request cannot refund another worker's lease.
    ledger.release(key, first)
    ledger.settle(key, second, 58)
    with pytest.raises(ledger.QuotaBlocked):
        ledger.reserve(key, 1, 1, 100, now=60.02)
    with transaction() as session:
        row = session.get(ProviderQuota, key)
        assert (row.window, row.requests, row.tokens) == (1, 1, 58)
