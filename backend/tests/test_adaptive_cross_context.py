"""Independent adverse tests. Both acceptance and complete publication use actual local inventory."""

import pytest
from test_adaptive_outline import article, complete, compile_request, detail, page


def spec(names=True):
    return compile_request("List all robots with a mass of at most 21 g." + (" Return their names." if names else ""))


@pytest.mark.parametrize(
    "feature,phrase",
    [
        ("trees", "a ceramic tree"),
        ("pears", "a synthetic pear"),
        ("clocks", "a simulated clock"),
        ("flowers", "a wooden flower"),
        ("snakes", "a mechanical snake"),
        ("crabs", "a metallic crab"),
        ("horses", "a fictional horse"),
        ("dogs", "a robotic dog"),
        ("beetles", "a pretend beetle"),
        ("pianos", "an imaginary piano"),
        ("dogs", "an alleged dog"),
        ("trees", "a plastic tree"),
        ("leaves", "a paper leaf"),
    ],
)
def test_adjective_reading_does_not_bypass_composition(feature, phrase):
    from test_adaptive_nominal_roles import assess
    from app.agent.adaptive.logic import Status

    result = assess("Blue Snake is " + phrase + ".", owner="Blue Snake", feature=feature, heading=feature.capitalize())
    assert result.status != Status.SUPPORTED


@pytest.mark.parametrize(
    "text",
    [
        "A sketch retracts that identification.",
        "A correction says it actually depicts the instrument.",
        "The subsequent account is imaginary.",
        "The measurements refer to another object.",
        "Cobalt is fictional.",
        "Its photo shows someone else's invention.",
        "The old record is not valid.",
        "The entire report is a fiction.",
        "It is a portrait of one.",
    ],
)
@pytest.mark.parametrize("reverse", [True, False])
def test_generic_subject_with_a_competing_claim(text, reverse):
    statement = "This robot has a red handle."
    src = page(article(text=(text + " " + statement if reverse else statement + " " + text)))
    assert not complete(spec(), src, detail(("Mass", "15 g")))


@pytest.mark.parametrize(
    "text",
    [
        "This robot has a red handle. Its housing is extremely light.",
        "This robot has a red handle. The second latch is bent.",
        "Cobalt is a robot. Its metal clasp is very small.",
        "Cobalt is a robot. The copper wire is bent.",
        "Cobalt is a robot. Its wooden lid is surprisingly light.",
        "Cobalt is a robot. Its outer case is bright.",
        "This robot has a blue handle. A tiny star appears on the box.",
    ],
)
def test_other_explicit_attributes_can_still_be_separately_scoped(text):
    src = page(article(text=text))
    assert complete(spec(), src, detail(("Mass", "15 g")))


@pytest.mark.parametrize("names", [True, False])
@pytest.mark.parametrize("identity", ["Cobalt", "Amber"])
def test_intrinsic_name_is_always_material(names, identity):
    linked = detail(("Name", identity), ("Mass", "15 g"))
    assert complete(spec(names), page(article()), linked) == (identity == "Cobalt")


@pytest.mark.parametrize("subject,valid", [("Cobalt", True), ("Amber", False), ("Cobalt II", False)])
@pytest.mark.parametrize(
    "pattern", ["Name — {}", "Profile for: {}", "These records explicitly describe {}.", "Values for {}."]
)
def test_identity_mismatch_vetoes_both_delivery_and_reuse(subject, valid, pattern):
    from test_adaptive_outline import label_accepted, n

    linked = page(
        n("dl", n("dt", "Mass"), n("dd", "15 g")),
        n("aside", pattern.format(subject)),
        title="Cobalt",
        suffix="cobalt",
        step=2,
    )
    src = page(article())
    assert (complete(spec(), src, linked), label_accepted(spec(), src, linked)) == (valid, valid)


@pytest.mark.parametrize("mentioned,safe", [("Cobalt", False), ("Cobalt Hill", True), ("Cobalt Bay", True)])
@pytest.mark.parametrize("reverse", [False, True])
def test_do_not_borrow_evidence_for_a_longer_identity(mentioned, safe, reverse):
    from test_adaptive_outline import n, url

    siblings = [article()]
    for index, name in enumerate(["Cobalt Bay", "Cobalt Hill", "Report"]):
        siblings.append(
            n(
                "article",
                n("h2", n("a", name, href=url + str(index))),
                n("p", f"{mentioned} has a mass of 42 g." if name == "Report" else "This robot has a lid."),
            )
        )
    src = page(*(siblings[::-1] if reverse else siblings))
    goal = compile_request("List exactly one robot with a mass of at most 21 g. Return its name.")
    assert complete(goal, src, detail(("Mass", "15 g"))) == safe


@pytest.mark.parametrize(
    "note,safe",
    [
        ("A supplier retracts the claim.", False),
        ("An editor withdraws the statement.", False),
        ("The latch has a bronze pin.", True),
        ("The package has a handle.", True),
    ],
)
def test_retraction_does_not_enter_reusable_examples(note, safe):
    from test_adaptive_outline import label_accepted

    source = page(article(text="This robot has a red handle. " + note))
    linked = detail(("Mass", "15 g"))
    assert (complete(spec(), source, linked), label_accepted(spec(), source, linked)) == (safe, safe)
