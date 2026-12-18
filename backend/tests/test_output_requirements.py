"""Independent checks for projection and publication, with an optimistic verifier."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.agent import planning
from app.agent.claim_review import completion_digest, publishable
from app.agent.deliverables import missing_outputs, requested_outputs
from app.agent.discovery import automatic_capture
from app.agent.outcomes import bind_capture, receipt_for
from app.agent.report_contract import compile_report
from app.agent.report_review import build
from app.security import Policy
from test_enumeration_history import CURRENT, decision, finish, local_state, runner  # noqa: F401
from test_qualification_report import capture, setup, table


@pytest.mark.parametrize("text,fields", [
    ("List 3 firms. Include name, manager and Region.", {"name", "manager", "region"}),
    ("List 3 firms. Include columns: Name and Public email.", {"name", "public email"}),
    ("List 3 firms. Include their public e-mail addresses.", {"public email"}),
    ("List 3 firms, identify their publicly available business email addresses.", {"public email"}),
    ("List 3 firms. Identify publicly available business contact channels.", {"public contact"}),
    ("Collect the table including price and product_url.", {"price", "product url"}),
    ("Show 4 offices. Required fields: District, Schedule and Name.", {"district", "schedule", "name"}),
    ("List 3 examples with Name and Region.", {"name", "region"}),
    ("List 3 firms. Do not send any emails.", set()),
    ("List 3 firms. Do not include public email.", set()),
    ("List 3 businesses. Return business names.", {"name"}),
    ("List 3 businesses. Return legal names.", {"legal names"}),
    ("List 5 towns. Include every row.", set()),
    ("List 2 products and give me the name and public email for each.", {"name", "public email"}),
])
def test_requested_fields_come_only_from_user_text(text, fields):
    assert requested_outputs(text).fields == fields


@pytest.mark.parametrize("text,attribute", [
    ("Create a report.", "report"), ("Provide a structured report.", "report"),
    ("Check again and report only verified changes.", "recheck"), ("Revisit and compare observations.", "recheck"),
    ("Prepare an outreach draft for each firm. Do not send.", "drafts"),
    ("Write personalized email drafts.", "drafts"), ("Draft an email for each supplier.", "drafts"),
    ("Collect all rows.", "exhaustive"), ("Return the entire dataset.", "exhaustive"),
    ("Export all products.", "exhaustive"),
])
def test_secondary_criteria_remain_mandatory(text, attribute):
    request = requested_outputs("Find 2 firms.", [text])
    assert getattr(request, attribute)
    if attribute == "drafts":
        assert not request.exhaustive


def test_partial_observed_columns_are_not_requested_outputs():
    goal = "Find 2 tutors. Include Name, Public email and Fee."
    group, _ = directory()
    found = automatic_capture({"url": URL, "record_groups": [{"id": 1}], "http_status": 200}, {1: group}, goal)
    assert [(field.name, field.position) for field in found.capture.fields] == [
        ("Name", 1), ("Description", 2), ("Public email", 3), ("Fee", 4),
    ]
    # An ambiguous header stays out of the automatic mapping.
    for row in group["records"]:
        row["segments"].append({"label": "Fee", "value": "99"})
    found = automatic_capture({"url": URL, "record_groups": [{"id": 1}]}, {1: group}, goal)
    assert not any(field.name == "Fee" for field in found.capture.fields)


URL = "https://example.test/tutors"
LABELS = ("Name", "Description", "Public email", "Fee")


def directory(*, labels=LABELS, contact="help@pine.example.net"):
    data = [("Pine", CURRENT, contact, "30"), ("Birch", CURRENT, "info@birch.example.org", "12")]
    cells = [{"segments": [{"label": name, "value": value} for name, value in zip(labels, row, strict=True)]}
             for row in data]
    group = {"id": 1, "kind": "row", "label": "Accredited tutors", "observed_count": 2, "truncated": False,
             "context": [], "static_table": True, "records": cells}
    return group, {"url": URL, "record_groups": [{"id": 1}], "http_status": 200}


async def observe(criterion, *, labels=LABELS, contact="help@pine.example.net", selected=(1, 3), alias=None):
    agent = runner()
    agent.options["success_criteria"] = [criterion]
    group, page = directory(labels=labels, contact=contact)
    agent.controller.observer = SimpleNamespace(structural_groups={1: group})
    agent.controller.page = SimpleNamespace(url=URL)
    await agent.prepare_plan(page, deterministic=True)
    fields = [{"name": (alias or {}).get(i, LABELS[i-1]), "position": i} for i in selected]
    choose = decision("CAPTURE_RECORDS", capture={"identity": 1, "group": 1, "fields": fields})
    planning.guard(agent.memory["planning"], choose, page)
    agent.capture_records(choose, page, agent.controller, 9)
    await agent.prepare_plan(page, deterministic=True)
    return agent


def adjudicate(agent, result, *, published=True, config=None):
    job = SimpleNamespace(snapshot={"allowed_domains": ["example.test"], "configuration": config or {}},
                          execution_state={})
    return receipt_for(agent, job, result, publishable=published)


@pytest.mark.parametrize("kwargs", [
    {"selected": (1,)}, {"selected": (1, 4), "alias": {4: "Public email"}},
    {"labels": ("Name", "Description", "Personal email", "Fee")},
    {"labels": ("Name", "Description", "Public email status", "Fee")},
    {"contact": "N/A"}, {"contact": "unavailable"}, {"contact": "admin@example.org,extra@example.com"},
    {"contact": "invalid-email"}, {"contact": "mailto:a@example.org"},
])
async def test_email_evidence_must_match_the_projected_and_observed_header(kwargs):
    agent = await observe("Include Name and Public email.", **kwargs)
    with pytest.raises(ValueError, match="required_fields"):
        await finish(agent, 9)
    partial = agent.memory["research_partial"]
    assert partial["partial"] and len(partial["structured_records"]) == 2
    assert not partial["verification"]["complete"] and "report" not in partial
    receipt = adjudicate(agent, partial, published=False)
    assert receipt["outcome"] == "verified_partial" and receipt["verified_count"] == 2
    assert "required_fields" in receipt["missing"]


@pytest.mark.parametrize("criterion,missing", [
    ("Include Name and Fee.", "required_fields"), ("Prepare an outreach draft for each tutor.", "drafts"),
    ("Prepare a structured report.", "report"), ("Compare two observations.", "second_observation"),
    ("Use at least two sources.", "source_count"), ("Use multiple pages.", "source_pages"),
    ("Verify with independent sources.", "independent_support"), ("Include every row.", "inventory_coverage"),
])
async def test_worker_replays_required_outputs_from_the_task_even_if_proposal_was_rehashed(criterion, missing):
    agent = await observe("Include Name and Public email. Never send.")
    result = await finish(agent, 9)
    agent.memory["completion_digest"] = completion_digest(result)
    assert publishable(result, agent.memory, require_receipt=True)
    assert adjudicate(agent, result)["outcome"] == "verified_complete"
    agent.options["success_criteria"] = [criterion]
    receipt = adjudicate(agent, result)
    assert receipt["outcome"] != "verified_complete" and missing in receipt["missing"]


async def test_disallowed_contributor_cannot_support_a_worker_receipt():
    agent = await observe("Include Name and Public email.")
    result = await finish(agent, 9)
    receipt = adjudicate(agent, result, config={"excluded_patterns": [URL]})
    assert receipt["verified_count"] == 0 and "source_authorization" in receipt["missing"]


@pytest.mark.parametrize("goal,available,expected", [
    ("Find 2 devices from multiple pages.", ["https://a.example.org/x", "https://a.example.org/y"], []),
    ("Find 2 devices from multiple sources.", ["https://a.example.org/x", "https://b.example.org/y"], ["source_count"]),
    ("Find 2 devices from two sources.", ["https://alpha.org", "https://beta.net"], []),
    ("Find 2 devices across 3 pages.", ["https://example.org/x", "https://example.org/y"], ["source_pages"]),
    ("List 2 devices from two pages.", ["https://example.org/x?utm_source=r", "https://example.org/x"], ["source_pages"]),
    ("Find 2 devices using independent sources.", ["https://alpha.org", "https://beta.net"], ["independent_support"]),
])
def test_same_site_sources_and_independence_do_not_collapse(goal, available, expected):
    assert requested_outputs(goal).source_gaps(set(available)) == expected


def test_plural_report_selects_a_second_origin_and_rechecks_original_drafts():
    goal = ("List 2 venues across multiple sources where District is East. Include Venue, District, Specialty "
            "and Public email. Prepare a personalized outreach draft for each venue. Never send.")
    agent, spec = setup(goal)
    agent.policy = Policy(["a.example.org", "b.example.org", "other.example.net"])
    agent.objective, agent.options = goal, {"success_criteria": [goal]}
    for n, host in enumerate(("a.example.org", "b.example.org", "other.example.net"), 1):
        row = [f"Venue {n}", "East", f"Activity {n}", f"info@v{n}.example.org"]
        capture(agent, spec, table([row], spec.columns, label=spec.subject), n, url=f"https://{host}/events")
        assert agent.memory["quantity_review"]["ready"] is (n == 3)
    result = build(spec, agent.memory, final=True)
    assert [r["identity"] for r in result["structured_records"]] == ["Venue 1", "Venue 3"]
    assert result["report"]["source_families"] == 2
    assert not missing_outputs(goal, [goal], result, agent.memory, policy=agent.policy)
    forged = deepcopy(result)
    forged["report"]["drafts"][0]["body"] = "Send now"
    assert "report_integrity" in missing_outputs(goal, [goal], forged, agent.memory)


def test_cannot_count_unrelated_evidence_or_url_fragments_as_contributors():
    goal = "List 2 events from multiple pages."
    sources, rows, memory = [], [], {"evidence": []}
    for step in (1, 2):
        url = f"{URL}#row{step}"
        source = {"id": f"capture-{step}", "url": url, "step_id": step, "quote": "Venue"}
        sources.append(source)
        row = {"identity": f"Venue {step}", "step_id": step, "source_url": url, "fields": {"Name": f"Venue {step}"}}
        rows.append(row)
        memory["evidence"].append(source)
        bind_capture(memory, source, [row])
    sources.append({"id": "unused", "url": URL + "/other", "quote": "Other"})
    result = {"structured_records": rows, "evidence": sources,
              "verification": {"checks": [{"met": True, "evidence_ids": [s["id"] for s in sources]}]}}
    assert missing_outputs(goal, [], result, memory) == ["source_pages"]


@pytest.mark.parametrize("extra", [
    "Prepare an outreach draft for each worker.", "Prepare an outreach draft and send it.",
    "Prepare drafts. Then submit a form.", "Identify by Public email.", "Email each venue now.",
])
def test_broader_report_phrasing_never_authorizes_delivery(extra):
    assert compile_report("List 2 venues. Include Venue, Specialty and Public email. " + extra, {}) is None
