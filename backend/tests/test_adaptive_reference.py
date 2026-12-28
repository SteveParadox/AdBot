"""Whole-sentence identity checks on disjoint nominal roles."""

import pytest

from app.agent.adaptive.logic import Status
from test_adaptive_nominal_roles import assess


@pytest.mark.parametrize(
    "text",
    [
        "Lava Bright is a field lamp.",
        "The Lava Bright field lamp has a brass shade.",
        "This Lava Bright field lamp has a metal cover.",
        "Our Lava Bright field lamp carries a solid handle.",
        "A field lamp, Lava Bright has a solid handle.",
        "A field lamp with a bright cover, Lava Bright has a solid handle.",
        "A field lamp for the deck, Lava Bright has a heavy base.",
        "A field lamp, Lava Bright carries a solid handle.",
        "A field lamp with a heavy base, Lava Bright carries a solid handle.",
        "Lava Bright, the field lamp, has a silver handle. Its base has a leather trim.",
        "This field lamp is Lava Bright. Its front has a clear plate.",
        "The field lamp is Lava Bright. It has a small lid.",
        "Lava Bright is a copper field lamp.",
        "Lava Bright is a copper field lamp with a new handle.",
        "Lava Bright is a stoneware field lamp with a heavy base.",
        "Lava Bright is the only field lamp with a switch.",
    ],
)
def test_explicit_named_role(text):
    answer = assess(text)
    assert answer.status == Status.SUPPORTED
    assert any(
        "Lava Bright" in text[e.start : e.end] and "field lamp" in text[e.start : e.end].casefold()
        for e in answer.findings[0].references
        if e.relation == "support"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Lava Bright is a field lamp sales brochure.",
        "The Lava Bright field lamp box has a handle.",
        "A field lamp, Lava Bright and a case are included.",
        "A field lamp, Lava Bright has not arrived.",
        "A field lamp with a lanyard, Lava Bright has a matching shade in the drawing.",
        "The Lava Bright field lamp prototype has a red switch.",
        "Lava Bright is an alleged field lamp.",
        "Lava Bright is a potential field lamp.",
        "Lava Bright is a fake field lamp.",
        "Lava Bright is an imaginary field lamp.",
        "Lava Bright is a model field lamp.",
        "Lava Bright is a former field lamp.",
        "Lava Bright is an example of a field lamp.",
        "Lava Bright is the only field lamp case.",
        "Lava Bright is a historic field lamp design with a switch.",
        "Lava Bright is the only field lamp in the sketch.",
        "Lava Bright is the name of a field lamp.",
        "Lava Bright is a copper field lamp in the story.",
        "Lava Bright is a copper field lamp accessory.",
        "This field lamp is Lava Bright. That description is wrong.",
        "This field lamp is Lava Bright. It has a fraudulent label.",
        "The Lava Bright field lamp has a square base, according to a debunked report.",
        "The Lava Bright field lamp has a light base. We used the wrong heading.",
        "Lava Bright, the field lamp, has a silver handle. That label refers to another item.",
        "The Lava Bright field lamp has yet to ship.",
        "The Lava Bright field lamp has become a desk toy.",
        "The Lava Bright field lamp has a switch only in the plans.",
        "The Lava Bright field lamp serves as a picture of the proposed unit.",
        "A field lamp, Lava Bright bought for the yard.",
        "A field lamp, Lava Bright has purchased for the yard.",
        "A field lamp, Lava Bright has seen one.",
        "Our Lava Bright field lamp has been discontinued.",
        "The Lava Bright field lamp was removed.",
        "If the Lava Bright field lamp has a brass shade we can finish this.",
        "Lava Bright is an unconfirmed field lamp.",
        "The Lava Bright field lamp our staff purchased broke.",
        "A field lamp for Lava Bright has a handle.",
        "An accessory for a field lamp, Lava Bright has a handle.",
    ],
)
def test_no_borrowed_type_or_disavowal(text):
    assert assess(text).status != Status.SUPPORTED


@pytest.mark.parametrize(
    "category,singular",
    [
        ("watering cans", "watering can"),
        ("music boxes", "music box"),
        ("fishing nets", "fishing net"),
        ("gas cans", "gas can"),
    ],
)
@pytest.mark.parametrize(
    "source",
    [
        "Lava Bright is a @.",
        "Lava Bright is a @ with a flat base.",
        "This @ has a handle.",
    ],
)
def test_category_head_can_also_be_a_function_word(source, category, singular):
    text = source.replace("@", singular)
    assert assess(text, feature=category, heading=category).status == Status.SUPPORTED


@pytest.mark.parametrize(
    "source",
    [
        "Watering can prevent wilting.",
        "Watering can help the plants.",
        "Lava Bright is a watering can cover.",
        "This watering can water a field.",
        "Lava Bright has a watering can with a heavy base.",
        "Lava Bright is for a watering can.",
        "This watering method can fill a pot.",
        "This watering can have a strange effect.",
        "The watering can has been withdrawn.",
        "A technician tests the watering can.",
        "Watering can be fun.",
        "An automatic watering timer can fill a bucket.",
    ],
)
def test_auxiliary_is_not_a_class(source):
    decision = assess(source, feature="watering cans", heading="Watering cans")
    assert decision.status != Status.SUPPORTED
