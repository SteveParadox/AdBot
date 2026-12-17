"""Exercise genuine worker finalization and browser observation without network."""
import pytest
from sqlalchemy import select

from app.config import settings
from app.db import Session, Website

from skill_transfer_probe import CASES, evaluate


@pytest.mark.browser
async def test_verified_experience_saves_only_mapping_call_and_rejects_bad_citation(client, monkeypatch):
    rows = await evaluate(client, cases=CASES[:1])
    results = {row["mode"]: row for row in rows}
    assert not any(row["false_success"] for row in rows)
    for mode in ("training", "memory_off", "candidate", "approved", "retired"):
        assert results[mode]["verified"], results[mode]
        assert results[mode]["document_loads"] == 1
        assert results[mode]["steps"] == 2
        assert results[mode]["skill_report"] is (mode == "approved")
        assert results[mode]["calls"].count("decide") == (0 if mode == "approved" else 1)
        assert results[mode]["calls"][-2:] == ["classify", "verify"]
    assert results["approved"]["capture_origins"] == ["reviewed_table_skill"]
    assert results["limited_approved"]["verified"]
    assert results["limited_approved"]["calls"] == ["classify", "verify"]
    for mode in ("limited_memory_off", "limited_candidate", "limited_retired"):
        assert results[mode]["refused"] == ["verify"]
        assert results[mode]["terminal"] == "failed" and not results[mode]["verified"]
    assert results["bad_citation"]["terminal"] == "failed"
    assert not results["bad_citation"]["verified"] and not results["bad_citation"]["skill_report"]
    monkeypatch.setattr(settings(), "memory_enabled", True)
    with Session() as session:
        site = session.scalar(select(Website.id))
    history = client.get("/api/memory/v1/experience", params={"namespace": site}).json()
    assert history["sample"] == 8  # The two tasks that opted out leave no history.
    learned = [row for group in history["groups"] for row in group["strategies"]
               if row["strategy"] == "reviewed_table_skill"]
    assert sum(row["tasks"] for row in learned) == 3
    assert sum(row["worker_verified"] for row in learned) == 2
    assert sum(row["failed"] for row in learned) == 1
