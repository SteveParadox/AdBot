"""Independent review of linked scalar eligibility and publication. No external services."""

import pytest
from app.agent.adaptive.requirements import compile_request
from test_adaptive_outline import article, complete, label_accepted, detail, page, n

spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
base = "This robot has a green chassis."


def evaluate(note, origin, anchor=base, value="15 g"):
    text = {"before": note + " " + anchor, "after": anchor + " " + note}.get(origin, anchor)
    doc = page(article(text=text))
    profile = (
        page(n("dl", n("dt", "Mass"), n("dd", value)), n(origin, note), title="Cobalt", suffix="cobalt", step=2)
        if origin not in ("before", "after")
        else detail(("Mass", value))
    )
    return (complete(spec, doc, profile), label_accepted(spec, doc, profile))


positive = [
    ("after", "The linked record describes the same item.", True),
    ("after", "The linked record measures the same item.", True),
    ("after", "A frame holds the motor.", True),
    ("after", "The guard has a separate handle.", True),
    ("after", "The case has a different finish.", True),
    ("after", "The hinge holds the lid.", True),
    ("after", "The lid covers a vent.", True),
    ("after", "The guard has a width of 13 cm.", False),
    ("after", "The page measures Cobalt.", False),
    ("after", "The page measures this robot.", False),
    ("after", "The linked record describes this item.", False),
    ("after", "The editor verifies that report.", False),
    ("before", "The hinge holds the lid.", False),
    ("aside", "The name should be Cobalt.", True),
    ("aside", "The record is for Cobalt.", True),
    ("aside", "The name is Cobalt.", True),
    ("aside", "The page measures Cobalt.", True),
]


@pytest.mark.parametrize("origin,note,training", positive)
def test_control(origin, note, training):
    assert evaluate(note, origin) == (True, training)


listing = [
    "The withdrawn record describes this item.",
    "The rejected record describes this item.",
    "The discarded record describes this item.",
    "The retracted record describes this item.",
    "The disputed record describes this item.",
    "The outdated profile describes this item.",
    "The archived profile is for this item.",
    "The falsified record is for this item.",
    "The fabricated record is for this item.",
    "The forged report confirms that statement.",
    "The editor questions that report.",
    "The editor doubts that report.",
    "The editor denies that report.",
    "The editor retracts that report.",
    "The editor disputes that report.",
    "The editor contests that report.",
    "A note corrects that statement.",
    "The editor changes the label.",
    "The editor removes the label.",
    "The editor replaces the label.",
    "The editor rejects the label.",
    "The editor hides the correction.",
    "The editor removes the warning.",
    "The source excludes this robot.",
    "The page misidentifies this robot.",
    "The page overlooks this robot.",
    "The profile omits this item.",
    "The record contradicts this item.",
    "The page doubts this item.",
    "The record is for another robot.",
    "The page describes a model of this robot.",
    "The page describes Cobalt II.",
    "The name is Magenta.",
    "It does not exist.",
    "It does not qualify.",
    "It does not belong.",
    "It does not match.",
    "The label is false.",
    "The label is wrong.",
    "The label is incorrect.",
    "The label is outdated.",
    "The label is inaccurate.",
    "The title is wrong.",
    "The heading is wrong.",
    "The description is false.",
    "The description is inaccurate.",
    "The statement is false.",
    "The identification is wrong.",
    "The guard has a mass of 34 g.",
    "The guard has a width of 13 g.",
]


@pytest.mark.parametrize("note", listing)
def test_adjacent(note):
    assert evaluate(note, "after") == (False, False)


profile = [
    "The record excludes Cobalt.",
    "The record rejects Cobalt.",
    "The page omits Cobalt.",
    "The source disowns Cobalt.",
    "The profile replaces Cobalt.",
    "The record misidentifies Cobalt.",
    "The record never describes Cobalt.",
    "The profile does not describe Cobalt.",
    "The profile is not for Cobalt.",
    "The disputed profile describes Cobalt.",
    "The archived profile describes Cobalt.",
    "The name is not Cobalt.",
    "The name is Magenta.",
    "The name might be Cobalt.",
    "The name may be Cobalt.",
    "The name could be Cobalt.",
    "The name should be Magenta.",
    "The name was Cobalt.",
    "The name was formerly Cobalt.",
    "The name is probably Cobalt.",
    "The name possibly is Cobalt.",
    "The name allegedly is Cobalt.",
    "The name probably should be Cobalt.",
    "The name is no longer Cobalt.",
    "The item is now called Magenta.",
    "Now called Magenta.",
    "Renamed to Magenta.",
    "Correction: Magenta.",
    "Use Magenta instead.",
    "The heading is wrong.",
    "The label is incorrect.",
    "This is not a robot.",
    "Cobalt is not a robot.",
    "Cobalt is a replica.",
    "This is actually for Magenta.",
    "This is actually for another item.",
    "The record is for Magenta.",
    "The page describes another robot.",
    "The page describes another item.",
    "The record is for Cobalt II.",
    "The measurement is disputed.",
    "The measurement should be 22 g.",
    "The mass is now 22 g.",
    "The correct value is 18 g.",
    "The figure is tentative.",
    "These numbers are estimates.",
    "All values are tentative.",
    "Ignore this figure.",
    "Ignore all data.",
]


@pytest.mark.parametrize("note", profile)
def test_profile(note):
    assert evaluate(note, "aside") == (False, False)


@pytest.mark.parametrize(
    "anchor", ["The robot has a green chassis.", "Cobalt is a robot.", "This robot is called Cobalt."]
)
@pytest.mark.parametrize(
    "note",
    [
        "The profile excludes Cobalt.",
        "It is named Magenta.",
        "The profile is for Magenta.",
        "The page contradicts this robot.",
        "The name should be Magenta.",
        "It does not exist.",
        "This is only a replica.",
    ],
)
def test_alt_anchor(note, anchor):
    assert evaluate(note, "after", anchor) == (False, False)


@pytest.mark.parametrize(
    "note",
    [
        "The seller withdraws the product.",
        "The maker withdraws the machine.",
        "The author withdraws the article.",
        "The editor erases the data sheet.",
        "The editor corrupts the data table.",
        "The editor deletes the table.",
        "The auditor exposes the forgery.",
        "The sheet has a fake label.",
        "The box has a fake label.",
        "The box has a fictitious label.",
        "The box has a bogus tag.",
        "The source overlooks Cobalt.",
        "The profile overlooks the same item.",
        "The page forecasts this item.",
        "The page predicts this item.",
        "The page approximates this item.",
    ],
)
def test_ambiguous_predicates(note):
    assert evaluate(note, "after") == (False, False)


@pytest.mark.parametrize(
    "note",
    [
        "Cobalt now goes by Magenta.",
        "Cobalt now called Magenta.",
        "Cobalt changed its name to Magenta.",
        "Magenta instead of Cobalt.",
        "Unverified measurement.",
        "Do not trust this measurement.",
        "Disregard this profile.",
        "The table belongs to another model.",
        "These figures refer to Magenta.",
        "All figures for Magenta.",
        "For another robot.",
        "Correction: 27 g.",
        "Correction: 0.027 kg.",
        "Correction: 27 grams.",
        "Correction: 0.027 kilograms.",
        "Revised weight: 23 grams.",
        "The listed weight understates the true weight.",
    ],
)
def test_profile_alias(note):
    assert evaluate(note, "aside") == (False, False)


@pytest.mark.parametrize(
    "note",
    [
        "The record excludes Cobalt.",
        "Cobalt now goes by Magenta.",
        "Do not trust this measurement.",
        "For another robot.",
        "Correction: 12 g.",
        "Correction: 12 grams.",
    ],
)
def test_false_exclusion(note):
    assert evaluate(note, "aside", value="28 g") == (False, False)


@pytest.mark.parametrize(
    "anchor", ["The robot has a green chassis.", "Cobalt is a robot.", "This robot is called Cobalt.", base]
)
@pytest.mark.parametrize("value", ["15 g", "28 g"])
def test_undisputed(anchor, value):
    # An empty answer cannot meet the quantity obligation. The negative label is valid.
    assert evaluate("", "after", anchor, value) == (value == "15 g", True)


def test_existing_control():
    assert evaluate("The right name should be Cobalt.", "aside") == (True, True)


@pytest.mark.parametrize(
    "note",
    [
        "The article excludes the machine.",
        "The document excludes the machine.",
        "The manual excludes the machine.",
        "The catalog excludes the machine.",
        "The sheet excludes the machine.",
        "The table excludes the machine.",
        "The website withdraws the product.",
        "The catalog withdraws the product.",
        "The author withdraws the data sheet.",
        "The author deletes the measurement table.",
        "The box has a counterfeit seal.",
        "The label has a bogus number.",
        "The box has a fake tag.",
        "The seal has a fake stamp.",
        "The case has a counterfeit mark.",
        "The profile overlooks this item.",
        "The linked record overlooks the same item.",
    ],
)
def test_secondary(note):
    assert evaluate(note, "after") == (False, False)


@pytest.mark.parametrize(
    "note",
    [
        "New designation: Magenta.",
        "Cobalt renamed Magenta.",
        "Cobalt changed to Magenta.",
        "Cobalt now answers to Magenta.",
        "Cobalt withdrawn.",
        "Cobalt discontinued.",
        "Reassigned to Magenta.",
        "For Magenta.",
        "Cobalt or Magenta.",
        "This applies to another unit.",
        "Results for a different item.",
        "Figures belong to a different model.",
        "Preliminary data.",
        "Data pending review.",
        "Unverified data.",
        "Weight unknown.",
        "Weight disputed.",
        "Unconfirmed estimate.",
        "Correction: 27 grammes.",
        "Correction: 1 oz.",
        "Now twenty eight grams.",
        "Actual weight unavailable.",
        "This item weighs more than indicated.",
        "Do not use this value.",
        "Do not rely on this profile.",
        "Discard this measurement.",
        "Ignore all measurements.",
    ],
)
def test_implicit_objection(note):
    assert evaluate(note, "aside") == (False, False)


@pytest.mark.parametrize(
    "note",
    [
        "The record excludes Cobalt.",
        "For another robot.",
        "Renamed to Magenta.",
        "Correction: 27 grams.",
        "Unverified measurement.",
    ],
)
def test_footer(note):
    assert evaluate(note, "footer") == (False, False)
