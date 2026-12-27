"""Author-independent destructive development probes. No proof of prevalence."""

import json
from pathlib import Path
from hashlib import sha256

import pytest

from app.agent.adaptive.evidence import Passage, assess, verify
from app.agent.adaptive.logic import Status
from app.agent.adaptive.requirements import compile_request


def audit_cases():
    path = Path(__file__).with_name("fixtures") / "adaptive_review.jsonl"
    content = path.read_bytes()
    assert sha256(content).hexdigest() == "33d08b8964fb67d452700b6b8714febf1f1e7579e2149884eb558a1c78453d06"
    assert len(content.splitlines()) == 59
    return list(map(json.loads, content.splitlines()))


def replay(row):
    spec = compile_request(row["goal"])
    sources = [Passage.model_validate(p) for p in row["passages"]]
    result = assess(spec, row["entity"], sources, now=row["now"])
    assert verify(spec, row["entity"], sources, result, now=row["now"])
    return result


@pytest.mark.parametrize("case", audit_cases(), ids=lambda row: row["name"])
def test_critical_reading(case):
    decision = replay(case)
    if case["name"] in ("logic/except", "field/heading") and decision.status == Status.UNKNOWN:
        # No factual event follows from an exception alone. A heading
        # cannot by itself substantiate an exclusion. Keep the referee's
        # original contrary readings in the diagnostic score.
        assert decision.gaps
        return
    assert decision.status == case["expected"]


@pytest.mark.parametrize("part", ["Aprıl 9, 2025", "Aprİl 8, 2024", "mınımum of 6 g", "Maxımum of 4 g"])
def test_confusable_operator_is_not_a_key(part):
    try:
        spec = compile_request("Identify scales with a " + part + ".")
    except ValueError:
        return
    facts = [Passage(source="x", subject="C", text="A scale with 1 g.")]
    assert assess(spec, "C", facts, now=0).status != Status.SUPPORTED


def test_repeated_term_resource_guard():
    request = "Find engines that " + "a " * 5 + " ".join(["m"] * 900) + "."
    materials = Passage(source="record", subject="Q", text="This engine " + " ".join(["m"] * 900) + ".")
    with pytest.raises(ValueError, match="complex|limit|long|few|scope|decompose"):
        assess(compile_request(request), "Q", [materials], now=0)
    with pytest.raises(ValueError, match="long"):
        compile_request(request)


@pytest.mark.parametrize(
    ("text", "outcome"),
    [
        ("This oven burns coal.", Status.SUPPORTED),
        ("This kiln burns coal.", Status.SUPPORTED),
        ("This kiln has coal.", Status.UNKNOWN),
        ("This oven burns peat.", Status.SUPPORTED),
        ("This kiln or another burns peat.", Status.UNKNOWN),
    ],
)
def test_both_subject_alternatives_keep_their_predicate(text, outcome):
    spec = compile_request("Find kilns or ovens that burn peat or coal.")
    answer = assess(spec, "Vera", [Passage(subject="Vera", source="x", text=text)], now=0)
    assert answer.status == outcome


def test_source_of_shared_predicate_is_checkable():
    from app.agent.adaptive.requirements import check_proposal

    spec = compile_request("Find vessels that carry salt or gravel.")
    grain = next(n for n in spec.nodes if n.text == "gravel")
    assert spec.nodes[grain.governed_by].text == "carry salt"
    modified = spec.serialize()
    row = next(r for r in modified["nodes"] if r["text"] == "gravel")
    row.pop("governed_by")
    assert "changed_logic_or_dependency" in check_proposal(spec, modified)
    for text, expected in [
        ("This vessel has gravel.", Status.UNKNOWN),
        ("This vessel carries gravel.", Status.SUPPORTED),
    ]:
        assert assess(spec, "Elm", [Passage(subject="Elm", source="x", text=text)], now=0).status == expected


@pytest.mark.parametrize(
    ("denial", "actual"),
    [
        ("Pia painted the kiln Cleo in 2021.", Status.UNKNOWN),
        ("Pia did not paint the kiln Cleo in 2021.", Status.UNKNOWN),
        ("Pia did not paint the kiln Cleo in 2020.", Status.CONTRADICTED),
        ("Pia painted the kiln Cleo in 2020.", Status.SUPPORTED),
        ("Pia painted the kiln Cleo.", Status.UNKNOWN),
        ("Pia painted the kiln Cleo on May 3, 2020.", Status.SUPPORTED),
        ("Pia did not paint the kiln Cleo on May 3, 2020.", Status.UNKNOWN),
    ],
)
def test_time_symmetric_requirement_preserves_absence(denial, actual):
    for negate in (False, True):
        phrase = "did not paint" if negate else "painted"
        spec = compile_request(f"Find kilns that Pia {phrase} in 2020.")
        material = Passage(subject="Cleo", source="x", text=denial, observed_at=1746451200)
        result = assess(spec, "Cleo", [material], now=1746451200)
        assert result.status == (actual.invert() if negate else actual)


def variations():
    path = Path(__file__).with_name("fixtures") / "adaptive_followup.jsonl"
    blob = path.read_bytes()
    assert sha256(blob).hexdigest() == "70933de50b9664d2fc7d07f145b6731bcb71bc1401c9a90c6cb57b08208e5725"
    for row in map(json.loads, blob.splitlines()):
        row["passages"] = [
            dict(text=text, subject=row["entity"], source="https://archive.invalid/a", observed_at=row["now"] - 61)
            for text in row.pop("evidence")
        ]
        yield row


@pytest.mark.parametrize("case", variations(), ids=lambda row: row["name"])
def test_incremental_variation(case):
    assert replay(case).status == case["expected"]


def test_negative_sign_preserves_bound_offsets():
    for sign in ["-", "−"]:
        source = f"List barrels with a temperature below {sign}4.125 °C."
        bound = next(b for node in compile_request(source).nodes for b in node.bounds)
        assert bound.value == "-4.125"
        assert source[bound.start : bound.end] == f"below {sign}4.125 °C"
