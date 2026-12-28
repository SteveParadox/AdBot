"""Adversarial review of compound identity, nested scope and direct projections."""

import pytest

from app.agent.adaptive.read_scope import listing_request
from app.agent.adaptive.requirements import compile_request
from test_adaptive_outline import article, complete, detail, label_accepted, page


@pytest.mark.parametrize("suffix", ["new aliases", "new IDs", "admin rights", "serial numbers", "colors"])
def test_direct_object_can_be_the_recipient(suffix):
    spec = compile_request(f"Give the names of all robots {suffix}.")
    assert spec.issues or listing_request(spec)


@pytest.mark.parametrize("target", ["boat trailers", "motor controllers", "robot arms", "steel cabinets"])
@pytest.mark.parametrize("role", ["has a", "has no", "with a", "and its", "is wearing a", "contains a"])
def test_possession_is_not_compound_membership(target, role):
    base, head = target.split()
    source = page(article(text=f"This {base} {role} {head[:-1]}."), title=target.capitalize())
    spec = compile_request(f"List all {target} with a mass of at most 21 g.")
    linked = detail(("Mass", "15 g"))
    assert not complete(spec, source, linked)
    assert not label_accepted(spec, source, linked)


@pytest.mark.parametrize("target", ["boat trailers", "motor controllers", "robot arms", "steel cabinets"])
def test_contiguous_compound_identity_remains_evidence(target):
    source = page(article(text=f"This {target[:-1]} has a green patch."), title=target.capitalize())
    spec = compile_request(f"List all {target} with a mass of at most 21 g.")
    linked = detail(("Mass", "15 g"))
    assert complete(spec, source, linked)


@pytest.mark.parametrize(
    "title, line, next_line",
    [
        ("Status", "Fictitious specifications", "Fabricated claims"),
        ("Status", "Fictional quantities", "Invalid estimates"),
        ("Status", "Hypothetical references", "Unreliable data"),
        ("Notes", "Altered figures", "Questionable statistics"),
        ("Disclaimers", "Invalid estimates", "Nothing current"),
        ("Disclaimers", "Invalid data", "Obsolete specifications"),
        ("Notes", "Impossible assertions", "Fake measurements"),
        ("Notes", "False statements", "Missing information"),
        ("Notes", "Invalid values", "Outdated entries"),
        ("Parts", "Tentative assumptions", "Iron clip"),
        ("Notes", "Contradictory observations", "Doubtful accuracy"),
    ],
)
def test_syntactically_nominal_disclaimers_do_not_become_decorations(title, line, next_line):
    source = page(article(title, line, next_line))
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    linked = detail(("Mass", "15 g"))
    assert not complete(spec, source, linked)
    assert not label_accepted(spec, source, linked)


@pytest.mark.parametrize(
    "phrase",
    [
        "Mass: unknown",
        "Updated mass:",
        "42 g",
        "Actual mass 21 oz",
        "Actual 0.026 kg",
        "Mass 26",
        "Cobalt’s mass depends on revision",
        "Available mass is 17 g rather than 15 g",
        "greater than 21 g",
    ],
)
@pytest.mark.parametrize("site", ["catalog", "detail"])
def test_context_competes_with_a_scalar_measurement(phrase, site):
    from test_adaptive_outline import n

    block = n("aside", phrase)
    spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
    source = page(article(), *([block] if site == "catalog" else []))
    linked = page(
        n("dl", n("dt", "Mass"), n("dd", "15 g")),
        *([block] if site == "detail" else []),
        title="Cobalt",
        step=2,
        suffix="cobalt",
    )
    if source.read["truncated"]:
        # A global assertion can stop navigation before it is legal
        # to access the linked page. Exercise that earlier outcome.
        assert "unresolved_context" in source.read["uncertain"]
        assert not complete(spec, source)
    else:
        assert not complete(spec, source, linked)
    assert not label_accepted(spec, source, linked)


@pytest.mark.parametrize("author", ["Give", "Return"])
def test_single_intrinsic_name_is_read_only(author):
    goal = f"{author} the name of exactly one robot."
    spec = compile_request(goal)
    assert not (spec.issues or listing_request(spec))
    assert spec.maximum == spec.minimum == 1
    assert complete(spec, page(article()))


@pytest.mark.parametrize("label", ["Missed figures", "Wire bail", "Brace list"])
def test_ambiguous_annotations_do_not_revoke_links_of_a_distinct_article(label):
    from test_adaptive_outline import n, url, publish
    from app.agent.adaptive.annotations import nominal_note
    from app.agent.adaptive.language import tokenize

    opaque = n(
        "article",
        n("h2", n("a", "Amber", href=url + "amber")),
        n("p", "This robot has a green chassis."),
        n("h3", "Notes"),
        n("ul", n("li", label), n("li", "Wooden base")),
    )
    source = page(opaque, article())
    assert not nominal_note(tokenize(label), incidental=True)
    assert not source.read["truncated"]
    assert [r["name"] for r in source.read["rows"]] == ["Amber", "Cobalt"]
    assert not source.read["rows"][0]["links"]
    assert source.read["rows"][1]["links"] == [url + "cobalt"]
    linked = detail(("Mass", "15 g"))
    query = " robots with a mass of at most 21 g. Return their names."
    spec = compile_request("List all" + query)
    result = publish(spec, source, linked)
    assert not result["verification"]["complete"]
    assert len(result["directory"]["records"]) == 1
    assert complete(compile_request("List exactly one robot" + query[len(" robots") :]), source, linked)


@pytest.mark.parametrize(
    "title, labels",
    [
        ("Materials and fittings", ["Seed tray", "Felt strips"]),
        ("Parts", ["Foam bed", "Steel clamps"]),
        ("Fittings", ["Brass latch", "Rubber pads"]),
        ("Surface", ["Rose trim", "Felt edge"]),
    ],
)
def test_inflected_reading_does_not_eliminate_a_literal_noun(title, labels):
    source = page(article(title, *labels))
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    linked = detail(("Mass", "15 g"))
    assert complete(spec, source, linked)
    assert label_accepted(spec, source, linked)


@pytest.mark.parametrize(
    "modifier, head",
    [
        ("Rose", "trim"),
        ("Ceramic", "interior"),
        ("Velvet", "cover"),
        ("Bronze", "handles"),
        ("Gray", "rod"),
        ("Felt", "strips"),
        ("Steel", "covers"),
        ("Nylon", "grips"),
        ("Brass", "handles"),
        ("Oak", "steps"),
    ],
)
def test_material_modifier_and_head_need_joint_reading(modifier, head):
    from app.agent.adaptive.annotations import nominal_note
    from app.agent.adaptive.language import tokenize

    assert nominal_note(tokenize(f"{modifier} {head}"), incidental=True)


@pytest.mark.parametrize(
    "unresolved",
    [
        "Proposal stands",
        "Data invalid",
        "Value changes",
        "Figures wrong",
        "Price changes",
        "Later revision",
        "Alleged widget",
        "Proposed model",
        "Statement altered",
        "Claims expire",
        "Comparison invalid",
        "Obsolete figures",
        "Pending review",
        "Mass exceeds limits",
        "Owner denies evidence",
        "Historical data",
        "Changed source",
        "Names misleading",
    ],
)
def test_joint_reading_cannot_erase_a_possible_caveat(unresolved):
    source = page(article("Parts", unresolved, "Plastic edge"))
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    linked = detail(("Mass", "15 g"))
    assert not complete(spec, source, linked)
    assert not label_accepted(spec, source, linked)
