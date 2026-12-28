"""Identity in a catalog with separate same-name profile. All names fictitious."""

import pytest

from app.agent.adaptive import samples

from app.agent.adaptive.evidence import Passage
from app.agent.adaptive.logic import Status
from app.agent.adaptive.reasoning import resolve
from app.agent.adaptive.requirements import compile_request


def assess(text, *, owner="Lava Bright", heading="Field lamps", feature="field lamps"):
    goal = f"Find all {feature} with a height of at least 12 cm."
    spec = compile_request(goal)
    listing = Passage(
        subject=owner,
        source="https://local.invalid/",
        heading=heading,
        text=text,
        role="description",
        step=1,
        observed_at=1,
    )
    profile = Passage(
        subject=owner,
        source="https://local.invalid/one",
        text="14 cm",
        label="Height",
        heading=owner,
        role="field",
        step=2,
        observed_at=2,
    )
    return resolve(spec, owner, [listing, profile], now=3).decision


@pytest.mark.parametrize(
    "sentence",
    [
        "Lava Bright, a field lamp, carries a silver handle.",
        "Lava Bright, a field lamp with a silver handle, has two feet.",
        "Lava Bright is now a field lamp. The cover is green.",
        "Lava Bright is still a field lamp.",
        "Our field lamp Lava Bright carries a silver handle.",
        "This field lamp, Lava Bright, has a silver handle.",
        "Lava Bright is a field lamp.",
    ],
)
def test_bounded_identity_claims_have_exact_citations(sentence):
    answer = assess(sentence)
    assert answer.status == Status.SUPPORTED
    name_proof = answer.findings[0].references
    assert any(
        "Lava Bright" in sentence[r.start : r.end] and "field lamp" in sentence[r.start : r.end].lower()
        for r in name_proof
        if r.relation == "support"
    )


@pytest.mark.parametrize(
    "sentence",
    [
        "The field lamp won a prize. Lava Bright, the cover, won a different prize.",
        "A field lamp has a removable bulb. Lava Bright also has a removable bulb.",
        "A field lamp stands next to this bench.",
        "A field lamp is the only item missing from Lava Bright.",
        "This field lamp belongs to Bin. Lava Bright is a divider.",
        "Lava Bright, a field lamp cleaner, has a solid handle.",
        "Lava Bright, a field lamp cleaning kit, has a solid handle.",
        "Lava Bright, a field lamp, and a clock are in stock.",
        "Lava Bright, a field lamp and a clock are in stock.",
        "Lava Bright, a field lamp, will be unveiled next year.",
        "If Lava Bright, a field lamp, ever existed, it would be here.",
        "Lava Bright, not a field lamp, has a silver handle.",
        "Lava Bright, a field lamp, is a mistaken description.",
        "This is not Lava Bright, a field lamp.",
        "The report calls Lava Bright a field lamp without evidence.",
        "This field lamp, Lava Bright's prize, has no switch.",
        "The field lamp Lava Bright bought is green.",
        "The field lamp Lava Bright owns is green.",
        "Our field lamp Lava Bright purchased is green.",
        "Lava Bright, a field lamp, is actually a swatch.",
        "The list mentions Lava Bright, a field lamp, and a clock.",
        "Lava Bright is still a field lamp prototype.",
        "Lava Bright is now a field lamp housing.",
    ],
)
def test_mentions_do_not_gain_ownership(sentence):
    result = assess(sentence)
    assert result.findings[0].status != Status.SUPPORTED
    assert result.status != Status.SUPPORTED


def test_current_negative_statement_remains_visible():
    answer = assess("Lava Bright, a field lamp, carries a silver handle. Lava Bright is not a field lamp.")
    assert answer.status in (Status.CONFLICT, Status.UNKNOWN)


def test_ambiguous_apposition_does_not_bind_to_a_third_party():
    assert assess("Lava Bright, a field lamp, carries a silver handle.", owner="Night Sun").status != Status.SUPPORTED


@pytest.mark.parametrize(
    "text, disputed",
    [
        ("The field lamp stands high.", False),
        ("The field is on a different item.", True),
        ("The field lamp's reference is for another model.", True),
        ("The field lamp measurement refers to another model.", True),
        ("Lava Bright has a silver base. The field refers to a different item.", True),
    ],
)
def test_head_determines_what_is_being_discussed(text, disputed):
    from app.agent.adaptive.joins import disputed_link

    assert disputed_link(text, "Lava Bright", "field lamps") == disputed


@pytest.mark.parametrize(
    "sentence",
    [
        "The desk fan, Luna Light's bracket, has a high price.",
        "Luna Light is already a desk fan motor.",
        "This desk fan belongs to another model called Luna Light.",
        "The desk fan Luna Light carries a label on is blue.",
        "The desk fan Luna Light has a picture of costs more.",
        "The desk fan, Luna Light's best model, has a cable.",
        "Luna Lights, a desk fan, carries a warranty.",
        "Other items surround our desk fan. Luna Light is on the left.",
        "Luna Light, a desk fan, carries a label. Luna Light is no longer a desk fan.",
    ],
)
def test_other_actor_or_predicate_uncertainty(sentence):
    result = assess(sentence, heading="Desk fans", feature="desk fans", owner="Luna Light")
    assert result.status != Status.SUPPORTED


@pytest.mark.parametrize(
    "denial",
    [
        "Luna Light is no longer a desk fan.",
        "Luna Light isn't actually a desk fan.",
        "Luna Light is definitely not a desk fan.",
        "Luna Light is not a desk fan.",
        "Luna Light is not currently a desk fan.",
        "Luna Light is no desk fan.",
    ],
)
@pytest.mark.parametrize("claim", ["Luna Light is a desk fan.", "Luna Light, a desk fan, carries a label."])
def test_current_named_counterevidence_survives(denial, claim):
    answer = assess(claim + " " + denial, owner="Luna Light", heading="desk fans", feature="desk fans")
    assert answer.findings[0].status != Status.SUPPORTED


@pytest.mark.parametrize(
    "text",
    [
        "Reed Bay has never been a desk lamp.",
        "Reed Bay no longer counts as a desk lamp.",
        "Reed Bay does not qualify as a desk lamp.",
        "Reed Bay has ceased to be a desk lamp.",
        "Reed Bay is a drawing of a desk lamp.",
        "Reed Bay is a desk lamp stand.",
        "The linked height is for another model.",
        "The height belongs to a different model.",
        "The above description is incorrect.",
        "That statement is false.",
        "Reed Bay used to be a desk lamp.",
    ],
)
def test_named_denial_or_misattributed_quantity(text):
    r = assess(
        "Reed Bay, a desk lamp, has a cord. " + text, owner="Reed Bay", heading="Desk lamps", feature="desk lamps"
    )
    assert r.status != Status.SUPPORTED


@pytest.mark.parametrize(
    "text",
    [
        "The desk lamp lights the technician sells are dim.",
        "The desk lamp lights the shop sells cost extra.",
        "The desk lamp shades in the bin block glare.",
        "The desk lamp stands in the picture hold three lights.",
        "The desk lamp stands near the door support flowers.",
        "The desk lamp covers on the shelf cost a dollar.",
        "The desk lamp covers the shop sells are red.",
        "The desk lamp stands the shop stocks cost extra.",
        "The desk lamp Reed Bay has a patent for works.",
        "The desk lamp Reed Bay has a photo of glows.",
        "Reed Bay, a desk lamp in a fictional story, has a cord.",
    ],
)
def test_nominal_distinct_from_potential_predication(text):
    r = assess(text, owner="Reed Bay", heading="Desk lamps", feature="desk lamps")
    assert r.status != Status.SUPPORTED


def check_learning(text, heading="Desk lamps", owner="Reed Bay", value="14 cm", label="Height", goal=""):
    from app.agent.adaptive import learning
    from app.agent.adaptive.inventory import AttributedDirectory, bind_step
    from app.agent.adaptive.logic import fingerprint
    from app.agent.adaptive.observe import _seal, field_offsets
    from app.security import Policy

    base = "https://sample.invalid/"
    detail = base + "7"
    spec = compile_request(goal or f"Find all {heading.lower()} with a height of at least 12 cm.")
    book = AttributedDirectory(spec, base, Policy(["sample.invalid"]), max_rows=10, max_bytes=100000)

    def add(step, url, title, prose, links, fields):
        quote = " ".join([owner, prose] if prose else [owner, label, value])
        row = dict(
            name=owner,
            text=prose,
            quote=quote,
            role="article" if step == 1 else "profile",
            fields=fields,
            truncated=False,
            links=links,
        )
        row["offsets"] = field_offsets(row["role"], fields.items(), quote)
        sheet = _seal(
            dict(rows=[row], version=1, generation=1, total=1, uncertain=[], truncated=False, heading=title, pages=[]),
            url,
        )
        envelope = bind_step(
            step,
            "local",
            dict(
                url=url, visit_id=step, evaluator_digest=book.digest, inventory=sheet, captured_at=step, http_status=200
            ),
        )
        book.record(step, envelope)

    add(1, base, heading, text, [detail], {})
    book.issued(detail)
    add(2, detail, owner, "", [], {label: value})
    parts = book.items[owner]
    current = book.state["records"][owner]
    scope = learning.Cohort("a", "b", "c", spec.identity, fingerprint({}))
    card = samples.summary(owner, parts)
    proof = samples.observation(scope, spec, samples.requirements(spec), card, parts, current, 2)
    return current["classification"], proof


@pytest.mark.parametrize(
    "text,heading",
    [
        ("Reed Bay is a desk lamp with a profile that belongs to another item.", "Desk lamps"),
        ("Reed Bay is a desk lamp that links to the measurements of another model.", "Desk lamps"),
        ("The bicycle locks the shop sells are expensive.", "Bicycles"),
        ("The phone cases the shop sells are expensive.", "Phones"),
    ],
)
@pytest.mark.parametrize("value", ["14 cm", "7 cm"])
def test_no_unsafe_training_labels(text, heading, value):
    classification, proof = check_learning(text, heading=heading, value=value)
    assert proof is None
    if value == "14 cm":
        assert classification != "match"


claim = "Reed Bay, a desk lamp, has a cord. "


@pytest.mark.parametrize(
    "text,heading",
    [
        ("This field lamp has a handle. The field lamp measurements describe a different item.", "Field lamps"),
        ("This record player has a handle. The record player data belongs to a different item.", "Record players"),
        ("Reed Bay is currently a desk lamp in name only.", "Desk lamps"),
        ("Reed Bay is now a desk lamp on paper only.", "Desk lamps"),
        ("Reed Bay, a desk lamp with a profile for another product, has a cord.", "Desk lamps"),
        (claim + "Reed Bay is not a type of desk lamp.", "Desk lamps"),
        (claim + "Reed Bay is no longer classified as a desk lamp.", "Desk lamps"),
    ],
)
def test_restricted_join(text, heading):
    decision = assess(text, owner="Reed Bay", heading=heading, feature=heading.lower())
    assert decision.status != Status.SUPPORTED, (text, decision.status)


@pytest.mark.parametrize(
    "text",
    [
        "The desk lamp sits on the stand. Only the stand is for sale.",
        "This listing is for the stand. The desk lamp sits on the stand.",
        "The desk lamp sits on the stand. The lamp is not included.",
        "The desk lamp sits on the stand. The offer covers the stand alone.",
    ],
)
def test_restricted_subject(text):
    classification, proof = check_learning(text)
    assert classification == "unknown" and proof is None


@pytest.mark.parametrize(
    "text,heading",
    [
        ("The bicycle locks in the display rust.", "Bicycles"),
        ("The phone cases in the shop sell for a dollar.", "Phones"),
        ("The guitar strings on the rack match the guitar.", "Guitars"),
    ],
)
def test_final_predicate(text, heading):
    classification, proof = check_learning(text, heading=heading)
    assert classification != "match" and proof is None


@pytest.mark.parametrize("line", [
    "The shield covers Mist Point, a brass horn with a fitted lid.",
    "A silver lever holds Mist Point, a brass horn.",
    "Our group carries Mist Point, the brass horn with a metal sleeve.",
    "The brass horn is Mist Point.",
    "This brass horn is Mist Point.",
    "This brass horn with a wooden handle is Mist Point.",
    "The brass horn beside the gate is Mist Point.",
    "Mist Point, a brass horn, comes with a case.",
])
def test_bidirectional_identity_proof(line):
    answer = assess(line, owner="Mist Point", heading="Brass horns", feature="brass horns")
    assert answer.status == Status.SUPPORTED
    assert any("Mist Point" in line[e.start:e.end] for e in answer.findings[0].references
               if e.relation == "support")


@pytest.mark.parametrize("line", [
    "A club carries Mist Point, a brass horn case.",
    "My club may have bought Mist Point, a brass horn.",
    "A club carries Mist Point, a brass horn and a shield.",
    "A club carries Mist Point, a brass horn, and a shield.",
    "The shield covers Mist Point, not a brass horn.",
    "A silver lever holds Mist Point, a brass horn in the blueprint.",
    "Our group carries Mist Point, the brass horn with a profile linked to somebody else.",
    "The brass horn box is Mist Point.",
    "The brass horn in a dream is Mist Point.",
    "This brass horn might be Mist Point.",
    "My example is this brass horn with a handle. The box is Mist Point.",
    "The brass horn under the table is Mist Point's spare instrument.",
    "The brass horn with a metal sleeve is Mist Point's prize.",
    "The brass horn cannot be Mist Point.",
    "The brass horn for Mist Point is made of copper.",
    "The brass horn is Mist Point according to a source.",
    "Someone calls our brass horn Mist Point, an obsolete design.",
    "The brass horn is a recollection of Mist Point.",
    "The picture that shows Mist Point, a brass horn with a fitted lid.",
    "Does the shield protect Mist Point, a brass horn?",
    "The shield covers Mist Point's package, a brass horn.",
    "The shield covers Mist Point, a brass horn with a handle on loan.",
    "The shield covers Mist Point, a brass horn with a handle. It is not really a brass horn.",
    "Mist Point is imaginary. The brass horn is Mist Point.",
])
def test_bidirectional_binding_requires_the_whole_relation(line):
    answer = assess(line, owner="Mist Point", heading="Brass horns", feature="brass horns")
    assert answer.status != Status.SUPPORTED
