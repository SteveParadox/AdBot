"""Only an independent, fresh read can contribute a task-local training example."""

from dataclasses import replace

import pytest

from app.agent.adaptive import learning
from app.agent.adaptive.logic import fingerprint

SCOPE = learning.Cohort("tenant", "workspace", "task", fingerprint("objective"), fingerprint("policy"))
GOAL = "Find modules with width at most 12 cm."


def card(i, *, at=1, signal=None):
    return learning.Card(
        f"Example {i}",
        f"source-{i}",
        f"group-{i}",
        f"template-{i}",
        f"Example {i} {signal or ('broad' if i % 2 else 'narrow')} frame. Design {fingerprint(i)[:12]}",
        at,
    )


def stamp(c, label, *, basis="deterministic", at=2):
    return learning.Label(SCOPE, c.digest, label, basis, "independent-v1", at, (fingerprint([c.entity, label]),))


def support(n, *, shifted=False, start=0, at=1):
    result = []
    for i in range(start, start + n):
        c = card(i, at=at)
        result.append((c, stamp(c, "match" if bool(i % 2) == shifted else "nonmatch", at=at + 1)))
    return result


@pytest.mark.parametrize("method", ["nearest", "prototype", "linear", "few-shot"])
def test_learning_changes_read_priority_only(method):
    pairs = support(36)
    state = learning.fit(SCOPE, GOAL, pairs, method=method, now=2)
    population = [card(i, at=5) for i in range(501, 551)]
    ranks = state.order(SCOPE, GOAL, population, now=5)
    assert sorted(ranks) == list(range(len(population)))
    assert all(i % 2 for i in ranks[:10])
    assert not hasattr(state, "verdict")
    assert state.revision != learning.fit(SCOPE, GOAL, pairs[:-1], method=method, now=2).revision


@pytest.mark.parametrize(
    "change",
    [
        {"basis": "provisional"},
        {"basis": "unresolved"},
        {"verifier": ""},
        {"references": ()},
        {"value": "conflict"},
        {"value": "unknown"},
        {"at": 0},
        {"at": 3},
        {"scope": replace(SCOPE, task="other")},
        {"scope": replace(SCOPE, owner="other")},
        {"card": fingerprint("forged")},
        {"uncertain": True},
    ],
)
def test_no_self_labelling_or_confused_deputy(change):
    pairs = support(10)
    c, proof = pairs[0]
    with pytest.raises(ValueError):
        learning.fit(SCOPE, GOAL, [(c, replace(proof, **change)), *pairs[1:]], now=2)


@pytest.mark.parametrize("key", ["owner", "workspace", "task", "evaluator", "policy", "model", "schema"])
def test_expired_cross_scope_or_changed_prediction_inputs_are_rejected(key):
    state = learning.fit(SCOPE, GOAL, support(10), now=2)
    pool = [card(40, at=3)]
    with pytest.raises(ValueError):
        state.order(replace(SCOPE, **{key: fingerprint("other")}), GOAL, pool, now=3)
    with pytest.raises(ValueError):
        state.order(SCOPE, GOAL + " Exclude changes.", pool, now=3)
    with pytest.raises(ValueError):
        state.order(SCOPE, GOAL, pool, now=10_000_000)


def test_shift_invalidates_use_and_preserves_revision_history():
    state = learning.fit(SCOPE, GOAL, support(40), now=2)
    normal = support(40, start=100, at=5)
    history = state.audit(SCOPE, GOAL, normal, now=6)
    assert history.allowed and history.revision == state.revision and not history.eligible
    inverted = support(40, start=200, at=8, shifted=True)
    harm = state.audit(SCOPE, GOAL, inverted, now=9)
    assert not harm.allowed and harm.reason == "adverse_ordering"
    assert not state.allowed and harm.affected and state.history == [history, harm]
    assert state.order(SCOPE, GOAL, [card(i, at=10) for i in range(600, 620)], now=10) == list(range(20))
    with pytest.raises(ValueError):
        state.audit(SCOPE, GOAL, normal, now=10)


@pytest.mark.parametrize("policy", ["random", "diversity", "uncertainty", "disagreement", "mixed"])
def test_seeded_control_and_sampling_without_replacement(policy):
    pairs = support(24)
    unseen = [c for c, _ in pairs]
    taken, kinds = [], set()
    for _ in range(12):
        a = learning.choose(SCOPE, GOAL, unseen, taken, policy=policy, seed=7, now=2)
        assert a == learning.choose(SCOPE, GOAL, unseen, taken, policy=policy, seed=7, now=2)
        chosen = unseen.pop(a.index)
        taken.append(next(pair for pair in pairs if pair[0] == chosen))
        kinds.add(a.mechanism)
    assert len({c.digest for c, _ in taken}) == 12
    if policy == "mixed":
        assert {"random", "diversity", "uncertainty", "disagreement", "positive", "negative"} <= kinds


@pytest.mark.parametrize("attribute", ["entity", "group", "source", "template", "text", "time"])
def test_no_reusing_related_records_in_calibration_or_monitor(attribute):
    pairs = support(20)
    fresh = support(20, at=3, start=40)
    c, y = fresh[0]
    seen = pairs[0][0]
    if attribute == "time":
        c = replace(c, at=2)
    elif attribute == "text":
        c = replace(c, text=seen.text.replace(seen.entity, c.entity))
    else:
        c = replace(c, **{attribute: getattr(seen, attribute)})
    fresh[0] = c, replace(y, card=c.digest)
    with pytest.raises(ValueError):
        learning.fit(SCOPE, GOAL, pairs, now=4, calibration=fresh)
    state = learning.fit(SCOPE, GOAL, pairs, now=2)
    with pytest.raises(ValueError):
        state.audit(SCOPE, GOAL, fresh, now=4)


def test_calibration_is_separate_and_cannot_promote_or_validate_itself():
    pairs = support(20)
    calibration = support(24, at=3, start=40)
    state = learning.fit(SCOPE, GOAL, pairs, now=4, calibration=calibration)
    assert state.calibrated
    with pytest.raises(ValueError):
        state.audit(SCOPE, GOAL, calibration, now=4)
    outcome = state.audit(SCOPE, GOAL, support(24, at=5, start=90), now=6)
    assert outcome.brier < 0.25 and not outcome.eligible


@pytest.mark.parametrize(
    "n,capacity,exhaustive,why",
    [
        (18, 10, False, "small"),
        (1001, 3, True, "no_amortization"),
        (1000, 1000, True, "full_review"),
        (200, 32, False, "investigate"),
        (10000, 80, True, "capacity"),
    ],
)
def test_no_speculative_savings_on_small_unique_or_exhaustive_jobs(n, capacity, exhaustive, why):
    assert learning.estimate(n, capacity, exhaustive=exhaustive).reason == why


def test_clock_checks_observation_age_separately_from_verification():
    now = 2 * learning.MAX_AGE
    with pytest.raises(ValueError):
        learning.fit(SCOPE, GOAL, [(c, replace(p, at=now)) for c, p in support(4)], now=now)
    learner = learning.fit(SCOPE, GOAL, support(4, at=now - 1), now=now)
    with pytest.raises(ValueError):
        learner.order(SCOPE, GOAL, [card(100)], now=now)
    with pytest.raises(ValueError):
        learner.order(SCOPE, GOAL, [card(105, at=now)], now=now + learning.MAX_AGE)


def test_normalize_lineage_preserving_words_with_embedded_names():
    left = replace(card(10), entity="I", text="A quiet frame made of glass")
    assert left.words == replace(left, entity="Q").words
    a = replace(card(1), entity="Café Plant")
    b = replace(card(90, at=3), entity="  Cafe\u0301  Plant ")
    pairs = [(a, stamp(a, "match")), (card(3), stamp(card(3), "nonmatch"))]
    other = (b, stamp(b, "nonmatch", at=4))
    with pytest.raises(ValueError):
        learning.fit(SCOPE, GOAL, [*pairs, other], now=4)
    state = learning.fit(SCOPE, GOAL, pairs, now=2)
    with pytest.raises(ValueError):
        state.audit(SCOPE, GOAL, [other], now=4)


def test_cost_per_additional_hit_accounts_for_class_balance_and_actual_review_budget():
    from app.agent.adaptive.priority import _forecast

    pairs = support(8)
    # Seven chosen reads and two independent observations among a large pool.
    # At p=0.5, perfect ordering over random pairs gains 1.75 expected
    # additional positives, which take 3.5 reads at the direct rate.
    fast = _forecast(pairs, 9, 8, elapsed_us=80, direct_us=100)
    assert fast["expected_additional_hits"] == 1.75
    assert fast["extra_us"] == 190 and fast["potential_us"] == 350
    assert fast["favorable"]
    assert not _forecast(pairs, 9, 8, elapsed_us=160, direct_us=100)["favorable"]
    assert not _forecast(pairs, 1, 8, elapsed_us=80, direct_us=100)["favorable"]


def test_per_obligation_labels_cannot_be_mixed_with_eligibility_or_validation():
    pairs = support(8)
    c, y = pairs[0]
    pairs[0] = c, replace(y, subtask="observed_fields")
    with pytest.raises(ValueError):
        learning.fit(SCOPE, GOAL, pairs, now=2)
    pairs = [(c, replace(y, subtask="observed_fields")) for c, y in pairs]
    state = learning.fit(SCOPE, GOAL, pairs, now=2)
    with pytest.raises(ValueError):
        state.audit(SCOPE, GOAL, support(20, at=4, start=22), now=5)


def test_no_task_names_in_the_regex_cache(monkeypatch):
    # Even freshly materialized cards can share the interpreter's regex cache.
    import re

    name = "Sensitive Person [51]"
    c = replace(card(10), entity=name, text=f"At {name}, glass, {name}ology")
    original = re.sub

    def guard(pattern, *args, **kwargs):
        assert "sensitive" not in pattern
        return original(pattern, *args, **kwargs)

    monkeypatch.setattr(re, "sub", guard)
    assert c.words == ["at", "glass", "sensitive", "person", "51", "ology"]


def test_ordering_history_bounded_even_across_unrelated_batches(monkeypatch):
    state = learning.fit(SCOPE, GOAL, support(8), now=2)
    monkeypatch.setattr(learning, "MAX_ROWS", 4)
    for _ in range(2):
        for offset in (400, 600):
            state.order(SCOPE, GOAL, [card(offset + i) for i in range(4)], now=2)
    with pytest.raises(ValueError):
        state.order(SCOPE, GOAL, [card(1000)], now=2)


def test_pairwise_benefit_identity_for_all_small_rankings_and_both_classes():
    """This checks cost arithmetic given true ranks. It does not validate the estimated AUC."""
    from itertools import combinations, product
    from app.agent.adaptive.priority import _pair_advantage

    tried = 0
    for n in range(4, 13, 2):
        for labels in product((False, True), repeat=n):
            p = sum(labels) / n
            if p in (0, 1):
                continue
            auc = learning.concordance(list(range(n, 0, -1)), labels)
            actual = sum(high for high, _ in combinations(labels, 2)) / (n * (n - 1) / 2) - p
            assert _pair_advantage(p, auc) * n / (n - 1) == pytest.approx(max(0.0, actual))
            tried += 1
    assert tried == 5446
    assert _pair_advantage(0.3, None) == 0
    assert _pair_advantage(0.3, 0.5) == 0
