"""Independent regressions for compound membership and subordinate scopes."""

import pytest

from app.agent.adaptive.contract import projection
from test_adaptive_outline import article, complete, compile_request, detail, label_accepted, n, page, url


@pytest.mark.parametrize(
    "notes,safe",
    [
        (("Status", "Fictitious specifications", "Fabricated claims"), False),
        (("Disclaimers", "Invalid estimates", "Nothing current"), False),
        (("Disclaimers", "Invalid data", "Obsolete specifications"), False),
        (("Status", "Fictional product", "Nonexistent model"), False),
        (("Status", "Invalid specifications", "Speculative description"), False),
        (("Description", "Fake product", "Invalid data"), False),
        (("Components", "Steel base", "Plastic edge"), True),
        (("Surface", "Silver coat", "Black edge"), True),
        (("Parts", "Brass clamp", "Steel collar"), True),
        (("Components", "Ceramic bushings", "Glass prisms"), True),
        (("Parts", "Rolled flanges", "Bronze pedestals"), True),
        (("Parts", "Gilded clasps", "Carved escutcheon"), True),
    ],
)
def test_disclaimed_or_genuine_list(notes, safe):
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    source = page(article(*notes))
    linked = detail(("Mass", "15 g"))
    assert (complete(spec, source, linked), label_accepted(spec, source, linked)) == (safe, safe)


@pytest.mark.parametrize(
    "parent,part",
    [
        ("robot", "wheel"),
        ("boat", "trailer"),
        ("car", "door"),
        ("engine", "filter"),
        ("motor", "controller"),
        ("radio", "receiver"),
    ],
)
@pytest.mark.parametrize("owns", [True, False])
def test_membership_vs_possession(parent, part, owns):
    target = f"{parent} {part}s"
    spec = compile_request(f"List all {target} with a mass of at most 21 g. Return their names.")
    text = f"This {parent} has a {part}." if owns else f"This {parent} {part} has a green frame."
    source = page(article(text=text), title=target.title())
    linked = detail(("Mass", "15 g"))
    assert (complete(spec, source, linked), label_accepted(spec, source, linked)) == (not owns, not owns)


@pytest.mark.parametrize(
    "subject,direct_object",
    [
        ("robots", "new IDs"),
        ("students", "new aliases"),
        ("applicants", "priority numbers"),
        ("employees", "admin rights"),
        ("attendees", "temporary roles"),
        ("equipment", "new IDs"),
    ],
)
def test_secondary_object_is_not_an_identity_projection(subject, direct_object):
    spec = compile_request(f"Give the names of all {subject} {direct_object}.")
    if projection(spec, {}, [])["ambiguities"]:
        return
    text = f"This {subject.removesuffix('s')} has {direct_object}."
    source = page(n("article", n("h2", "Cobalt"), n("p", text)), title=subject.title())
    # Reading a preexisting property does not settle an assignment or a change.
    assert not complete(spec, source)
    pytest.fail("A second nominal object requires clarification")


@pytest.mark.parametrize("subject", ["robots", "camera rings", "robot wheels", "boat trailers", "car doors"])
def test_genuine_identity_projection(subject):
    spec = compile_request(f"Give the names of all {subject}.")
    assert not projection(spec, {}, [])["ambiguities"]
    text = f"This {subject.removesuffix('s')} has a green frame."
    source = page(n("article", n("h2", "Cobalt"), n("p", text)), title=subject.title())
    assert complete(spec, source)


@pytest.mark.parametrize("tag", ["footer", "aside", "nav", "a"])
@pytest.mark.parametrize(
    "caveat,safe",
    [
        ("Correction: actual mass 42 g.", False),
        ("Cobalt weighs 0.042 kg.", False),
        ("Mass: 42 g", False),
        ("Height: 42 cm", True),
        ("Language selection", True),
        ("Edition 2026", True),
    ],
)
def test_peripheral_profile_text_can_dispute_but_not_prove(tag, caveat, safe):
    spec = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    source = page(article("Components", "Silver coat", "Black edge"))
    extra = n(tag, caveat, **({"href": url + "more"} if tag == "a" else {}))
    linked = page(n("dl", n("dt", "Mass"), n("dd", "15 g")), extra, title="Cobalt", step=2, suffix="cobalt")
    assert (complete(spec, source, linked), label_accepted(spec, source, linked)) == (safe, safe)
