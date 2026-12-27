"""Non-model checks for the public study only."""

from .infer import execute
from .policy import ARM, classify, inspect


def example(*parts):
    return dict(
        id="sample",
        objective="Find the violet triangles.",
        entity="A",
        passages=[dict(subject=owner, text=text) for owner, text in parts],
    )


def readings(row, labels):
    refs = [i for i, p in enumerate(row["passages"]) if p["subject"] == row["entity"]]
    names = (
        ["small", "base", "left", "right"]
        if len(refs) > 1
        else ["small", "base", "scope_small", "scope_base"]
    )
    trace = dict(
        refs=refs,
        mismatches=[i for i in range(len(row["passages"])) if i not in refs],
        qualifier=False,
        calls={
            k: {"z": [10.0 if i == y else 0.0 for i in range(3)]} for k, y in zip(names, labels, strict=False)
        },
    )
    fit = {n: dict(intercept=[0.0] * 3, temperature=1.0) for n in names}
    return trace, fit


def test_no_direct_premise():
    row = example(("B", "Violet triangles."))
    trace = execute(row, {})
    assert not trace["calls"] and "error" not in trace
    for arm in ARM:
        label, _, calls = classify(trace, {}, arm, inspect(row, trace))
        assert label == "unknown" and not calls


def test_opposition_is_a_hold():
    row = example(("A", "The triangle is violet."), ("A", "The triangle is not violet."))
    trace, fit = readings(row, [1, 1, 1, 0])
    label, refs, calls = classify(trace, fit, "cascade", inspect(row, trace))
    assert (label, refs, len(calls)) == ("unknown", [0, 1], 4)


def test_prefix_does_not_need_unread_scores():
    row = example(("A", "Its colour resembles violet."))
    trace, fit = readings(row, [1])
    label, refs, calls = classify(trace, fit, "cascade", inspect(row, trace))
    assert (label, refs, calls) == ("match", [0], ["small"])


def test_no_support_from_a_partial_premise():
    row = example(("A", "A triangle."), ("A", "A violet object."))
    trace, fit = readings(row, [2, 2, 1, 1])
    label, _, _ = classify(trace, fit, "deep", inspect(row, trace))
    assert label == "unknown"


def test_no_foreign_premise_or_decisive_reference():
    from .infer import plan

    row = example(("B", "Other record"), ("A", "Violet triangles are here"))
    trace, fit = readings(row, [1, 1, 1, 1])
    for _, _, premise, _ in plan(row, {}):
        assert "Other record" not in premise
    for arm in ARM:
        label, refs, _ = classify(trace, fit, arm, inspect(row, trace))
        if label != "unknown":
            assert refs == [1]


def test_untrusted_fields_and_limits_are_errors():
    row = example(("A", "Violet."))
    for invalid in (dict(row, label="match"), dict(row, passages=row["passages"] * 33)):
        trace = execute(invalid, {})
        assert trace["error"] == "ValueError" and not trace["calls"]


def test_count_failed_attempts_and_refuse_oversize_pairs():
    import numpy
    from types import SimpleNamespace

    class Failure:
        def run(self, *_):
            raise RuntimeError("failed before logits")

    def trace(size):
        enc = SimpleNamespace(ids=[1] * size, attention_mask=[1] * size)
        encoder = SimpleNamespace(
            session=Failure(), np=numpy, tokenizer=SimpleNamespace(encode=lambda *_: enc)
        )
        return execute(example(("A", "Violet.")), {"small": encoder})

    failed = trace(4)
    assert failed["error"] == "RuntimeError" and failed["tokens"] == 4 and len(failed["calls"]) == 1
    over = trace(257)
    assert over["error"] == "ValueError" and over["tokens"] == 0 and not over["calls"]


def test_citation_ablation_requires_a_full_context_verdict():
    row = example(("A", "A violet triangle."), ("A", "Colours."))
    for full, expected in ((1, [0]), (2, [0, 1])):
        trace, fit = readings(row, [full, full, 1, 2])
        label, refs, _ = classify(trace, fit, "witness", inspect(row, trace))
        assert refs == expected
        assert label == ("match" if full == 1 else "unknown")


def test_a_qualification_cannot_be_turned_into_permission():
    row = example(("A", "The triangle might be violet."))
    trace, fit = readings(row, [1, 1, 1, 1])
    for arm in ("cascade", "checked_base", "deep"):
        label, _, calls = classify(trace, fit, arm, inspect(row, trace))
        assert label == "unknown"
        if arm == "cascade":
            assert not calls


def test_nested_pair_reuse_is_local_to_a_single_case():
    import numpy
    from types import SimpleNamespace

    row = example(("A", "A violet shape."), ("A", "A violet shape."))
    enc = SimpleNamespace(ids=[1, 2, 3], attention_mask=[1, 1, 1])
    seen = []

    class Model:
        def run(self, *_):
            seen.append(True)
            return [numpy.array([[0.0, 1.0, 0.0]])]

    model = SimpleNamespace(session=Model(), np=numpy, tokenizer=SimpleNamespace(encode=lambda *_: enc))
    for _ in range(2):
        result = execute(row, dict(small=model, base=model))
        assert result["aliases"] == {"right": "left"}
        assert len(result["calls"]) == 3 and result["tokens"] == 9
    assert len(seen) == 6


def test_explicit_attribution_gap_only_on_abstentions():
    from .policy import replay

    row = example(("B", "A violet triangle."))
    answer = replay(row, execute(row, {}), {}, "cascade")
    assert answer["calls"] == 0 and answer["tokens"] == 0
    assert answer["actual"]["label"] == "unknown"
    assert answer["actual"]["attribution_gap"] == [0]
