"""Verified literal lookup across field tables with unrelated subjects as controls."""

from playwright.async_api import async_playwright
import pytest

from app.agent.research import READ_RESEARCH, capture_evidence, ranked_chunks
from app.agent.review_protocol import provenance
from app.research.coverage import coverage_gaps
from test_factual_obligations import fixture


def observed(label, value, *, owner="Maple Beacon", heading="Technical details"):
    return dict(table_label=label, table_value=value, table_owner=owner,
                heading=heading, row=True, source_title="Maple Beacon | Handbook",
                extraction_method="rendered_dom")


def covered(question, *observations):
    claims, rows = fixture(*[" ".join([row["table_label"], row["table_value"]]) for row in observations])
    for row, fields in zip(rows.values(), observations, strict=True):
        row.update(fields)
    return not coverage_gaps(question, [], claims, rows)


@pytest.mark.parametrize("name,value,expected", [
    ("Cost", "€37", True), ("Cost (weekly)", "€37", True),
    ("Cost", "€37 to €60", False), ("Shipping cost", "€37", False),
    ("Fee", "€37", False), ("Cost", "after €37 discount", False),
    ("Cost", "2019", False), ("Cost", "€2 per shipment", False),
])
def test_currency_belongs_to_the_named_field_only(name, value, expected):
    question = "What is the displayed cost of Maple Beacon? Cite your source."
    assert covered(question, observed(name, value)) is expected


@pytest.mark.parametrize("key,value,expected", [
    ("Condition", "In reserve (14 remaining)", True),
    ("Condition", "In reserve (14 sold)", False),
    ("Condition", "In reserve (14 requests)", False),
    ("Condition", "In reserve (previously 14)", False),
    ("Condition", "Held (14 available)", False),
    ("Condition", "In reserve (about 14)", False),
    ("Condition", "In reserve (14 remaining) with 2 orders", False),
    ("Condition", "In reserve (14 remaining) on 3 June", False),
])
def test_count_follows_its_condition_and_record(key, value, expected):
    question = "What is the serial for Maple Beacon and how many units are in reserve?"
    serial = observed("Serial", "L88")
    count = observed(key, value)
    assert covered(question, serial, count) is expected
    assert not covered(question, serial)
    assert not covered(question, count)
    assert not covered(question, serial, dict(count, table_owner="Emerald Beacon"))
    assert not covered(question.replace("units", "people"), serial, count)


@pytest.mark.parametrize("name,value,expected", [
    ("center()", "Weighted center of samples.", True),
    ("center(values)", "Weighted center of samples.", True),
    ("center", "Weighted center of samples.", False),
    ("center()", "Unweighted center of samples.", False),
    ("center()", "Tests whether the weighted center of samples is zero.", False),
    ("center()", "Does not compute the weighted center of samples.", False),
    ("center()", "Range of samples.", False),
])
def test_documented_callable_directly_denotes_the_result(name, value, expected):
    question = "According to the chart, which method computes the weighted center of samples? Cite the page."
    row = observed(name, value, owner="", heading="Reference")
    assert covered(question, row) is expected
    assert not covered(question, dict(row, row=False))
    assert not covered(question, dict(row, extraction_method="json_ld"))


def test_table_cell_context_changes_the_provenance_receipt():
    row = observed("Serial", "L88")
    assert provenance(row) != provenance(dict(row, table_header="Output"))
    for field in ("table_owner", "table_label", "table_value"):
        assert provenance(row) != provenance(dict(row, **{field: ""}))


@pytest.mark.parametrize("field", [
    dict(table_owner="", heading="Maple Beacon"),
    dict(table_owner="Maple Beacon XL", source_title="Maple Beacon XL"),
    dict(table_owner="Beacon Maple", source_title="Beacon Maple"),
    dict(table_label="Price (Elm Beacon)"), dict(table_label="Price (deprecated)"),
])
def test_inherited_heading_and_unrelated_qualifiers_cannot_establish_ownership(field):
    assert not covered("What is the price of Maple Beacon?", {**observed("Price", "$17"), **field})


def test_interpret_a_column_by_its_declared_role():
    question = "Which routine produces the area of a circle?"
    field = observed("area(radius)", "Area of a circle.", owner="")
    assert covered(question, dict(field, table_header="Return value"))
    for header in ("Argument", "Parameters", "Does not return", None):
        assert not covered(question, dict(field, table_header=header))


def test_explicit_foreign_count_is_not_a_quantity_of_the_primary_record():
    goal = "What is the cost of Maple Beacon? How many items are in reserve?"
    cost = observed("Cost", "$17")
    assert covered(goal, cost, observed("Status", "In reserve (8 available)"))
    assert not covered(goal, cost, observed("Orchid Beacon availability", "In reserve (8 available)"))
    assert covered(goal, cost, observed("Maple Beacon reserve", "In reserve (8 available)"))
    assert not covered(goal, cost, observed("Maple Beacon reserve", "No longer in reserve (8 available)"))


@pytest.mark.parametrize("field,amount,valid", [
    ("Price (CAD)", "$11", True), ("Price (EUR)", "$11", False),
    ("Price (USD)", "£11", False), ("Price (GBP)", "£11", True),
    ("Price (GBP)", "12", False), ("Price (per day)", "€17", True),
    ("Price (prior)", "$22", False), ("Price (replacement)", "$13", False),
])
def test_basis_consistency(field, amount, valid):
    assert covered("What is the price of Maple Beacon?", observed(field, amount)) is valid


@pytest.mark.parametrize("requested,name,amount,valid", [
    ("monthly", "Price (monthly)", "$24", True),
    ("monthly", "Price", "£14 per month", True),
    ("monthly", "Monthly price", "€12", True),
    ("weekly", "Price (per week)", "€14", True),
    ("yearly", "Annual price", "€140", True),
    ("", "Price", "$22/month", True),
    ("monthly", "Price", "$75", False),
    ("annual", "Price", "$22/month", False),
    ("annual", "Price (monthly)", "$22", False),
    ("", "Price (monthly)", "$121 per year", False),
    ("", "Total price", "$22 per day", False),
    ("", "Price", "$22 per case", False),
    ("", "Price", "$22 last month", False),
])
def test_period_constraints_are_local_to_the_declared_price(requested, name, amount, valid):
    question = f"What is the {requested} price of Maple Beacon?"
    assert covered(question, observed(name, amount)) is valid


@pytest.mark.parametrize("header,valid", [
    ("Price", True), ("Price (daily)", True), ("Deposit price", False),
    ("Previous price", False), ("Replacement", False), ("Fee", False),
])
def test_two_column_lookup_binds_value_to_column_name(header, valid):
    row = dict(observed("Maple Beacon", "$22", owner=""), table_header=header)
    assert covered("What is the price of Maple Beacon?", row) is valid
    assert not covered("What is the price of Beacon Maple?", row)


@pytest.mark.browser
async def test_visible_primary_owner_is_bound_to_single_record_not_neighboring_tables():
    first = "<tr><th>Serial</th><td>L88</td></tr>"
    second = "<tr><th>Cost</th><td>€37</td></tr>"
    goal = "What is the listed cost of Maple Beacon?"
    html = ("<title>Maple Beacon | Reference</title><article><h1>Maple Beacon</h1>"
            f"<h2>Details</h2><table>{first}{second}</table></article>")
    cases = [
        (html, True),
        (html.replace("Details", "Emerald Beacon"), False),
        (html.replace("<article>", "<article><h1>Emerald Beacon</h1>"), False),
        (html.replace("<title>Maple", "<title>Emerald"), False),
        (html.replace("<h1>", "<h1 hidden>"), False),
        (html.replace("<table>", "<table><caption>Emerald Beacon</caption>"), False),
        (html.replace("<table>", "<table><caption>Maple Beacon</caption>"), True),
        (html.replace("<table>", "<table><caption hidden>Maple Beacon</caption>"), False),
        (html.replace("<table>", "<section><table>").replace("</table>", "</table></section>"), False),
        (html.replace("<table>", "<table aria-label='Other record'>"), False),
        (html.replace("<table>", "<table></table><table>"), False),
        (html.replace("<td>€37", "<td><span aria-hidden='true'>not</span>€37"), False),
        (html.replace("<th>Cost", "<th colspan=2>Cost"), False),
    ]
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda route: route.abort())
            for content, expected in cases:
                await page.set_content(content)
                chunks = await page.evaluate(READ_RESEARCH, ["maple", "cost"])
                title = await page.title()
                ranked = ranked_chunks(chunks, goal, title, criteria=[goal], prefer_fields=True)
                evidence = []
                capture_evidence(dict(title=title, research_chunks=ranked, url="https://archive.example/item"),
                                 evidence, 101, [], [goal])
                cost = [row for row in evidence if row.get("table_label") == "Cost" and row.get("table_owner")]
                assert bool(cost) is expected, content
                if expected:
                    assert cost[0]["quote"] == "Cost €37" and cost[0]["table_owner"] == "Maple Beacon"
                    assert covered(goal, cost[0])
        finally:
            await browser.close()

