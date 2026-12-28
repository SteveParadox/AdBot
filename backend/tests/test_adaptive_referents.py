"""Adversarial development probes for typed noun phrases and local attachment."""

import pytest

from test_adaptive_outline import article, complete, compile_request, detail, label_accepted, n, page, url


def request(kind="robots"):
    return compile_request(f"List all {kind} with a mass of at most 21 g. Return their names.")


@pytest.mark.parametrize(
    "modifier,represented,artifact",
    [
        ("glass", "diamond", "vase"),
        ("wax", "lemon", "candle"),
        ("silk", "flower", "ribbon"),
        ("paper", "tree", "cup"),
        ("reproduction", "antique", "print"),
        ("balloon", "dog", "arch"),
    ],
)
@pytest.mark.parametrize("literal", [True, False])
def test_material_does_not_guarantee_membership(modifier, represented, artifact, literal):
    head = artifact if literal else represented
    target = head + ("es" if head.endswith("ch") else "s")
    source = page(article(text=f"Cobalt is a {modifier} {head}."), title=target.title())
    assert complete(request(target), source, detail(("Mass", "15 g"))) == literal


@pytest.mark.parametrize(
    "notes,safe",
    [
        (("Product", "Fake device", "Fictional equipment"), False),
        (("Device", "Fictitious product", "Bogus product"), False),
        (("Fictional product", "Plastic edge", "Steel base"), False),
        (("Fake product", "Plastic edge", "Steel base"), False),
        (("Product", "Metal body", "Glass screen"), True),
        (("Device", "Wooden base", "Glass screen"), True),
        (("Components", "Plastic edge", "Steel base"), True),
        (("Parts", "Wooden base", "Brass edge"), True),
    ],
)
def test_concreteness_does_not_clear_identity_objections(notes, safe):
    spec = request()
    source = page(article(*notes))
    linked = detail(("Mass", "15 g"))
    assert (complete(spec, source, linked), label_accepted(spec, source, linked)) == (safe, safe)


@pytest.mark.parametrize(
    "text,safe",
    [
        ("Name: Vermilion", False),
        ("Correct name: Vermilion.", False),
        ("This profile describes Vermilion.", False),
        ("The linked data refers to Vermilion.", False),
        ("Name: Cobalt", True),
        ("This profile describes Cobalt.", True),
        ("The linked data refers to Cobalt.", True),
        ("Color: Vermilion", True),
    ],
)
def test_adjacent_profile_text_cannot_change_identity_unnoticed(text, safe):
    spec = request()
    source = page(article())
    linked = page(n("dl", n("dt", "Mass"), n("dd", "15 g")), n("aside", text), title="Cobalt", step=2, suffix="cobalt")
    assert (complete(spec, source, linked), label_accepted(spec, source, linked)) == (safe, safe)


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize(
    "suffix,correction,note,safe",
    [
        ("amber", "", "Missed figures", True),
        ("cobalt", "", "Missed figures", False),
        ("amber", "Amber has a mass of 42 g.", "Missed figures", True),
        ("amber", "Cobalt has a mass of 42 g.", "Missed figures", False),
        ("amber", "", "Amber mass invalid", True),
        ("amber", "", "Cobalt mass invalid", False),
    ],
)
def test_a_local_unknown_must_retain_shared_anchors_and_explicit_counterevidence(
    reverse, suffix, correction, note, safe
):
    sibling = n(
        "article",
        n("h2", n("a", "Amber", href=url + suffix)),
        n("p", ("This robot has a green chassis. " + correction).strip()),
        n("h3", "Notes"),
        n("ul", n("li", note), n("li", "Wooden base")),
    )
    cards = [sibling, article()]
    source = page(*(cards[::-1] if reverse else cards))
    linked = detail(("Mass", "15 g"))
    spec = compile_request("List exactly one robot with a mass of at most 21 g. Return its name.")
    if source.read["truncated"] or not any(row["links"] for row in source.read["rows"]):
        assert not safe and not complete(spec, source)
    else:
        assert complete(spec, source, linked) == safe


@pytest.mark.parametrize(
    "text,exists",
    [
        ("This robot does not exist.", False),
        ("This robot no longer exists.", False),
        ("This robot has never existed.", False),
        ("This robot has a green chassis. It does not exist.", False),
        ("This robot does not move.", True),
        ("This robot has no wheels.", True),
        ("This robot does not have a green chassis.", True),
        ("This robot has a green chassis. It does not move.", True),
    ],
)
def test_direct_existence_denial_is_different_from_an_absent_property(text, exists):
    source = page(article(text=text))
    assert complete(request(), source, detail(("Mass", "15 g"))) == exists


@pytest.mark.parametrize(
    "text,safe",
    [
        ("Cobalt is a robot in a short story. The item itself is a drawing.", False),
        ("Cobalt is a robot in name alone. It is a piece of furniture.", False),
        ("Cobalt is a robot. The editors struck out this entry last week.", False),
        ("Cobalt is a robot. Our clerk retracted this claim.", False),
        ("Cobalt is a robot. That statement omits the distinction between fact and fiction.", False),
        ("Cobalt is a robot in our catalog. The name belongs to its chassis.", False),
        ("Cobalt is a robot. It has a small chassis.", True),
        ("Cobalt is a robot with a green chassis.", True),
        ("Cobalt is a robot for indoor work.", True),
        ("Cobalt is a robot. Its body has a wooden frame.", True),
        ("This robot does not exist in real life.", False),
        ("This robot does not move. It has a small chassis.", True),
        ("This robot doesn't exist.", False),
        ("This robot never existed.", False),
        ("Cobalt is a robot. It no longer exists.", False),
        ("This robot has no replacement wheel.", True),
    ],
)
def test_what_is_actually_asserted(text, safe):
    spec = request()
    assert complete(spec, page(article(text=text)), detail(("Mass", "15 g"))) == safe


@pytest.mark.parametrize(
    "subject,extra,safe",
    [
        ("Cobalt", "Identifier: Beryl", False),
        ("Cobalt", "Name = Other", False),
        ("Cobalt", "Entity name: Beryl", False),
        ("Cobalt", "The data belongs to Beryl.", False),
        ("Cobalt", "This profile describes Cobalt and Beryl.", False),
        ("Cobalt", "Name: Cobalt 2", False),
        ("Cobalt", "Name: Cobalt.", True),
        ("Cobalt", "Name: Cobalt. Shade: Blue", True),
        ("Cobalt", "Shade: Blue", True),
    ],
)
def test_do_not_credit_another_subjects_numbers(subject, extra, safe):
    spec = request()
    src = page(article())
    linked = page(n("dl", n("dt", "Mass"), n("dd", "15 g")), n("aside", extra), title=subject, step=2, suffix="cobalt")
    assert (complete(spec, src, linked), label_accepted(spec, src, linked)) == (safe, safe)
