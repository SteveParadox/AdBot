"""Challenge a separate physical relationship, an assertion and a profile link."""

import pytest

from app.agent.adaptive.requirements import compile_request
from test_adaptive_outline import article, complete, label_accepted, detail, page, n


def find():
    return compile_request("Find all robots with a mass of at most 21 g. Return their names.")


@pytest.mark.parametrize(
    "note, expected",
    [
        ("The hinge holds the lid.", True),
        ("A panel covers the valve.", True),
        ("The cap holds a metal screw.", True),
        ("The guard has a width of 12 cm.", True),
        ("The guard has a mass of 53 g.", False),
        ("The guard has a width of 12 g.", False),
        ("The guard has a width of X.", False),
        ("The guard has a width of 12.", False),
        ("The guard has a width of 4 cm or a mass of 35 g.", False),
        ("The guard directly covers a robot.", False),
        ("An editor removes the declaration.", False),
        ("A story covers the robot.", False),
        ("The lid has a wrong name.", False),
        ("The box has a fictitious label.", False),
        ("The guard has a disputed name.", False),
        ("The guard holds the correction.", False),
        ("A note denies that statement.", False),
        ("A note contradicts that statement.", False),
        ("A note refutes that statement.", False),
        ("A note questions that statement.", False),
        ("A note disputes that statement.", False),
        ("A note confirms that statement.", True),
        ("The editor verifies that report.", True),
        ("A page measures this robot.", True),
        ("The page measures Cobalt.", True),
        ("The page measures Vermilion.", False),
        ("The page measures Cobalt II.", False),
        ("The linked record describes this item.", True),
        ("The linked record describes the same item.", True),
        ("The linked record describes another item.", False),
        ("The linked record excludes the same item.", False),
        ("The linked record rejects the same item.", False),
        ("The record retracts this item.", False),
        ("The source withdraws Cobalt.", False),
        ("The source refutes Cobalt.", False),
        ("The source contradicts Cobalt.", False),
        ("The source replaces Cobalt.", False),
        ("The source invalidates Cobalt.", False),
        ("The page disputes this robot.", False),
    ],
)
def test_another_actor_is_not_necessarily_an_objection(note, expected):
    doc = page(article(text="This robot has a blue arm. " + note))
    spec = find()
    profile = detail(("Mass", "13 g"))
    assert complete(spec, doc, profile) is expected
    if not expected:
        assert not label_accepted(spec, doc, profile)


@pytest.mark.parametrize(
    "extra, expected",
    [
        ("The right name should be Cobalt.", True),
        ("The right name should be Cobalt II.", False),
        ("The name should not be Cobalt.", False),
        ("The identity should be Vermilion.", False),
        ("The name could be Cobalt.", False),
        ("The name could be Vermilion or Cobalt.", False),
        ("The name should be Vermilion instead of Cobalt.", False),
    ],
)
def test_identity_qualifier_never_supplies_an_identity(extra, expected):
    profile = page(
        n("dl", n("dt", "Mass"), n("dd", "14 g")), n("aside", extra), title="Cobalt", suffix="cobalt", step=2
    )
    spec = find()
    doc = page(article())
    assert (complete(spec, doc, profile), label_accepted(spec, doc, profile)) == (expected, expected)


@pytest.mark.parametrize("material", [b"", b'{"frames":"AbCd"}', None])
def test_altered_argument_asset_does_not_silently_relax_a_profile(tmp_path, monkeypatch, material):
    from app.agent.adaptive import annotations
    from pathlib import Path
    import shutil

    home = Path(annotations.__file__).parent
    for name in ("grammatical.json", "number.json", "ambiguity.json"):
        shutil.copyfile(home / name, tmp_path / name)
    if material is not None:
        (tmp_path / "valency.json").write_bytes(material)
    monkeypatch.setattr(annotations, "__file__", str(tmp_path / "annotations.py"))
    try:
        annotations._valencies.cache_clear()
        spec = find()
        card = page(article(text="This robot has a blue arm. The page measures Cobalt."))
        profile = detail(("Mass", "15 g"))
        assert not complete(spec, card, profile)
        assert not label_accepted(spec, card, profile)
        assert complete(spec, page(article()), profile)
    finally:
        annotations._valencies.cache_clear()


@pytest.mark.parametrize("word", ["Preliminary", "Provisional", "Unverified", "Disputed", "Partial"])
@pytest.mark.parametrize("mass", ["15 g", "28 g"])
def test_uncertain_profile_cannot_train_either_class(word, mass):
    profile = page(
        n("dl", n("dt", "Mass"), n("dd", mass)), n("aside", word + " data."), title="Cobalt", suffix="cobalt", step=2
    )
    assert not label_accepted(find(), page(article()), profile)
    assert not complete(find(), page(article()), profile)
