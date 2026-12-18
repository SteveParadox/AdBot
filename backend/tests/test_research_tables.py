"""Table provenance, non-clipped evidence and recovery without outbound requests."""

import json

import pytest

from app.research.contracts import Mode
from app.research.evidence import quote_id, source_record, text_evidence, valid_reference
from app.research.graph import Observations
from app.research.integrity import numerical_support
from app.research.ranking import supporting_groups
from app.research.retrieval import Response, extract
from test_research_graph import research


TABLE = ("<table><thead><tr><th>District</th><th>Income (EUR)</th><th>Outlay (EUR)</th></tr></thead>"
         "<tbody><tr><th scope='row'>Estuary</th><td>{}</td><td>30</td></tr></tbody></table>")


def observed(content, mime="text/html"):
    response = Response("https://financial.example.org/report", content.encode(), mime, "utf-8", {})
    doc = extract(response, False)
    source = source_record(doc, "Estuary income", "fixture")
    records = text_evidence(doc, source, "Estuary income")
    return doc, source, records


def test_public_markup_preserves_aligned_coordinates_and_units():
    _, source, records = observed(TABLE.format("120<!-- observation -->"))
    assert len(records) == 1
    row = records[0]
    assert row["location"] == "html:table-1:row-2" and row["kind"] == "structured"
    assert json.loads(row["quote"])["cells"] == ["Estuary", "120", "30"]
    assert valid_reference(row["id"], {row["id"]: row}, {source["id"]: source})
    assert numerical_support("Estuary income was €120.", [row["quote"]])
    assert not numerical_support("Estuary income was €30.", [row["quote"]])
    assert not numerical_support("Estuary spending was €120.", [row["quote"]])
    row["location"] = "html:table-1:row-3"
    row["id"] = quote_id(source["id"], row["location"], row["quote"])
    assert not valid_reference(row["id"], {row["id"]: row}, {source["id"]: source})


@pytest.mark.parametrize("content", [
    TABLE.format("<span hidden>120</span>"),
    TABLE.format("<input value='120'>"),
    TABLE.format("<span aria-hidden='true'>120</span>"),
    TABLE.format("<div style='display: none'>120</div>"),
    TABLE.format("<div contenteditable>120</div>"),
    TABLE.format("<form><button>120</button></form>"),
    TABLE.format("120").replace("<td>", '<td colspan="2">', 1),
    TABLE.format("120").replace("Outlay", "Income"),
    TABLE.format("120").replace("th>", "td>"),
    TABLE.format("9" * 161),
    TABLE.format(TABLE.format("120")),
])
def test_ambiguous_table_is_not_used_as_flat_text(content):
    doc, _, records = observed(content)
    assert not doc.table_rows
    assert not records


def test_never_shorten_an_observed_amount_by_clipping():
    original = "Estuary " + "data " * 87 + "income was EUR 72300."
    assert original[:460].endswith("72")
    _, _, rows = observed(original, "text/plain")
    assert not rows
    doc, _, rows = observed("Estuary " + "data " * 355 + "income was EUR 72300.", "text/plain")
    assert doc.metadata["extraction_truncated"]
    assert not rows


def test_tables_are_bounded_and_never_used_as_unqualified_header_values():
    markup = "<table><tr><th>District</th><th>Income</th></tr>" + "".join(
        f"<tr><td>Estuary {i}</td><td>{1000 + i}</td></tr>" for i in range(200)
    ) + "</table>"
    doc, _, rows = observed(markup)
    assert len(doc.table_rows) == 160
    assert doc.metadata["extraction_truncated"] and len(rows) == 12
    assert all(not row["location"].endswith(":row-1") for row in rows)


def test_period_row_cannot_transfer_between_years():
    header = ["Name", "Year", "Expenditure (EUR)"]
    rows = [json.dumps({"first_row": header, "cells": ["Estuary", year, value]})
            for year, value in [("2023", "70"), ("2024", "50")]]
    assert numerical_support("Estuary expenditure in 2023 was €70.", rows)
    assert not numerical_support("Estuary expenditure in 2024 was €70.", rows)


def test_conflicting_tables_do_not_change_an_unrelated_measure():
    first, second = (observed(TABLE.format(value))[2][0]["quote"] for value in ("30", "120"))
    engine = research(first, first, second, mode=Mode.QUICK)
    for row in engine.evidence.values():
        row["kind"] = "structured"
    assert len(supporting_groups(["0", "1"], engine.evidence, engine.sources)) == 1
    index = Observations(engine.evidence)
    assert not index.contrary(first, table=True, claim="Estuary outlay was €30.")
    assert index.contrary(first, table=True, claim="Estuary income was €30.") == {"2": "different_value"}
    engine.claims = [{"kind": "fact", "text": "Estuary income was €30.", "evidence": ["0"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert engine.metrics["disputed_claims"] == 1
    assert engine.evidence_graph["conflicts"] == [{"evidence": ["0", "2"], "reason": "different_value"}]
