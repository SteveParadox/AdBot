"""A named property must survive a real page transition with its complete source."""
import pytest

from app.cognition.memory.attribution import observed_fields
from app.db import AgentStep, AgentTask, Job, transaction
from app.research.coverage import coverage_gaps

NAME = "Ridge Pump 12"
QUOTE = "Rated power input: 32 kW"
URL = "https://example.invalid/catalog/ridge"


def evidence(**changes):
    return {"id": "f", "url": URL, "heading": NAME, "source_title": NAME, "quote": QUOTE,
            "extraction_method": "rendered_dom", **changes}


@pytest.mark.parametrize(("change", "correct"), [
    ({}, True),
    ({"quote": "Rated power input: 8 kW"}, True),
    ({"quote": "Rated power input: unknown"}, False),
    ({"quote": "Rated input power: 32 kW"}, False),
    ({"quote": "Other pump rated power input: 32 kW"}, False),
    ({"quote": "Maximum power input: 32 kW"}, False),
    ({"heading": "Ridge Pump 12X"}, False),
    ({"heading": "Pump Ridge 12"}, False),
    ({"heading": "Ridge Pump 12 Plus"}, False),
    ({"extraction_method": "metadata"}, False),
])
def test_literal_named_property(change, correct):
    row = evidence(**change)
    claims = [{"text": row["quote"], "evidence_ids": ["f"]}]
    gaps = coverage_gaps(f"What is the rated power input of {NAME}?", (), claims, {"f": row})
    assert (not gaps) is correct


@pytest.mark.parametrize(("change", "confirmed"), [
    ({}, True),
    ({"after_url": URL + "/different"}, False),
    ({"http_status": 403}, False),
    ({"http_status": 206}, False),
    ({"url": URL + "/different"}, False),
    ({"title": "Another product"}, False),
    ({"research_chunks": [{"heading": NAME, "quote": QUOTE, "method": "metadata"}]}, False),
    ({"research_chunks": [{"heading": NAME, "quote": "Rated power input: 33 kW"}]}, False),
    ({"research_chunks": [{"heading": NAME + " Max", "quote": QUOTE}]}, False),
    ({"research_chunks": "unstructured"}, False),
    ({"status": "failed"}, False),
])
def test_post_action_source_is_verified_as_a_unit(target, change, confirmed):
    with transaction() as session:
        job = Job(owner="test-owner", website_id=target["id"], job_type="agent", status="completed", snapshot={})
        session.add(job)
        session.flush()
        session.add(AgentTask(job_id=job.id, objective="Check a nameplate.", mode="autonomous", options={}))
        session.flush()
        chunks = [{"heading": NAME, "quote": QUOTE}]
        before = {"url": URL + "/before", "title": NAME, "http_status": 200, "research_chunks": chunks}
        after = {**before, "url": URL, **{k: v for k, v in change.items() if k not in ("status", "after_url")}}
        step = AgentStep(job_id=job.id, number=1, status=change.get("status", "succeeded"),
                         observation=before, outcome={"after_url": change.get("after_url", URL),
                                                      "evidence_observation": after})
        session.add(step)
        session.flush()
        source = {"f": evidence(step_id=step.id)}
        assert observed_fields(session, job.id, source) == ({"f"} if confirmed else set())
        assert observed_fields(session, job.id + "other", source) == set()
