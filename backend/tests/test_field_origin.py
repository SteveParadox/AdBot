"""Manual and automatic evidence selection must identify the same observed source."""
import pytest

from app.agent.research import capture_evidence, ranked_chunks
from app.agent.review_protocol import provenance
from app.agent.routing import factual_question
from app.agent.runner import AgentRunner
from app.research.coverage import coverage_gaps
from test_quoted_context import action


@pytest.mark.parametrize("text", [
    "What is the price of Alder Kit", "Where was the first edition printed.",
    "When did the reservoir close", "How many permits are available",
])
def test_unpunctuated_question_keeps_read_only_lookup(text):
    assert factual_question(text)


@pytest.mark.parametrize("text", [
    "What is the cost and submit my order", "Open an account. Where was the edition printed",
    "What is the size. Contact the vendor", "Where can I register", "Who can delete files",
    "What is the weight and then choose a size", "What we might try next", "Who moved it and why",
])
def test_never_guess_from_question_word_alone(text):
    assert not factual_question(text)


def page():
    return {"url": "https://reference.example/kit", "title": "Alder Kit", "text": "Price\t£15",
            "http_status": 200, "research_chunks": [
                {"heading": "Details", "quote": "Price £15", "method": "rendered_dom", "location": "box",
                 "row": True, "table_owner": "Alder Kit", "table_label": "Price", "table_value": "£15",
                 "table_header": "", "entities": ["Alder Kit"]}]}


def worker():
    runner = object.__new__(AgentRunner)
    runner.memory = {"evidence": []}
    return runner


async def test_manual_extract_retains_the_observed_typed_field_without_using_summary_as_evidence():
    observed = page()
    runner = worker()
    row = await runner.extract(action("Price £15").model_copy(update={"text": "about £15"}), observed, 7)
    stored = runner.memory["evidence"][0]
    assert row["summary"] == "about £15" and "summary" not in stored
    assert stored["quote"] == "Price £15"
    automatic = []
    capture_evidence(observed, automatic, 7, ["Alder Kit"], ["Price"])
    assert provenance(automatic[0]) == provenance(stored)
    claims = [{"text": stored["quote"], "evidence_ids": [stored["id"]]}]
    refs = {stored["id"]: stored}
    assert not coverage_gaps("What is the price of Alder Kit", [], claims, refs)
    assert coverage_gaps("What is the price of Cedar Kit", [], claims, refs)


@pytest.mark.parametrize("fault", ["metadata", "partial", "denial", "neighbor"])
async def test_rejected_field_cannot_acquire_a_rendered_owner(fault):
    observed = page()
    chunk = observed["research_chunks"][0]
    if fault == "metadata":
        chunk["method"] = "json_ld"
    elif fault == "partial":
        chunk["quote"] += " before fees"
    elif fault == "denial":
        observed["text"] = "Disputed: Price £15"
    else:
        observed["research_chunks"].append(dict(chunk, table_owner="Cedar Kit"))
    if fault == "neighbor":
        with pytest.raises(ValueError, match="ambiguous"):
            await worker().extract(action("Price £15"), observed, 1)
    else:
        row = await worker().extract(action("Price £15"), observed, 1)
        assert "table_owner" not in row and "extraction_method" not in row


@pytest.mark.parametrize("reverse", [True, False])
def test_identical_values_across_records_preserve_the_competing_value(reverse):
    fields = [("Hawthorn", "27"), ("Birch", "27"), ("Birch", "30"), ("Birch", "27")]
    if reverse:
        fields.reverse()
    entities = ["Hawthorn", "Birch"]
    chunks = [{"heading": name, "quote": "Price: €" + value, "row": False} for name, value in fields]
    observed = {"url": "https://reference.example", "http_status": 200,
                "research_chunks": ranked_chunks(chunks, "Compare Hawthorn and Birch on price.", "", entities, ["price"])}
    store = []
    assert capture_evidence(observed, store, 3, entities, ["price"]) == 3
    assert capture_evidence(observed, store, 4, entities, ["price"]) == 0
    assert len({row["id"] for row in store}) == 3
    assert {row["quote"] for row in store if row["heading"] == "Birch"} == {"Price: €27", "Price: €30"}
