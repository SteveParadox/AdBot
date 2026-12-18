"""Regression probes for discovery progress and first-party subject evidence."""
import copy

import pytest

from app.agent.planning import evaluate, initial_plan, specification
from app.research.coverage import coverage_gaps


def test_rejected_discovery_requires_progress_without_resetting_the_budget():
    from app.agent.planning import reopen_research

    objective = "Compare the width of Apex and Shore"
    plan = initial_plan(specification(objective, [objective], {}, ["example.org"]), 7)
    evidence = [{"id": str(i), "quote": q, "url": "https://example.org"}
                for i, q in enumerate(("Apex is 90 cm wide.", "Shore is 12 cm wide."))]
    site = {"url": "https://example.org"}
    evaluate(plan, site, evidence)
    discovery, collection, verification = plan["plan"]["subtasks"]
    discovery.update(actions=3, attempts=1)
    assert verification["status"] == "active"
    receipts = copy.deepcopy(plan["observation_receipts"])
    reopen_research(plan, evidence)
    assert discovery["status"] == "active"
    assert collection["status"] == verification["status"] == "pending"
    assert (discovery["actions"], discovery["attempts"], discovery["step_budget"]) == (3, 1, 7)
    assert plan["observation_receipts"] == receipts
    evaluate(plan, site, evidence[::-1])
    assert plan["active_subtask"] == discovery["id"]
    evaluate(plan, site, evidence[:1])
    assert plan["active_subtask"] == discovery["id"]
    evaluate(plan, site, [*evidence, dict(evidence[0], id="mirror", url=site["url"] + "/copy")])
    assert plan["active_subtask"] == discovery["id"]
    evaluate(plan, site, [*evidence, dict(evidence[0], id="3", quote="Apex spans 90 cm overall.")])
    assert plan["active_subtask"] == verification["id"]


@pytest.mark.parametrize("status", ["blocked", "failed"])
def test_reopening_never_grants_executable_work_over_a_denied_dependency(status):
    from app.agent.planning import reopen_research

    plan = initial_plan(specification("Compare A and B", [], {}, ["example.org"]), 7)
    subject = plan["plan"]["subtasks"][0]
    subject["status"] = status
    reopen_research(plan, [{"id": "1", "quote": "Description"}])
    assert subject["status"] == status
    assert plan["active_subtask"] is None


@pytest.mark.parametrize("title,source,expected", [
    ("Marina", "Reads charts and forecasts river flow.", True),
    ("Bay", "Reads charts and forecasts river flow.", False),
    ("Marina", "Bay forecasts river flow.", False),
    ("Marina", "Reads charts but never forecasts river flow.", False),
    ("Marina", "Could forecast river flow with an extension.", False),
])
def test_omitted_card_subject_requires_a_matched_body_and_title(title, source, expected):
    claim = {"text": "Marina forecasts river flow.", "evidence_ids": ["a"]}
    row = {"id": "a", "record_subject": title, "heading": title, "quote": source,
           "extraction_method": "rendered_dom"}
    objective = "Research which tool forecasts river flow"
    assert (not coverage_gaps(objective, [], [claim], {"a": row})) is expected
    for key in ("record_subject", "extraction_method"):
        assert coverage_gaps(objective, [], [claim], {"a": {**row, key: ""}})


def test_comparative_short_fields_do_not_inherit_neighboring_owners():
    prompt = "Compare Arlo Port and Dee Port on evening departures"
    evidence = {
        "a": {"quote": "Arlo Port has evening departures every 5 minutes."},
        "b": {"quote": "Evening departures 30 min", "table_owner": "Dee Port", "row": True,
              "table_header": "", "heading": "Dee Port evening departures",
              "extraction_method": "rendered_dom", "table_label": "Evening departures", "table_value": "30 min"},
    }
    claim = {"text": "Arlo has more frequent evening departures than Dee.", "evidence_ids": ["a", "b"]}
    assert not coverage_gaps(prompt, [], [claim], evidence)
    for wrong in ("East Dee Port", "", "Smith Port"):
        evidence["b"]["table_owner"] = wrong
        assert coverage_gaps(prompt, [], [claim], evidence)
