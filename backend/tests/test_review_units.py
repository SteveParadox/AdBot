"""Counterevidence across commensurate SI units preserves the rest of the proposition."""
import pytest

from app.research.graph import Observations


@pytest.mark.parametrize("claim, observation, disputed", [
    ("The canister holds 24 kg.", "The canister holds 24 mg.", True),
    ("The canister holds 24 kg.", "The canister holds 24,000 grams.", False),
    ("The canister holds 24 kg.", "The canister holds 24 litres.", False),
    ("The canister holds 24 kg.", "The canister holds 24 grams per hour.", False),
    ("The canister holds 24 kg.", "The flask holds 24 mg.", False),
    ("The batch uses 35 g/day.", "The batch uses 35 mg per day.", True),
    ("The batch uses 35 g/day.", "The batch uses 35 mg per week.", False),
    ("The south ramp was 25 metres in 2021.", "The south ramp was 15 cm in 2021.", True),
    ("The south ramp was 25 metres in 2021.", "The south ramp was 15 cm in 2022.", False),
    ("The new span is 0.3 km.", "The new span is 30,000 centimetres.", False),
    ("The payload weighs 123456789012345678901234567891 g.",
     "The payload weighs 123456789012345678901234567892000 mg.", True),
])
def test_commensurate_measurements(claim, observation, disputed):
    evidence = {"cited": {"quote": claim}, "other": {"quote": observation}}
    assert Observations(evidence).contrary(claim) == ({"other": "different_value"} if disputed else {})
