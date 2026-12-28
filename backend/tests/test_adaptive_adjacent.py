"""A bounded physical property has to be about the asserted subject."""

import pytest
from test_adaptive_outline import page, article, complete, label_accepted, detail
from app.agent.adaptive.requirements import compile_request


def outcome(text):
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    doc = page(article(text=text))
    linked = detail(("Mass", "15 g"))
    return complete(spec, doc, linked), label_accepted(spec, doc, linked)


@pytest.mark.parametrize(
    "adjacent",
    [
        "The red box is on a shelf.",
        "A small knob is on the side of the box.",
        "The back of the lid has a blue stripe.",
        "The handle is on the lid.",
        "The cover is in a glass frame.",
        "The rim has two holes.",
        "The crate has two brass handles.",
        "Its case has a blue lid.",
        "The lid is under the handle.",
        "The wooden frame has thick legs.",
        "The edge of the case is green.",
        "The ridge on the handle is small.",
        "Its silver rim is very thin.",
        "A purple line is on its lid.",
        "The two claws are on a single pin.",
        "The base of the case has two rails.",
        "The lid of the box is on the lower shelf.",
    ],
)
@pytest.mark.parametrize("reverse", [True, False])
def test_placement_is_separate_from_declaration(adjacent, reverse):
    claim = "Cobalt is a robot."
    text = adjacent + " " + claim if reverse else claim + " " + adjacent
    assert outcome(text)[0]


@pytest.mark.parametrize(
    "text",
    [
        "The status of the item is false.",
        "A picture of another robot is on the cover.",
        "The record on the page is false.",
        "The description is in dispute.",
        "The claim is in the record.",
        "The clerk has a correction.",
        "The lid of the box has a false inscription.",
        "The error on the card is small.",
        "The picture has two fictitious subjects.",
        "Its record has no authority.",
        "Its label has the wrong name.",
        "The identity is in dispute.",
        "The side of the case is marked for Vermilion.",
        "The label on the cover has two names.",
        "The weight is on a separate item.",
        "An incorrect mass is on the cover.",
        "The mass is on a label.",
        "The cover is on another item.",
        "The back of the box is different from the description.",
        "The account on the back is fake.",
        "The frame is in an imaginary world.",
        "Its metal core has the real mass.",
        "The second description on the box corrects the first.",
        "A story about the robot appears on a postcard.",
        "The entire product is made up.",
        "Its red box is in a planned release.",
        "The note on the package is not current.",
        "The unknown provenance is a concern.",
        "The name of the item is different.",
        "The label has the wrong subject.",
        "The desk in the diagram is hypothetical.",
        "Its history is a fiction.",
    ],
)
@pytest.mark.parametrize("reverse", [True, False])
def test_ambiguous_or_counterevidence_does_not_disappear(text, reverse):
    claim = "Cobalt is a robot."
    prose = text + " " + claim if reverse else claim + " " + text
    assert outcome(prose) == (False, False)


@pytest.mark.parametrize("form", ["called", "named"])
def test_title_and_prose_can_independently_corroborate_name_for_scalar_read(form):
    assert outcome(f"This robot is {form} Cobalt.") == (True, True)


@pytest.mark.parametrize(
    "form",
    [
        "This robot was called Cobalt.",
        "This robot is sometimes called Cobalt.",
        "This robot is named after Cobalt.",
        "This robot could be called Cobalt.",
        "This robot is called Cobalt II.",
        "This robot is called Cobalt. This label is disputed.",
        "This robot is called Vermilion.",
        "This component is called Cobalt.",
    ],
)
def test_named_is_neither_confirmation_nor_a_positive_label(form):
    assert outcome(form) == (False, False)
