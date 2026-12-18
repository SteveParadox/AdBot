"""Contrast what is denied with the subject of the statement.

A non-conflicting description remains subject to every other membership gate.
"""
import pytest

from app.agent.membership import evaluate
from app.agent.membership_signals import read


def reading(subject, paragraph):
    return read({"subject": subject, "name": "Orchard", "description": paragraph}, subject)


@pytest.mark.parametrize("subject,text", [
    ("delivery services", "Delivers meals to homes. Delivery is available without a subscription."),
    ("clock repair", "We restore clocks without subcontractors. Clocks are returned by courier."),
    ("alpine guides", "We guide walks through the mountains. You can book walks without a deposit."),
    ("forest maps", "We produce maps for remote areas. Our maps are drawn without paid sponsorship."),
    ("packing equipment", "The machine packs and seals bags. It works on bags without needing compressed air."),
    ("office space", "Rent office space by the hour. Each office is available without an annual agreement."),
    ("ceramic printing", "We print logos on dishes. Choose a printed logo instead of a transfer."),
    ("water analysis", "We test local water for contaminants. Our water reports are issued without delay."),
    ("sound equipment", "Amplifies voices for public events. Events use batteries instead of wall power."),
    ("school transport", "Children ride to school by bus. Each bus follows its route without a booking fee."),
    ("financial forecasts", "Projects monthly revenue for small firms. Revenue estimates exclude taxes."),
    ("waste collection", "We collect refuse on Mondays. The Monday service does not require a permit."),
    ("consulting services", "On-site audits for business clients. Our clients do not need to travel."),
    ("material handling", "Lifts metal sheets. Its motor works on sheets without the need for pneumatic power."),
])
def test_unrelated_condition_is_not_a_contradiction(subject, text):
    verdict = reading(subject, text)
    assert not verdict.conflict
    # The original description still reaches every uncertainty and support check.
    assert verdict.features["denial"] or verdict.features["limited_claim"] or verdict.features["assertion"]


@pytest.mark.parametrize("subject,text", [
    ("document scanners", "We supply document scanners. We do not supply scanners."),
    ("office space", "Rent office space by the hour. No office space is available."),
    ("ceramic printing", "Logos are printed on ceramic. Logos cannot be printed on ceramic."),
    ("book binding", "Bindings are repaired by hand. Binding repair is not provided."),
    ("river tours", "River tours run every week. These tours are no longer available."),
    ("delivery services", "We deliver meals to homes. We never deliver meals."),
    ("water analysis", "We test drinking water. No drinking water is tested."),
    ("shipping service", "Dispatch is included in every order. Dispatch is unsupported."),
    ("photographic prints", "Prints are included. Our listing says prints are excluded."),
    ("heating installations", "Our team installs heaters. It does not install any heaters."),
    ("patient transport", "We transport patients by air. Patients cannot be transported by air."),
    ("clock repair", "We provide clock repair. Replacement parts are sold without clock repair."),
    ("business audits", "We audit businesses. Our policy forbids performing audits."),
    ("online registration", "Participants can register online. This is not possible."),
    ("outdoor courses", "Classes are held outdoors. Classes have moved indoors instead."),
    ("battery replacement", "We replace batteries. No replacement is provided for the batteries."),
    ("laser calibration", "Lasers are calibrated here. Lasers are never calibrated here."),
    ("survey instruments", "We supply survey instruments. The shop sells cases instead of instruments."),
])
def test_disputed_scope_is_never_treated_as_ordinary_positive_evidence(subject, text):
    row = {"subject": subject, "name": "Orchard", "description": text}
    verdict = reading(subject, text)
    assert verdict.conflict or verdict.excluded or verdict.needs_detail
    assert evaluate([row], use_installed=False)[0]["prediction"] != "match"
