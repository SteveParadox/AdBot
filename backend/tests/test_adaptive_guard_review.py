"""Independent adverse and positive controls for current phase-4 candidate."""

import pytest

from app.agent.adaptive.requirements import compile_request
from app.agent.adaptive.evidence import Passage, Assessment
from app.agent.adaptive.reasoning import resolve, validated
from app.agent.adaptive.inventory import Sheet, describe
from app.agent.adaptive.observe import inventory
from app.public_urls import redact_text


def reading(goal, *texts, heading="Masts"):
    spec = compile_request(goal)
    facts = [Passage(subject="Bloom", text=t, source=str(i), heading=heading) for i, t in enumerate(texts)]
    outcome = resolve(spec, "Bloom", facts, now=1)
    assert validated(spec, "Bloom", facts, outcome, now=1)
    return outcome


def b(k, *children, **attrs):
    return {"k": k, "block": True, "c": list(children), **attrs}


def listing(goal, preamble, attrs, name="Bloom", heading="Masts", extra=()):
    items = ([b("p", preamble)] if preamble else []) + list(extra)
    if attrs:
        items += [b("dl", *(n for k, v in attrs.items() for n in (b("dt", k), b("dd", v))))]
    tree = b("body", b("main", b("h1", heading), b("p", "1 record"), b("article", b("h2", name), *items)))
    url = "https://local.invalid/sample"
    observed = inventory(
        {"url": url, "tree": tree, "reasons": []}, source=url, generation=1, limit=20, safe=redact_text
    )
    if not observed["rows"]:
        return None
    s = Sheet(url=url, step=1, at=1, usable=True, read=observed)
    spec = compile_request(goal)
    result = describe(spec, name, [(s, observed["rows"][0])], Assessment(spec, name))
    return result


events = "Find teams that draft proposals and that collect images."
count = "Find masts with exactly {n} rings."
goal = "List masts with a ring."
plain = "This mast has a ring."
area = "Find teams in Merton."


@pytest.mark.parametrize(
    "tail",
    [
        " but this is false",
        " and this claim is false",
        " and this is no longer true",
        " but not now",
        " but not at present",
        " and that is hypothetical",
        " but only in theory",
    ],
)
def test_scope_follows_full_clause(tail):
    r = reading(events, "This team drafts proposals.", "It collects images for the proposals" + tail + ".", heading="")
    assert r.decision.status != "supported"


def test_positive_scope_control():
    r = reading(events, "This team drafts proposals.", "It collects images for the proposals.", heading="")
    assert r.decision.status == "supported"


@pytest.mark.parametrize(
    "tail",
    [
        " and one more ring",
        " and three more rings",
        " and 2 rings",
        " and 1 additional ring",
        " and an extra ring",
        " and one further ring",
        " and this is false",
        " but not anymore",
        " but currently consists of two rings",
    ],
)
def test_complete_total(tail):
    r = reading(count.format(n=3), "This mast consists of 3 rings" + tail + ".")
    assert r.decision.status != "supported"


@pytest.mark.parametrize(
    "tail",
    [" and one more ring", " and 1 additional ring", " and an extra ring", ", with 2 cases and an additional ring"],
)
def test_do_not_rule_out_an_additional_component(tail):
    r = reading(count.format(n=4), "This mast consists of 3 rings" + tail + ".")
    assert r.decision.status != "contradicted"


@pytest.mark.parametrize("wanted,expected", [(3, "supported"), (4, "contradicted")])
def test_control_count(wanted, expected):
    assert reading(count.format(n=wanted), "This mast consists of 3 rings.").decision.status == expected


@pytest.mark.parametrize(
    "tail", [" and this is false", " but only on Saturday", " and inside Merton", " and none of this is true"]
)
def test_whole_scope_of_location_disproof(tail):
    r = reading(area, "This team is outside Merton" + tail + ".", heading="")
    assert r.decision.status != "contradicted"


def test_actual_spatial_denial():
    r = reading(area, "This team is outside Merton.", heading="")
    assert r.decision.status == "contradicted"


@pytest.mark.parametrize(
    "need,key",
    [
        ("review data", "Has reviewed data"),
        ("play cards", "Has played cards"),
        ("run tests", "Has run tests"),
        ("make pottery", "Has made pottery"),
        ("own dogs", "Has owned dogs"),
    ],
)
def test_past_evidence_is_not_current_activity(need, key):
    r = listing(f"Find workers that {need}.", "This is a worker.", {key: "Yes"}, heading="Workers")
    assert r and r["classification"] != "match"


@pytest.mark.parametrize(
    "label", ["Hypothetical", "None of this is true", "Incorrect claims", "Withdrawn", "Before 2000", "As of last year"]
)
def test_title_qualifies_its_own_cell(label):
    r = listing(goal, "This is a mast.", {label: plain})
    assert r is None or r["classification"] != "match"


@pytest.mark.parametrize(
    "key,value",
    [
        ("Has no ring", "Yes"),
        ("Ring", "Not yet offered"),
        ("Ring", "false?"),
        ("Status", "The listed claims are false."),
    ],
)
def test_unresolved_negatives(key, value):
    r = listing(goal, plain, {key: value})
    assert r is None or r["classification"] != "match"


@pytest.mark.parametrize(
    "value", ["Unknown.", "Unavailable.", "not stated yet", "No data", "TBC", "Pending confirmation", "(not supplied)"]
)
def test_nonvalues(value):
    r = listing(goal + " Show the owner.", plain, {"Owner": value})
    assert r is None or r["missing"] == ["owner"]


@pytest.mark.parametrize("value", ["0", "No", "North", "Nyx", "T. N. Butts"])
def test_real_display_values(value):
    r = listing(goal + " Show the owner.", plain, {"Owner": value})
    assert r and r["classification"] == "match" and r["fields"] == {"owner": value}


@pytest.mark.parametrize(
    "tail",
    [" The dimensions above are wrong.", " The previous claim is hypothetical.", " These numbers are only estimates."],
)
def test_following_disclaimer(tail):
    r = reading("Find masts at least 1 m high and exactly 10 cm wide.", "This mast is 1 m high and 10 cm wide." + tail)
    assert r.decision.status != "supported"


positive = "This mast has a ring."
negative = "This mast has no ring."


@pytest.mark.parametrize(
    "remark",
    [
        "These ropes are only decorative.",
        "This ticket is expired.",
        "This cable is only blue.",
        "This paint is only temporary.",
        "That answer is unverified.",
        "This product is only green.",
        "These examples are only illustrations.",
        "Those manuals are incorrect.",
        "This order is withdrawn.",
    ],
)
@pytest.mark.parametrize("sequence", ["positive_first", "negative_first"])
def test_unrelated_mentions_never_delete_competing_assertions(remark, sequence):
    base = (positive, negative) if sequence == "positive_first" else (negative, positive)
    d = reading(goal, " ".join([*base, remark])).decision
    assert d.status in {"conflict", "insufficient"}


@pytest.mark.parametrize(
    "remark",
    [
        "That claim is untrue.",
        "That claim is no longer true.",
        "This claim is not currently true.",
        "The statement above is no longer true.",
        "This is not true.",
        "That is now false.",
        "This is no longer correct.",
        "This is untrue.",
        "The preceding statement is inaccurate.",
        "This is incorrect.",
        "The previous statement is only hypothetical.",
    ],
)
def test_explicit_withdrawal(remark):
    d = reading(goal, positive + " " + remark).decision
    assert d.status not in {"supported", "contradicted"}


@pytest.mark.parametrize(
    "remark",
    [
        "This paint is only temporary.",
        "These ropes are only decorative.",
        "This cable is only blue.",
        "Those manuals are incorrect.",
    ],
)
def test_unrelated_attribute_is_not_withdrawal(remark):
    d = reading(goal, positive + " " + remark).decision
    assert d.status == "supported"


@pytest.mark.parametrize(
    "remark",
    [
        "The previous ticket is expired.",
        "The previous owner was wrong.",
        "This is only blue.",
        "The following paint is only green.",
        "These slides are only drafts.",
        "The instructions above are inaccurate.",
        "The previous address is wrong.",
    ],
)
@pytest.mark.parametrize("before", [False, True])
def test_context_references_with_an_independent_subject_do_not_settle_disputes(remark, before):
    assert reading(goal, positive + " " + remark).decision.status == "supported"
    body = [positive, negative]
    body.insert(1 if before else 2, remark)
    assert reading(goal, " ".join(body)).decision.status in {"insufficient", "conflict"}


@pytest.mark.parametrize(
    "remark",
    [
        "This claim is false.",
        "The sentence above is incorrect.",
        "The previous claim is untrue.",
    ],
)
def test_disputed_source_cannot_win_against_a_prior_finding_by_retracting_part(remark):
    assert reading(goal, positive + " " + negative + " " + remark).decision.status in {"insufficient", "conflict"}


@pytest.mark.parametrize(
    "tail",
    [
        "That fact is false.",
        "The previous statement has been withdrawn.",
        "The previous sentence had been retracted.",
        "The preceding claim is false.",
    ],
)
def test_a_clear_reference_to_a_retracted_fact_cannot_complete_the_goal(tail):
    assert reading(goal, positive + " " + tail).decision.status != "supported"


@pytest.mark.parametrize(
    "aside",
    [
        "This paint is blue.",
        "A tree sways.",
        "This is a question?",
        "The paint is blue.",
        "The warranty lasts one year.",
        "This paint is flammable.",
        "This is a mast.",
    ],
)
@pytest.mark.parametrize("first,second", [(positive, negative), (negative, positive)])
def test_explicit_other_subject_cannot_delete_competing_evidence(aside, first, second):
    d = reading(goal, " ".join((first, aside, second))).decision
    assert d.status in {"conflict", "insufficient"}


@pytest.mark.parametrize(
    "ref",
    [
        "That fact is false.",
        "That statement is false.",
        "This is untrue.",
        "That claim is no longer true.",
        "That statement has been withdrawn.",
        "This is incorrect.",
    ],
)
@pytest.mark.parametrize("field", [True, False])
def test_correspondence_between_prose_and_note(ref, field):
    row = listing(goal, positive if field else positive + " " + ref, {"Notes": ref} if field else {})
    assert row is None or row["classification"] != "match"


@pytest.mark.parametrize("owner", ["⋯", "…", "...", "not-known", "no-data", "Unspecified", "Undisclosed"])
def test_unavailable_cell_value(owner):
    row = listing(goal + " Show the owner.", positive, {"Owner": owner})
    assert row is None or row["missing"] == ["owner"]


@pytest.mark.parametrize("owner", ["N. A. Stewart", "T. B. Cole", "No. 12"])
def test_initials_and_names(owner):
    row = listing(goal + " Show the owner.", positive, {"Owner": owner})
    assert row and row["fields"] == {"owner": owner}
