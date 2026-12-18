"""A single address can host multiple subjects and corrected observations."""
import pytest

from app.agent.research import capture_evidence, ranked_chunks
from test_review_field_context import disputed


@pytest.mark.parametrize("heading", [True, False])
@pytest.mark.parametrize("pattern", ["Price: €{}", "The display claims a price of €{} for the standard model."])
def test_same_address_preserves_owner_and_changed_value(heading, pattern):
    owners = ["Lark Mini", "Lark Sport"]
    store = []
    for step, (title, price, count) in enumerate([
        (owners[0], 23, 1), (owners[1], 23, 1), (owners[1], 35, 1), (owners[1], 35, 0),
    ]):
        chunks = [{"quote": pattern.format(price), "heading": title if heading else ""}]
        page = {
            "url": f"https://products.example/show#{step}",
            "title": title,
            "research_chunks": ranked_chunks(chunks, "Compare Lark Mini and Lark Sport on price",
                                              title, owners, ["price"]),
        }
        assert capture_evidence(page, store, step + 1, owners, ["price"]) == count
    assert len({row["id"] for row in store}) == 3
    assert len({row["content_fingerprint"] for row in store}) == 2


def test_identical_boilerplate_does_not_become_distinct_by_title():
    store = []
    for step, name in enumerate(("Alpha", "Beta", "Gamma")):
        chunk = {"heading": name, "quote": "Product information is subject to availability.", "entities": []}
        page = {"url": "https://products.example/view", "title": name, "research_chunks": [chunk]}
        capture_evidence(page, store, step + 1, [], ["Product information"])
    assert len(store) == 1


def row(name, amount, *, horizontal=False):
    key = name if horizontal else "Price"
    return {"quote": f"{key} {amount}", "table_label": key, "table_value": amount,
            "row": True, "table_header": "Price" if horizontal else "",
            "table_owner": "" if horizontal else name, "extraction_method": "rendered_dom",
            "source_title": "Index" if horizontal else name, "heading": "Details",
            "step_id": 1, "url": "https://products.example/show"}


@pytest.mark.parametrize("horizontal", [True, False])
@pytest.mark.parametrize("other,amount,conflict", [
    ("Tropic", "€5", True), ("Tropic", "€42.00", False), ("Tropic", "$42", True),
    ("Orbit", "€5", False), ("Tropic Pro", "€41", False),
])
def test_two_cell_observations_compare_only_corresponding_fields(horizontal, other, amount, conflict):
    rows = {"a": row("Tropic", "€42", horizontal=horizontal),
            "b": row(other, amount, horizontal=horizontal)}
    assert disputed({str(i): r for i,r in enumerate(rows.values())}) is conflict


def test_table_field_and_colon_form_of_same_subject_conflict():
    a = row("Tropic", "€42")
    b = {"quote": "Price: €5", "heading": "Tropic", "step_id": 4, "extraction_method": "rendered_dom"}
    assert disputed({"0":a, "1":b})
    assert disputed({"0":b, "1":a})


@pytest.mark.parametrize("layout", ["horizontal", "vertical", "colon"])
@pytest.mark.parametrize("quote,conflict", [
    ("Tropic costs €33.", True),
    ("The price of Tropic is €32.", True),
    ("Tropic does not cost €42.", True),
    ("Tropic does not cost €35.", False),
    ("Tropic costs €42.00.", False),
    ("Tropic costs €39 per month.", False),
    ("Tropic costs €39 in Milan.", False),
    ("Tropic costs €39 in 2018.", False),
    ("Tropic was priced at €39.", False),
    ("Tropic Pro costs €39.", False),
    ("Tropic saves €39.", False),
    ("Tropic costs $39.", False),
])
def test_direct_field_disputes_prose_in_either_order(layout, quote, conflict):
    a = row("Tropic", "€42", horizontal=layout == "horizontal")
    if layout == "colon":
        a = {"quote": "Price: €42", "heading": "Tropic", "extraction_method": "rendered_dom"}
    b = {"quote": quote, "extraction_method": "rendered_dom", "heading": "Catalog"}
    assert disputed({"0": a, "1": b}) is conflict
    assert disputed({"0": b, "1": a}) is conflict


@pytest.mark.parametrize("field,quote,conflict", [
    ("Monthly cost: £35", "Tropic costs £40 per month.", True),
    ("Monthly cost: £35", "Tropic costs £40 per year.", False),
    ("Price (per month): £35", "Tropic costs £40 per month.", True),
    ("Cost (per week): £35", "Tropic costs £40 per month.", False),
    ("Cost (per quarter): £35", "Tropic costs £40 per quarter.", True),
    ("Cost (per day): £35/week", "Tropic costs £40 per day.", False),
    ("Cost (GBP): £35", "Tropic costs £40.", True),
    ("Cost (EUR): £35", "Tropic costs £40.", False),
    ("Cost (including tax): £35", "Tropic costs £40.", False),
    ("Cost (weekly) (GBP): £35", "Tropic costs £40 per week.", True),
    ("Current monthly cost: £35", "Tropic costs £40.", False),
    ("Weekly price: £35/month", "Tropic costs £40 per month.", False),
    ("Shipping cost: £35", "Tropic costs £40.", False),
    ("Height: 234 cm", "Tropic is 2.34 m tall.", False),
    ("Height: 234 cm", "Tropic is 3 m tall.", True),
    ("Height: 234 cm", "Tropic is 3 m wide.", False),
    ("Weight: 65 kg", "Tropic weighs 80000 g.", True),
    ("Weight: 65 kg", "Tropic weighs 65000 g.", False),
    ("Weight: 65 kg maximum", "Tropic weighs 80 kg.", False),
    ("Price: 42 kg", "Tropic costs €39.", False),
])
def test_only_comparable_measurements_can_dispute_prose(field, quote, conflict):
    a = {"quote": field, "heading": "Tropic", "extraction_method": "rendered_dom"}
    b = {"quote": quote, "extraction_method": "rendered_dom", "heading": "Catalog"}
    assert disputed({"0": a, "1": b}) is conflict
    assert disputed({"0": b, "1": a}) is conflict


@pytest.mark.parametrize("other,conflict", [
    ("Weight: 5000 g", False),
    ("Weight: 5001 g", True),
    ("Weight: 5000", True),
    ("Weight: 5 kg excluding battery", True),
])
def test_same_dimension_and_amount_across_scales(other, conflict):
    a = {"quote": "Weight: 5 kg", "heading": "Gable", "extraction_method": "rendered_dom"}
    b = {**a, "quote": other}
    assert disputed({"0": a, "1": b}) is conflict
    assert disputed({"0": b, "1": a}) is conflict


@pytest.mark.parametrize("other,conflict", [
    ("€35 per year", False), ("€35/month", True), ("€32/month", False),
    ("€32 per day", False), ("€35", True), ("$32/month", True),
])
def test_explicit_periods_distinguish_prices(other, conflict):
    a = row("Tropic", "€32/month")
    b = row("Tropic", other, horizontal=True)
    assert disputed({"0": a, "1": b}) is conflict
    assert disputed({"0": b, "1": a}) is conflict
