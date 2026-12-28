"""Contrast names, attribution and semantics of neighboring clauses."""

import pytest

from app.agent.adaptive.logic import Status
from test_adaptive_nominal_roles import assess
from test_adaptive_outline import article, complete, compile_request, detail, label_accepted, page


def read(prose):
    return assess(prose, owner="Rowan", feature="table gongs", heading="Table gongs")


@pytest.mark.parametrize(
    "prose",
    [
        "This table gong is called Rowan.",
        "This table gong is named Rowan.",
        "The table gong is called Rowan.",
        "This table gong is called Rowan. Its metal handle has an oak grip.",
        "This table gong is called Rowan. Its handle has a shell inlay.",
        "Its red box has a wooden lid. This table gong is named Rowan.",
        "A blue star appears on its box. This table gong is named Rowan.",
        "An orange seal appears on the paper label. This table gong is called Rowan.",
        "A tiny star appears on the box. Rowan is a table gong.",
        "Rowan is a table gong. A tiny star appears on the box.",
        "Rowan is a table gong in this group.",
        "Rowan is a table gong in this assortment.",
        "Rowan is a table gong in this set.",
        "Rowan is a table gong in this collection.",
        "Rowan is a table gong in this set. Its red box has a wooden lid.",
        "Its red box has a wooden lid. Rowan is a table gong in this assortment.",
    ],
)
def test_an_anchored_sentence_and_an_unrelated_bounded_property(prose):
    result = read(prose)
    assert result.status == Status.SUPPORTED
    assert any(
        "Rowan" in prose[r.start : r.end] and "table gong" in prose[r.start : r.end].lower()
        for r in result.findings[0].references
        if r.relation == "support"
    )


@pytest.mark.parametrize(
    "prose",
    [
        "That sentence was withdrawn. Rowan is a table gong.",
        "Editors retracted the notice. Rowan is a table gong.",
        "That earlier claim no longer stands. Rowan is a table gong.",
        "A disclaimer appears on this false label. Rowan is a table gong.",
        "Rowan is a table gong. A statement appears to contradict that.",
        "Rowan is a table gong. The quoted name belongs to another instrument.",
        "Rowan is a table gong in this game.",
        "Rowan is a table gong in this story.",
        "Rowan is a table gong in this illustration.",
        "Rowan is a table gong in this picture.",
        "Rowan is a table gong in this fictional group.",
        "Rowan is a table gong in a hypothetical set.",
        "Rowan is a table gong in this set of fakes.",
        "Rowan is a table gong in name only.",
        "Rowan is a table gong in our school play.",
        "This table gong is called Rowan in the story.",
        "Only its old case is named Rowan. This table gong is named Rowan.",
        "This table gong is called Rowan. The listing is for the case.",
        "The seller was called Rowan. This table gong has a wooden lid.",
        "This table gong is given Rowan.",
        "This table gong is called Rowan Jr.",
        "This table gong was called Rowan.",
        "This table gong is never called Rowan.",
        "This table gong is called after Rowan.",
        "This table gong is called Rowan. Another gong gets this measurement.",
        "This table gong is called Rowan. That claim is unverified.",
        "This table gong is called Rowan. Its width has an error.",
        "Its height has a correction. This table gong is called Rowan.",
        "This table gong is called Rowan. Its body has a fake label.",
        "This table gong is called Rowan. Its testimony has a new author.",
        "This table gong is called Rowan. A small error appears on the card.",
        "This table gong is called Rowan. Its metal handle has an oak grip. Its record is wrong.",
    ],
)
def test_a_context_challenge_is_not_decoration(prose):
    assert read(prose).status != Status.SUPPORTED


@pytest.mark.parametrize("file", ["number.json", "ambiguity.json"])
@pytest.mark.parametrize("corruption", [b"", b'{"index":""}\n', None])
def test_missing_or_corrupt_referent_asset_withholds_composition(tmp_path, monkeypatch, file, corruption):
    from app.agent.adaptive import annotations
    from pathlib import Path
    import shutil

    origin = Path(annotations.__file__).parent
    try:
        for load in (annotations._readings, annotations._numbers, annotations._ambiguities):
            load.cache_clear()
        for filename in ("number.json", "ambiguity.json", "grammatical.json"):
            if filename != file:
                shutil.copyfile(origin / filename, tmp_path / filename)
            elif corruption is not None:
                (tmp_path / filename).write_bytes(corruption)
        monkeypatch.setattr(annotations, "__file__", str(tmp_path / "annotations.py"))
        assert not complete(
            compile_request("List all robots with a mass of at most 21 g. Return their names."),
            page(article(text="Cobalt is a steel robot.")),
            detail(("Mass", "15 g")),
        )
        assert read("Rowan is a table gong.").status == Status.SUPPORTED
    finally:
        for load in (annotations._readings, annotations._numbers, annotations._ambiguities):
            load.cache_clear()


def test_missing_asset_keeps_uncertain_label_out_of_learning(monkeypatch):
    from app.agent.adaptive import annotations

    monkeypatch.setattr(annotations, "_ambiguities", lambda: "")
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    listing = page(article("Parts", "Fictional device", "Glass screen"))
    linked = detail(("Mass", "15 g"))
    assert not label_accepted(spec, listing, linked)
    assert not complete(spec, listing, linked)


@pytest.mark.parametrize("other", ["Amber", "Cobalt", "Cobalt II"])
def test_mentions_are_whole_identifiers(other):
    from app.agent.adaptive.mentions import Mentions
    from types import SimpleNamespace

    index = Mentions()
    x = dict(quote=other + " has a mass of 25 g.", binding="claim")
    y = dict(quote="Cobalt II This robot has a metal base.", binding="nominal")
    for i in range(4):
        index.add("Topaz", SimpleNamespace(step=10), x)
        index.add("Cobalt II", SimpleNamespace(step=12), y)
    assert bool(index.disputed.get("Cobalt II")) == (other == "Cobalt II")
    assert len(index.seen) == 2
