"""A literal dimension is qualified by both the label and the observed subject."""
from decimal import Decimal

import pytest

from app.agent.field_review import Observation
from app.research.coverage import coverage_gaps, passages
from app.research.measurement_frame import canonical_quantity

DEVICE = "Vale Module 19"


def source(label, value, layout="colon"):
    row = {"heading": DEVICE, "source_title": DEVICE, "quote": f"{label}: {value}", "id": "reading",
           "extraction_method": "rendered_dom"}
    if layout == "vertical":
        row.update(row=True, table_label=label, table_value=value, table_owner=DEVICE, quote=f"{label} {value}")
    if layout == "horizontal":
        row.update(row=True, table_label=DEVICE, table_value=value, table_header=label, quote=f"{DEVICE} {value}",
                   source_title="Data", heading="Results")
    return row


def accepted(label, row, subject=DEVICE):
    assertions = [{"text": row["quote"], "evidence_ids": ["reading"]}]
    return not coverage_gaps(f"What is the {label} of {subject}?", [], assertions, {"reading": row})


@pytest.mark.parametrize("layout", ["colon", "vertical", "horizontal"])
@pytest.mark.parametrize(("label", "valid", "invalid"), [
    ("Panel width", "1.24 m", "4 kg"),
    ("Wall thickness", "15 mm", "1 minute"),
    ("Assembly height", "72 inches", "12 metres/hour"),
    ("Operating frequency", "40 MHz", "40 kg"),
    ("Dry weight", "2.5 kg", "450 W"),
    ("Tube length", "4 feet", "15 months"),
    ("Calibration duration", "5 hours", "3 volts"),
    ("Electrical power input", "65 W", "1.2 liters"),
    ("Container volume", "0.8 litres", "0.8 kWh"),
    ("Core depth", "1 yard", "12 cm or 15 cm"),
])
def test_exact_property_owner_and_dimension_required(label, valid, invalid, layout):
    field = source(label, valid, layout)
    assert accepted(label, field)
    assert not accepted(label, field, DEVICE + " Pro")
    assert not accepted(label, source(label, invalid, layout))


@pytest.mark.parametrize("layout", ["colon", "vertical", "horizontal"])
def test_qualifying_scope_never_fills_the_unqualified_question(layout):
    assert not accepted("height", source("Frame height", "3 m", layout))
    assert not accepted("Frame height", source("Height", "3 m", layout))
    assert not accepted("Controller height", source("Frame height", "3 m", layout))


@pytest.mark.parametrize(("value", "amount"), [
    ("4 m", "4"), ("900 m", "900"), ("1.24 m", "1.24"), ("1 200 m", "1200"),
])
def test_numeric_owner_does_not_join_or_strip_the_value_cell(value, amount):
    reading = source("Tube length", value, "horizontal")
    _, (part,) = passages({"reading": reading})["reading"]
    assert part.measures == {("m", Decimal(amount))}


@pytest.mark.parametrize(("first", "second", "expected"), [
    ("1.24 m", "9.24 m", ["corroboration"]),
    ("72 inches", "72 inches", []),
    ("4 feet", "5 feet", ["corroboration"]),
])
def test_table_corroboration_compares_entire_cell_under_numbered_owner(first, second, expected):
    readings = {key: dict(source("Tube length", value, "horizontal"), id=key)
                for key, value in (("left", first), ("right", second))}
    claims = [{"text": r["quote"], "evidence_ids": [key]} for key, r in readings.items()]
    assert coverage_gaps(
        f"What is the Tube length of {DEVICE}? Cite two independent sources.",
        [], claims, readings, lineages={"left": "a", "right": "b"},
    ) == expected


@pytest.mark.parametrize(("unit", "scale"), [
    ("ft", "0.3048"), ("inch", "0.0254"), ("yard", "0.9144"), ("mile", "1609.344")
])
def test_defined_linear_scale_is_exact_even_beyond_decimal_context(unit, scale):
    quantity = Decimal("100000000000000000000000000000001")
    normalized, value = canonical_quantity(unit, quantity)
    assert normalized == "m"
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec = 60
        assert value == quantity * Decimal(scale)


def test_numerical_contradiction_keeps_case_sensitive_si_prefix_and_exact_scale():
    def field(label, amount):
        return Observation.snapshot(source(label, amount))
    assert field("Operating power", "20 mW").disagrees(field("Operating power", "20 MW"))
    assert not field("Height", "3 ft").disagrees(field("Height", "91.44 cm"))
    assert field("Height", "3 ft").disagrees(field("Height", "91 cm"))
    assert not field("Screen height", "3 ft").disagrees(field("Screen height", "91.44 cm"))
    assert not field("Screen height", "3 ft").disagrees(field("Stand height", "9 ft"))
