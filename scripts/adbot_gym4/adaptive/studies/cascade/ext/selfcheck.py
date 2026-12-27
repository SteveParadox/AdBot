"""Local invariants without model calls or public cases."""

from types import SimpleNamespace

import numpy as np
import pytest

from .links import bindings, decide, narrow, validate
from .run import probe


def sample(*pairs):
    return dict(
        entity="Vero",
        objective="Is Vero blue?",
        passages=[dict(subject=subject, text=text) for subject, text in pairs],
    )


def test_explicit_path_closed_and_replayable():
    row = sample(("Witness", "Vero uses R2."), ("R2", "The part is blue."), ("Other", "Blue."))
    links = bindings(row)
    assert [(b["index"], b["kind"]) for b in links] == [(0, "named"), (1, "reference")]
    validate(row, links, [0, 1], "match")
    for refs in ([1], [], [0, 2], [0, 0]):
        with pytest.raises(ValueError):
            validate(row, links, refs, "match")
    for tamper in (dict(start=4), dict(parent=1), dict(kind="direct")):
        with pytest.raises(ValueError):
            validate(row, [links[0] | tamper, links[1]], [0, 1], "match")
    row["passages"][1]["text"] = "The part is red."
    with pytest.raises(ValueError):
        validate(row, links, [0, 1], "match")


def test_rival_spelling_and_other_subject_fail():
    for text in ("Veros", "AVero", "Vero-II", "vero", "X-Vero", "Vero Nine"):
        assert not bindings(sample(("Vero Nine", text)))
    row = sample(("Vero", "Blue."), ("Oran", "Green."))
    old = bindings(row)
    row["passages"][0]["subject"] = "Vera"
    with pytest.raises(ValueError):
        validate(row, old, [0], "nonmatch")


def test_no_transitive_or_request_induced_link():
    row = sample(("Vero", "Details on C7."), ("C7", "See T2."), ("T2", "Blue."))
    row["objective"] += " Include T2."
    assert [b["index"] for b in bindings(row)] == [0, 1]


def trace(values):
    return dict(calls={k: dict(z=z) for k, z in zip(("small", "base", "left", "right"), values, strict=True)})


YES, NO, MAYBE = [0, 3, 0], [3, 0, 0], [0, 0, 3]


def test_conflict_and_unproven_full_view():
    fit = {k: dict(intercept=[0.0] * 3, temperature=1.0) for k in ("small", "base")}
    checks = dict(qualified=False, proof=None, related=True)
    readings = trace([YES, YES, YES, NO])
    assert decide(readings, fit, "joint", checks)[0] == "match"
    assert decide(readings, fit, "signed", checks)[0] == "unknown"
    assert decide(trace([MAYBE, MAYBE, YES, YES]), fit, "recall", checks)[0] == "unknown"
    clean = trace([YES, YES, YES, MAYBE])
    assert decide(clean, fit, "signed", checks | dict(proof="nonmatch"))[0] == "unknown"
    assert decide(clean, fit, "signed", checks | dict(qualified=True))[0] == "unknown"


def test_signed_removal_preserves_dependencies():
    links = bindings(sample(("Vero", "Uses R2."), ("R2", "Blue.")))
    assert narrow(links, trace([YES, YES, YES, MAYBE]), "match") == [0]
    assert narrow(links, trace([YES, YES, MAYBE, YES]), "match") == [0, 1]
    assert narrow(links, trace([YES, [0, 5, 0], YES, MAYBE]), "match") == [0, 1]
    assert narrow(links, trace([YES, YES, YES, MAYBE]), "unknown") == [0, 1]


def test_failed_attempt_is_charged_and_oversize_rejected():
    def fail(*_):
        raise RuntimeError

    for size, expected in ((4, 1), (257, 0)):
        enc = SimpleNamespace(ids=[1] * size, attention_mask=[1] * size)
        model = SimpleNamespace(
            tokenizer=SimpleNamespace(encode=lambda *_: enc), np=np, session=SimpleNamespace(run=fail)
        )
        row = sample(("Oran", "Vero is blue."))
        reply = probe(row, bindings(row), {"small": model}, False)
        assert "error" in reply and len(reply["calls"]) == expected
        assert reply["tokens"] == expected * size


def test_external_speakers_are_retained_and_rivals_never_read():
    from .run import readings

    row = sample(("Witness", "Vero uses R2."), ("R2", "The part is blue."), ("Other", "Unrelated."))
    pairs = list(readings(row, bindings(row), False))
    assert len(pairs) == 4
    assert pairs[0][2] == "Witness: Vero uses R2.\nR2: The part is blue."
    assert all("Unrelated" not in p[2] for p in pairs)
    assert [p[2] for p in pairs[2:]] == pairs[0][2].splitlines()
    for overlay in (dict(label="match"), dict(passages=row["passages"] * 11)):
        with pytest.raises(ValueError):
            bindings(row | overlay)


def test_cached_pair_is_local_and_all_controls_counted():
    row = sample(("Reporter", "Vero is blue."), ("Reporter", "Vero is blue."))
    enc = SimpleNamespace(ids=[1, 2], attention_mask=[1, 1])
    calls = []

    def forward(*_):
        calls.append(True)
        return [np.asarray([YES])]

    model = SimpleNamespace(
        tokenizer=SimpleNamespace(encode=lambda *_: enc), session=SimpleNamespace(run=forward)
    )
    for _ in range(2):
        trace = probe(row, bindings(row), dict(small=model, base=model), False)
        assert trace["tokens"] == 6 and trace["aliases"] == {"right": "left"}
        fit = {k: dict(intercept=[0.0] * 3, temperature=1.0) for k in ("small", "base")}
        for arm, count in (("base", 1), ("joint", 2), ("signed", 3)):
            label, used = decide(trace, fit, arm, dict(qualified=False, proof=None, related=True))
            assert label == "match" and len(used) == count
    assert len(calls) == 6
