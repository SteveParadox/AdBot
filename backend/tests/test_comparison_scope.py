"""A matching number, unit and shared subject token do not prove a comparison."""
import pytest

from app.research.comparison import comparison_number_supported
from app.research.graph import Observations


@pytest.mark.parametrize("left,right,valid", [
    ("Morrow costs £7.", "Neon costs £4.", True),
    ("Morrow was priced at £7.", "Neon costs £4.", False),
    ("Morrow was priced at £7.", "Neon was priced at £4.", False),
    ("Morrow Plus costs £7.", "Neon costs £4.", False),
    ("Morrow sells for £7.", "Neon saves £4.", False),
    ("The price of Morrow is £7.", "Neon earns £4.", False),
    ("The price of Morrow is £7.", "The cost of Neon is £4.", True),
    ("Morrow costs £7 in Wales.", "Neon costs £4 in Canada.", False),
    ("Morrow costs £7 for staff.", "Neon costs £4 for staff.", False),
    ("Morrow's adapter costs £7.", "Neon's stand costs £4.", False),
    ("Shipping for Morrow costs £7.", "Neon costs £4.", False),
    ("Morrow is priced at £7.", "Neon's price is £4.", True),
    ("Morrow weighs 7 kg.", "Neon weighs 4 kg.", False),
])
def test_price_claim_binds_the_complete_operand(left, right, valid):
    for claim in ("Morrow costs £3 more than Neon.", "Morrow costs 75% more than Neon.",
                  "Neon is cheaper than Morrow."):
        assert comparison_number_supported(claim, [right, left]) is valid


@pytest.mark.parametrize("claim,left,right,valid", [
    ("Peak is 6 m higher than Fell.", "Peak is 9 m high.", "Fell is 3 m tall.", True),
    ("Peak is 6 m higher than Fell.", "Peak is 9 m wide.", "Fell is 3 m tall.", False),
    ("Peak is 6 m higher than Fell.", "Peak is 9 m long.", "Fell is 3 m long.", False),
    ("Peak weighs 6 kg more than Fell.", "Peak carries 9 kg.", "Fell weighs 3 kg.", False),
    ("Peak weighs 6 kg more than Fell.", "Peak weighs 9 kg.", "The weight of Fell is 3 kg.", True),
    ("Peak weighs 6 kg more than Fell.", "Peak weighs 9 kg.", "Fell's case weighs 3 kg.", False),
    ("Peak costs £6 more than Fell in Spain.", "Peak costs £9 in Spain.", "Fell costs £3 in Spain.", True),
    ("Peak costs £6 more than Fell in Spain.", "Peak costs £9 in Italy.", "Fell costs £3 in Italy.", False),
    ("Peak charges £6 more than Fell.", "Peak charges £9.", "Fell charges £3.", True),
    ("A costs £6 more than B.", "A costs £9.", "B costs £3.", True),
    ("Peak carries 6 kg more than Fell.", "Peak carries 9 kg.", "Fell carries 3 kg.", True),
    ("Peak carries 6 kg more than Fell.", "Peak carries 9 kg.", "Fell weighs 3 kg.", False),
])
def test_dimension_and_scope_are_distinct_from_units(claim, left, right, valid):
    assert comparison_number_supported(claim, [left, right]) is valid


@pytest.mark.parametrize("measurement,other,contrary", [
    ("Ferry costs $17.", "Ferry price is $8.", True),
    ("Ferry costs $17.", "Ferry is priced at $8.", True),
    ("Ferry costs $17.", "Ferry's current price is $8.", True),
    ("Ferry costs $17.", "Ferry currently costs $8.", True),
    ("Ferry costs $17.", "Correction: Ferry costs $8.", True),
    ("Ferry costs $17.", "Correction: Ferry costs $8 in 2017.", False),
    ("Ferry costs $17.", "Ferry does not cost $17.", True),
    ("Ferry costs $17.", "Ferry is not priced at $17.", True),
    ("Ferry costs $17.", "Ferry does not cost $8.", False),
    ("Ferry costs $17.", "Ferry's discounted price is $8.", False),
    ("Ferry costs $17 monthly.", "Ferry's weekly price is $8.", False),
    ("Ferry costs $17 monthly.", "Ferry's monthly price is $8.", True),
    ("Lift weighs 3 kg.", "The weight of Lift is 2800 g.", True),
    ("Lift weighs 3 kg.", "The weight of Lift is 3000 g.", False),
    ("Lift weighs 3 kg.", "The weight of Lift's base is 4 kg.", False),
    ("Lift weighs 3 kg.", "Lift doesn't weigh 3000 g.", True),
    ("Ferry costs $4 less than Coach.", "Coach is cheaper than Ferry.", True),
    ("Ferry is cheaper than Coach.", "Coach is costlier than Ferry.", False),
    ("Ferry is cheaper than Coach.", "Coach is cheaper than Ferry.", True),
    ("Ferry is cheaper than Coach.", "Coach was cheaper than Ferry.", False),
    ("Ferry is cheaper than Coach.", "Coach is cheaper than Ferry Plus.", False),
    ("Ferry is cheaper than Coach.", "Coach is cheaper than Ferry for seniors.", False),
])
def test_relation_counterevidence_preserves_value_polarity_time_and_scope(measurement, other, contrary):
    for a, b in ((measurement, other), (other, measurement)):
        assert bool(Observations({"x": {"quote": b}}).contrary(a)) is contrary
