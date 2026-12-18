"""Source-delivery and scope checks after reconstruction by the publication verifier."""

from copy import deepcopy

import pytest

from app.agent.answer_scope import question_gaps
from app.agent.cardinality import quantity_request
from app.agent.claim_review import completion_digest, publishable
from app.agent.planning import evaluate
from app.agent.report_contract import compile_report
from app.agent.report_review import build, digest, publishable as report_publishable, source
from test_qualification_report import capture, setup, table, SOURCE


GOAL = ("List two depots in Estuary with at least 2 bays. Include Depot, Region and Bays. "
        "Include the source URL for each depot.")


def report():
    runner, spec = setup(GOAL)
    memory = runner.memory
    memory["planning"]["route"] = "report"
    for n, depot in enumerate(("Dale", "Leaf"), 1):
        group = table([(depot, "Estuary", "6")], spec.columns, label="Depots")
        capture(runner, spec, group, n, url=f"{SOURCE}{n}")
    result = build(spec, memory, final=True)
    evaluate(memory["planning"], {"url": SOURCE}, result["evidence"], collection_complete=True, verified=True)
    memory["completion_digest"] = completion_digest(result)
    return result, memory


def test_closed_citations_are_a_checked_output_and_not_an_extra_factual_question():
    result, memory = report()
    assert publishable(result, memory, require_receipt=True)
    for i, row in enumerate(result["structured_records"], 1):
        assert row["evidence_id"] == f"capture-{i}"
        assert row["source_url"] == f"{SOURCE}{i}"
        assert row["identity"] in result["evidence"][i-1]["quote"]
    assert question_gaps({"objective": "Identify the source URL for the branch."}, [], [], [])


@pytest.mark.parametrize("mutation", ["remove", "replace", "swap", "source", "identity", "quantity", "instruction"])
def test_row_citation_cannot_be_reissued_by_the_proposer(mutation):
    result, memory = report()
    first, second = result["structured_records"]
    if mutation == "remove":
        first.pop("evidence_id")
    if mutation == "replace":
        first["evidence_id"] = "capture-9"
    if mutation == "swap":
        first["evidence_id"] = second["evidence_id"]
    if mutation == "source":
        first["source_url"] = second["source_url"]
    if mutation == "identity":
        first["identity"] = second["identity"]
    if mutation == "quantity":
        result["structured_records"].pop()
    if mutation == "instruction":
        memory["planning"]["specification"]["objective"] += " Who designed the first depot?"
    memory["completion_digest"] = completion_digest(result)
    assert not publishable(result, memory, require_receipt=True)


@pytest.mark.parametrize("malformed", ["about:blank", "file:///example", "not a URL", SOURCE + "#section"])
def test_reconstructed_source_url_is_still_checked_for_format(malformed):
    _, memory = report()
    batch = memory["report_capture"][0]
    batch["url"] = malformed
    batch.pop("digest")
    batch["digest"] = digest(batch)
    memory["evidence"][0] = source(batch)
    rebuilt = build(compile_report(GOAL, {}), memory, final=True)
    memory["completion_digest"] = completion_digest(rebuilt)
    assert not report_publishable(rebuilt, memory)
    assert not publishable(rebuilt, memory, require_receipt=True)


def test_location_binding_is_not_an_assumption_during_recovery():
    _, memory = report()
    batch = deepcopy(memory["report_capture"][0])
    for key in ("location_column", "digest"):
        batch.pop(key)
    batch["digest"] = digest(batch)
    memory["report_capture"][0] = batch
    with pytest.raises(ValueError, match="source schema"):
        build(compile_report(GOAL, {}), memory, final=True)


@pytest.mark.parametrize("change", [
    "Include two source URLs for each depot.", "Include the official URL for each depot.",
    "Include the source URL for each ship.", "Include the source URL and a finding.",
    "Include the source URL for each depot. Explain why it closed.",
])
def test_one_listing_citation_cannot_discharge_extra_evidence_or_explanation(change):
    assert not compile_report(GOAL.replace("Include the source URL for each depot.", change), {})


@pytest.mark.parametrize("criteria", [
    ["List 6 hospitals."], ["Collect 2 depots per region."], ["Require funding is Federal.", "Find 7 teams."],
])
def test_a_field_range_cannot_erase_a_competing_inventory(criteria):
    goal = "List 2 depots with Bays between 3 and 40 inclusive. Include Depot and Bays."
    assert not compile_report(goal, {"success_criteria": criteria})
    assert quantity_request(goal, criteria)["unresolved_scope"]
