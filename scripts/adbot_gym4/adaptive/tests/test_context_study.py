"""Untrusted assertions are classifier input only."""


def test_technical_claims_are_anchored_without_invented_facts():
    from app.agent.adaptive.propositions import hypothesis

    for goal, phrase in [
        ("Check whether its rim has no cracks.", "its rim has no cracks"),
        ("Was the old bridge repaired by Jo?", "the old bridge was repaired by Jo"),
        ("Are the switches sealed or covered?", "the switches are sealed or covered"),
        ("Does the track end before the river?", "the track end before the river"),
    ]:
        assert hypothesis(goal).casefold().rstrip(".") == phrase.casefold()


def test_marginal_views_are_tied_to_one_subject_and_capped():
    from app.agent.adaptive.propositions import views

    facts = [
        {"subject": s, "text": t}
        for s, t in [("A", "One."), ("B", "Two."), ("A", "Three.")]
    ]
    seq = views("Is A closed?", "A", facts)
    assert seq["statement"].indices == (0, 2)
    assert seq["without.0"].indices == (2,)
    assert seq["without.2"].indices == (0,)
    assert "Two" not in str(seq)
    assert not views("Is C closed?", "C", facts)
    assert len(views("Is A closed?", "A", facts * 10)) <= 32


def _judgment(indices, decision, mass=0.9):
    names = ("match", "nonmatch", "unknown")
    return dict(
        prob={v: mass if v == decision else (1 - mass) / 2 for v in names},
        indices=indices,
    )


def test_diagnostic_does_not_ignore_conflicting_subsets_or_hallucinate_evidence():
    from scripts.adbot_gym4.adaptive.studies.context.assess import propose

    cases = {
        "request": _judgment([0, 2], "match"),
        "statement": _judgment([0, 2], "match"),
        "only.0": _judgment([0], "match"),
        "without.2": _judgment([0], "match"),
        "only.2": _judgment([2], "unknown"),
        "without.0": _judgment([2], "unknown"),
    }
    assert propose(cases, "marginal") == ("match", [0])
    cases.update(
        {"only.2": _judgment([2], "nonmatch"), "without.0": _judgment([2], "nonmatch")}
    )
    assert propose(cases, "marginal") == ("unknown", [0, 2])
    assert propose({}, "marginal") == ("unknown", [])


def test_prior_scope_keeps_irreducible_negatives_and_conditional_context():
    from app.agent.adaptive.propositions import hypothesis

    for text in [
        "Never touch the ice.",
        "Do not leave today.",
        "Unless possible, stop.",
    ]:
        assert hypothesis(text) == text
    assert hypothesis("Did she not leave?") == "she did not leave."
    assert hypothesis("Is that really true?") == "that is really true."


def test_width_and_ties_cannot_force_a_conclusion():
    from scripts.adbot_gym4.adaptive.studies.context.assess import propose

    assert propose(
        {
            "request": {
                "indices": [0],
                "prob": {"match": 0.5, "nonmatch": 0.5, "unknown": 0},
            }
        },
        "request",
    ) == ("unknown", [0])
    assert propose(
        {
            "request": {
                "indices": [0],
                "prob": {"match": 0.5, "nonmatch": 0.4, "unknown": 0.1},
            }
        },
        "request",
    ) == ("match", [0])
