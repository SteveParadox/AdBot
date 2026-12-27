"""Bound argument changes must survive deeper review and omission probes."""

import pytest

from app.agent.adaptive.evidence import Passage
from app.agent.adaptive.reasoning import resolve, validated
from app.agent.adaptive.requirements import compile_request


def decide(goal, *texts):
    spec = compile_request(goal)
    facts = [Passage(subject="Marble", text=t, source=str(i)) for i, t in enumerate(texts)]
    resolution = resolve(spec, "Marble", facts, now=1)
    assert validated(spec, "Marble", facts, resolution, now=1)
    return resolution.decision


@pytest.mark.parametrize("area", ["Cromwell", "Port Merrin", "Elden Bay"])
@pytest.mark.parametrize(
    "claim",
    [
        "This agency is outside {}.",
        "Marble is located outside {}.",
        "We are located outside {} and rent equipment.",
        "Our agency is situated outside {}.",
        "This agency is not in {}.",
    ],
)
def test_exclusive_containment_is_negative_evidence_for_a_specific_spatial_requirement(area, claim):
    d = decide(f"Find agencies in {area}.", claim.format(area))
    assert d.status == "contradicted"
    assert d.citations


@pytest.mark.parametrize(
    "claim",
    [
        "This agency serves clients outside Cromwell.",
        "Our agency is outside Cromwell Heights.",
        "This agency is inside or outside Cromwell.",
        "This agency will be located outside Cromwell.",
        "It might be outside Cromwell.",
        "The owner is located outside Cromwell.",
        "This agency is located outside Cromwell on weekends.",
        "We have another location outside Cromwell.",
        "They are located outside Cromwell.",
        "This agency was outside Cromwell.",
    ],
)
def test_other_places_times_roles_and_jurisdictions_do_not_supply_spatial_disproof(claim):
    assert decide("Find agencies in Cromwell.", claim).status != "contradicted"


def test_location_conflict_is_not_an_inclusion():
    d = decide("Find agencies in Flint.", "Our agency is in Flint.", "Marble is located outside Flint.")
    assert d.status == "conflict" and len(d.citations) == 2


@pytest.mark.parametrize("want,actual", [(10, 9), (2, 5), (40, 39)])
@pytest.mark.parametrize(
    "base,unit,subject,feature",
    [
        ("hives", "sections", "hive", "locks"),
        ("planes", "modules", "plane", "levers"),
        ("sessions", "stages", "session", "tests"),
    ],
)
def test_qualified_phrase_does_not_replace_the_first_exact_count(want, actual, base, unit, subject, feature):
    d = decide(
        f"Find {base} with exactly {want} {unit} and no more than 10 {feature}.",
        f"This {subject} consists of {actual} {unit}, with at most 5 {feature}.",
    )
    assert d.status == "contradicted"


@pytest.mark.parametrize(
    "tail",
    [
        "with two more racks if needed",
        "without remote connections",
        "with no more than five racks",
        "with 4 racks per group",
    ],
)
def test_qualifiers_and_same_unit_updates_cannot_be_dropped(tail):
    d = decide("Find boxes with exactly 3 racks.", f"This box consists of 3 racks, {tail}.")
    assert d.status != "supported"


@pytest.mark.parametrize("object_word,pronoun", [("silk", "it"), ("vessels", "them"), ("resin", "it")])
@pytest.mark.parametrize("prefix,suffix", [("I", "myself"), ("We", "ourselves")])
def test_bound_object_and_same_agent_denial_preserve_person(object_word, pronoun, prefix, suffix):
    x = decide(
        f"Find studios that produce {object_word} and test {pronoun} themselves.",
        f"{prefix} produce {object_word} but never test {pronoun} {suffix}.",
    )
    assert x.status == "contradicted" and x.citations


@pytest.mark.parametrize(
    "phrase",
    [
        "We produce films but never test them ourselves.",
        "We produce resin but you never test it yourself.",
        "Other studios produce resin but never test it themselves.",
        "We produce resin but our clients never test it themselves.",
        "We produce resin but rarely test it ourselves.",
        "They never test it themselves.",
        "We produce resin. We never test it ourselves elsewhere.",
        "We produce resin but never test it together.",
        "We produce resin and sometimes test it ourselves.",
    ],
)
def test_unbound_actors_and_mismatched_objects_cannot_disprove_a_reflexive(phrase):
    d = decide("Find studios that produce resin and test it themselves.", phrase)
    assert d.status not in ("contradicted", "supported")


@pytest.mark.parametrize(
    "subject,object_phrase", [("guilds", "sort letters"), ("museums", "show fossils"), ("camps", "teach climbing")]
)
def test_denial_bound_to_the_same_stated_deictic_target(subject, object_phrase):
    d = decide(f"Find {subject} that {object_phrase}.", f"We never {object_phrase} at this {subject[:-1]}.")
    assert d.status == "contradicted"


@pytest.mark.parametrize(
    "tail", ["at that camp", "at their camp", "at this camp in winter", "at this school", "at another camp"]
)
def test_denial_limited_to_an_alternative_site_or_window_is_insufficient(tail):
    d = decide("Find camps that teach climbing.", f"We never teach climbing {tail}.")
    assert d.status != "contradicted"


@pytest.mark.parametrize(
    "act,obj", [("examine", "old files"), ("read", "reports"), ("collect", "images"), ("test", "sensors")]
)
@pytest.mark.parametrize("form", ["It", "This team"])
def test_active_plural_event_can_establish_a_capability_with_a_purpose(act, obj, form):
    d = decide(
        f"Find teams that prepare proposals and that {act} {obj}.",
        "This team prepares proposals.",
        f"{form} {act}s {obj} for the proposals.",
    )
    assert d.status == "supported" and len(d.citations) == 2


@pytest.mark.parametrize(
    "claim",
    [
        "It collects images for another team.",
        "It collects images for the proposals only if allowed.",
        "The client collects images for the proposals.",
        "Images for the proposals are collected by a third party.",
        "It collects images for the proposals?",
        "It may collect images for the proposals.",
        "Its assistants collect images for the proposals.",
        "It wants to collect images for the proposals.",
        "It collects images for the proposals next week.",
        "It allows others to collect images for the proposals.",
        "It collects no images for the proposals.",
        "It previously collected images for the proposals.",
        "It collects images for the proposals of a different team.",
    ],
)
def test_purpose_cannot_assign_an_unverified_activity_to_the_target(claim):
    d = decide("Find teams that prepare proposals and collect images.", "This team prepares proposals.", claim)
    assert d.status != "supported"


def test_possession_for_another_purpose_is_not_a_predicate_of_the_current_subject():
    d = decide(
        "Find labs with devices and spare parts.", "This lab has devices.", "It has spare parts for the devices."
    )
    assert d.status != "supported"


@pytest.mark.parametrize("form", ["It", "This team"])
def test_do_not_change_the_verb_of_a_possible_second_noun_phrase(form):
    # Both "prepare test sensors" and "test the sensors" are possible.
    d = decide(
        "Find teams that prepare proposals and test sensors.",
        "This team prepares proposals.",
        f"{form} tests sensors for the proposals.",
    )
    assert d.status == "insufficient"


@pytest.mark.parametrize(
    "left,right,object_",
    [
        ("collect", "wash", "bottles"),
        ("paint", "glaze", "tiles"),
        ("copy", "print", "charts"),
        ("grow", "sell", "beans"),
        ("test", "repair", "sensors"),
        ("install", "calibrate", "radios"),
        ("read", "store", "old files"),
    ],
)
@pytest.mark.parametrize("mode", ["joined", "repeated", "separate", "reversed"])
def test_joint_predicates_retain_the_same_object_with_or_without_ellipsis(left, right, object_, mode):
    goal = f"Find groups that {left} and {right} {object_}."
    facts = {
        "joined": [f"We {left} and {right} {object_}."],
        "repeated": [f"We {left} {object_} and {right} {object_}."],
        "separate": [f"We {left} {object_}.", f"We {right} {object_}."],
        "reversed": [f"We {right} {object_}. We {left} {object_}."],
    }[mode]
    material = ["Marble is a group.", *facts]
    d = decide(goal, *material)
    assert d.status == "supported" and len(d.citations) == len(material)
    for f in d.findings[1:]:
        proof = next(r for r in f.references if r.relation == "support")
        excerpt = material[d.observations.index(proof.reference)][proof.start : proof.end]
        assert object_ in excerpt


@pytest.mark.parametrize(
    "text",
    [
        "We collect. We wash bottles.",
        "We collect and they wash bottles.",
        "We collect labels and wash bottles.",
        "We collect jars. We wash bottles.",
        "You collect bottles and wash bottles.",
        "We sometimes collect and wash bottles.",
        "We may collect and wash bottles.",
        "We collect and wash bottles if approved.",
        "We collect or wash bottles.",
        "We collect but used to wash bottles.",
        "We did collect and wash bottles.",
        "We will collect and wash bottles.",
        "Other groups collect and wash bottles.",
        "We collect and sell jars. We wash bottles from third parties.",
        "We collect bottles from other groups that wash bottles.",
        "We collect empty boxes. Other groups wash bottles.",
        "We collect jars and wash bottles. We never collect bottles.",
    ],
)
def test_partial_evidence_cannot_fill_in_a_missing_shared_object(text):
    d = decide("Find groups that collect and wash bottles.", "Marble is a group.", text)
    assert d.status != "supported"


@pytest.mark.parametrize("position", [0, 1])
def test_changed_object_does_not_transfer_across_sources(position):
    facts = ["We collect bottles.", "We wash bottles."]
    facts[position] = facts[position].replace("bottles", "bottles of paint only")
    d = decide("Find groups that collect and wash bottles of oil.", "Marble is a group.", *facts)
    assert d.status != "supported"


@pytest.mark.parametrize("actor", ["Marble", "Plume Bend"])
@pytest.mark.parametrize(
    "form",
    [
        "{} is a group that collects and washes bottles.",
        "{} is the group that collects bottles and washes bottles.",
        "{}, a group, collects and washes bottles.",
        "{}, the group, collects bottles and washes bottles.",
        "{} is a group which washes bottles and collects bottles.",
    ],
)
def test_explicit_relative_actor_is_member_and_subject(actor, form):
    material = [Passage(subject=actor, text=form.format(actor), source="news")]
    spec = compile_request("Find groups that collect and wash bottles.")
    result = resolve(spec, actor, material, now=2)
    assert result.decision.status == "supported"
    assert validated(spec, actor, material, result, now=2)


@pytest.mark.parametrize(
    "text",
    [
        "Marble is owned by a group that collects and washes bottles.",
        "Marble is a group whose cousin collects and washes bottles.",
        "Marble and a group that collects and washes bottles work together.",
        "Marble is a group that hopes to collect and wash bottles.",
        "Marble is a group that collects dust and washes bottles.",
        "Marble is a group that collects candles and later washes bottles.",
        "Marble is a group that collected and washed bottles.",
        "Marble is a group that collects, and a partner washes bottles.",
        "Marble, a group, collects and washes bottles when asked.",
        "Marble, a group, never collects and washes bottles.",
        "Marble was a group that collects and washes bottles.",
        "Marble, a group, claims another collects and washes bottles.",
        "Marble, a group, collects and washes bottles for display only.",
        "Marble is a group that collects and washes bottles?",
        "A group that collects and washes bottles is adjacent to Marble.",
        "Marble is not a group that collects and washes bottles.",
        "Another Marble is a group that collects and washes bottles.",
        "Marble is a group that collects and washes bottles. We never wash bottles.",
        "Marble is a group that collects and washes bottles. Marble does not collect bottles.",
        "Marble, a group, may collect and wash bottles.",
    ],
)
def test_restrictive_relative_proof_cannot_cover_another_actor_or_condition(text):
    d = decide("Find groups that collect and wash bottles.", text)
    assert d.status != "supported"


@pytest.mark.parametrize("actor", ["Marble", "This group", "We"])
def test_negative_relative_assertion_blocks_an_independent_match(actor):
    text = "Marble is a group that never collects bottles."
    d = decide("Find groups that collect and wash bottles.", text, f"{actor} collect and wash bottles.")
    assert d.status != "supported"


@pytest.mark.parametrize(
    "claim",
    [
        "We do not collect. We collect and wash bottles.",
        "We never collect and wash bottles. We collect bottles and wash bottles.",
        "We plan to read books and collect bottles and wash bottles.",
        "We encourage others to read books and collect bottles and wash bottles.",
        "We either read books or rent scooters and collect bottles and wash bottles.",
        "We don't rent scooters, collect bottles and wash bottles.",
        "We do not collect and wash bottles. We collect bottles.",
        "We collect bottles. We hope to label and wash bottles.",
        "We collect bottles. Customers wash bottles.",
        "We have collect bottles. We wash bottles.",
    ],
)
def test_shared_argument_cannot_obscure_denial_modality_or_operator(claim):
    assert decide("Find groups that collect and wash bottles.", "Marble is a group.", claim).status != "supported"


@pytest.mark.parametrize(
    "goal,text",
    [
        ("repair and sell kits", "We have repair kits. We sell kits."),
        ("test and repair sensors", "We have test sensors. We repair sensors."),
        ("copy and print charts", "We have copy charts. We print charts."),
    ],
)
def test_event_is_distinct_from_compound_object(goal, text):
    assert decide("Find groups that " + goal + ".", "Marble is a group.", text).status != "supported"


def test_preposition_does_not_distribute_actions():
    assert (
        decide("Find groups with test and repair kits.", "Marble is a group. We test kits. We repair kits.").status
        != "supported"
    )


@pytest.mark.parametrize("relation", ["retracted", "withdrawn"])
def test_withdrawn_first_assertion_with_subsequent_direct_replacement(relation):
    assert (
        decide(
            "Find teams that collect bottles.",
            f"This team collects bottles. This statement is {relation}. Marble never collects bottles.",
        ).status
        == "contradicted"
    )
    assert (
        decide(
            "Find teams that collect bottles.",
            f"This team collects bottles. This statement is {relation}. Marble never collects bottles. We collect bottles.",
        ).status
        == "conflict"
    )


@pytest.mark.parametrize(
    "text",
    [
        "We employ workers who count jars and collect bottles. We wash bottles.",
        "We encourage workers to sort jars and collect bottles. We wash bottles.",
        "We sort jars or buy tools and collect bottles. We wash bottles.",
        "We do not collect. We collect bottles. We wash bottles.",
        "We collect and wash bottles. We never collect.",
    ],
)
def test_transitive_qualification_covers_the_entire_utterance(text):
    assert decide("Find groups that collect and wash bottles.", "Marble is a group.", text).status != "supported"


def test_task_pronoun_may_have_a_different_speaker():
    assert (
        decide(
            "Find groups that collect and wash our bottles.",
            "Marble is a group.",
            "We collect bottles. We wash our bottles.",
        ).status
        != "supported"
    )


@pytest.mark.parametrize("act", ["collect", "wash"])
def test_exact_cell_conflict_against_an_explicit_joint_statement(act):
    spec = compile_request("Find groups that collect and wash bottles.")
    materials = [
        Passage(subject="Marble", source="main", text="This group collects and washes bottles."),
        Passage(subject="Marble", source="other", role="field", label=f"{act} bottles", text="No"),
    ]
    d = resolve(spec, "Marble", materials, now=2)
    assert d.decision.status != "supported" and validated(spec, "Marble", materials, d, now=2)


@pytest.mark.parametrize(
    "claim",
    ["We never wash bottles.", "We never collect.", "We neither collect nor wash bottles.", "We do not wash bottles."],
)
def test_explicit_disproof_of_one_required_predicate(claim):
    assert decide("Find groups that collect and wash bottles.", "Marble is a group.", claim).status == "contradicted"


@pytest.mark.parametrize("claim", ["We never wash jars.", "We never collect magazines.", "We do not rent equipment."])
def test_negation_of_different_clearly_stated_object(claim):
    assert (
        decide(
            "Find groups that collect and wash bottles.", "Marble is a group.", "We collect and wash bottles.", claim
        ).status
        == "supported"
    )


@pytest.mark.parametrize(
    "remark",
    [
        "The previous statement is likely to be withdrawn.",
        "This statement is about a product that was withdrawn.",
        "This statement is far from being withdrawn.",
        "This statement is unlikely to be retracted.",
        "This statement is incorrect if the report is retracted.",
        "This claim is withdrawn. Marble collects bottles but never collects bottles.",
        "This claim is withdrawn. Marble collects bottles but this claim is false.",
    ],
)
def test_non_asserted_corrections_cannot_decide_a_conflict(remark):
    d = decide(
        "Find groups that collect bottles.",
        "Marble is a group.",
        f"Marble does not collect bottles. {remark}"
        + ("" if "This claim is" in remark else " Marble collects bottles."),
    )
    assert d.status != "supported"


@pytest.mark.parametrize("prelude", ["We work with another group.", "Marble works with a group called Granite."])
@pytest.mark.parametrize("again", ["It", "This group"])
def test_implicit_actor_after_an_unresolved_reference(prelude, again):
    d = decide(
        "Find groups that collect and wash bottles.",
        "Marble is a group.",
        f"{prelude} {again} collects bottles. We wash bottles.",
    )
    assert d.status != "supported"


@pytest.mark.parametrize(
    "negative",
    [
        "Bottles are not collected by Marble.",
        "No bottles are collected by Marble.",
        "The group never collects bottles.",
    ],
)
def test_explicit_passive_opposition_to_the_distributed_argument(negative):
    assert (
        decide(
            "Find groups that collect and wash bottles.",
            "Marble is a group.",
            "We collect bottles. We wash bottles.",
            negative,
        ).status
        != "supported"
    )


@pytest.mark.parametrize("phrase", ["near me", "near us", "for you", "by myself"])
def test_new_speaker_cannot_supply_a_first_or_second_person_referent(phrase):
    assert (
        decide(
            f"Find groups that collect and wash bottles {phrase}.",
            "Marble is a group.",
            f"We collect bottles {phrase}. We wash bottles {phrase}.",
        ).status
        != "supported"
    )


@pytest.mark.parametrize("referent", ["That assertion", "The previous sentence", "This statement", "The claim above"])
@pytest.mark.parametrize("prefix", ["", "Marble is a club. "])
def test_clear_disavowal_and_fresh_same_subject_replacement(referent, prefix):
    stated = prefix + "Marble designs toys. " + referent + " is false."
    goal = "Find clubs that design toys."
    assert decide(goal, stated).status == "insufficient"
    assert decide(goal, stated + " Marble does not design toys.").status == "contradicted"
    # A repeated claim cannot disappear when only the most recent one is withdrawn.
    assert decide(goal, "Marble designs toys. " + stated + " Marble does not design toys.").status == "conflict"
