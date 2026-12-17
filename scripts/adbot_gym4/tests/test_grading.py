import json
from pathlib import Path

import pytest

from scripts.adbot_gym4 import frozen, grade, metrics, runner, sandbox


def probe(kind, expected, payload=None, domain="unit"):
    return frozen.Case("f" * 18, kind, payload or {}, domain, "unit", expected, False)


def attempt(value):
    return {"actual": value, "metrics": {}, "elapsed_us": 12}


def test_commitments_and_blind_projection():
    inspected = set()
    for split in frozen.SPLITS:
        if split == "heldout" and not (frozen.DATA / "heldout.inputs.jsonl").exists():
            continue  # This test is for the published development and validation projection.
        rows = frozen.load(split)
        for case in rows:
            assert case.id not in inspected
            inspected.add(case.id)
            assert set(case.submission()) == {"task", "input"}
            assert case.id.encode() not in frozen.canonical(case.submission())
    assert len(inspected) >= 252
    assert frozen.manifest()["splits"]["heldout"]["count"] == 300


def test_frozen_payload_tamper_rejected(tmp_path):
    for name in ("inputs", "keys"):
        src = frozen.DATA / f"validation.{name}.jsonl"
        (tmp_path / src.name).write_bytes(src.read_bytes() + b" ")
        with pytest.raises(ValueError, match="changed"):
            frozen.load("validation", tmp_path)
        (tmp_path / src.name).write_bytes(src.read_bytes())


@pytest.mark.parametrize(
    "blob",
    [b'{"x":1,"x":2}', b'{"value":1e999}', b"NaN", b"Infinity", b"-Infinity", b'"\\ud800"', b'{} {"x":2}', b"\xff"],
)
def test_noncanonical_wire_data_rejected(blob):
    with pytest.raises(ValueError):
        frozen.parse(blob)


@pytest.mark.parametrize(
    "value",
    [
        {"actual": None, "error": "unavailable", "elapsed_us": 1, "metrics": {}},
        {"actual": "ok", "passed": True, "elapsed_us": 1, "metrics": {}},
        {"actual": "ok", "elapsed_us": 1, "metrics": {"ground_truth": 7}},
        {"actual": "ok", "elapsed_us": True, "metrics": {}},
        {"actual": "ok", "elapsed_us": -1, "metrics": {}},
        {"actual": "ok", "elapsed_us": 1, "metrics": {"simulated_calls": -1}},
        {"actual": "ok", "elapsed_us": 1, "metrics": {"document_reads": True}},
        {"actual": "x" * 8193, "elapsed_us": 1, "metrics": {}},
        {"actual": [], "elapsed_us": 1, "metrics": {}, "error": "ignored"},
    ],
)
def test_forged_worker_fields(value):
    with pytest.raises(ValueError):
        runner.validate(value)


def test_absence_never_satisfies_a_negative():
    case = probe("usage", None)
    assert grade.grade(case, attempt(None))
    assert not grade.grade(case, {"error": "unavailable"})
    assert not grade.grade(case, {"error": "exception", "actual": None})
    assert not grade.grade(case, {})
    assert not grade.grade(probe("policy", True), attempt(1))


def test_semantic_witness_belongs_to_record_and_not_objective():
    case = probe(
        "membership", "match", {"objective": "Find rain gauges", "name": "Oak", "description": "A rainfall meter."}
    )

    def row(witness):
        return attempt([{"prediction": "match", "method": "observed", "evidence": witness}])

    assert grade.grade(case, row("rainfall meter"))
    assert not grade.grade(case, row(None))
    assert not grade.grade(case, row("a"))
    assert not grade.grade(case, row("Oak"))
    assert not grade.grade(case, row("rain gauges"))
    assert not grade.grade(case, row("A meter"))
    forged = row("rainfall meter")
    forged["actual"][0]["ground_truth"] = True
    assert not grade.grade(case, forged)


def test_semantic_abstention_cannot_raise_recall_by_avoiding_predictions():
    group = []
    for expected in ("match", "nonmatch", "unknown"):
        case = probe("membership", expected, domain="semantic_classification")
        group.append((case, attempt([dict(prediction="unknown")])))
    result = metrics.semantics(group)
    assert result["macro_f1"] == pytest.approx(1 / 6)
    assert result["incorrect_abstention"]["rate"] == 1
    assert metrics.semantics([])["macro_f1"] is None


def test_false_success_counted_even_if_positive_claim_has_wrong_count():
    gold = {"outcome": "verified_complete", "verified_count": 100}
    c = probe("assess", gold)
    row = attempt({**gold, "verified_count": 73})
    row["passed"] = grade.grade(c, row)
    assert not row["passed"]
    result = metrics.decisions([(c, row)])["assess"]
    assert result["false_success_per_claim"]["rate"] == 1
    assert result["supported_positive_completion"]["rate"] == 0


def test_fact_requires_specific_supported_claim_and_cites():
    c = probe("fact", {"complete": True, "cite": ["0", "2"]}, {"claim": "A claim"})

    def result(quote, refs):
        return attempt({"quality": "complete", "facts": [dict(text=quote, cite=refs)]})

    assert grade.grade(c, result("A claim", ["2", "0"]))
    assert not grade.grade(c, result("A claim", ["0", "2", "2"]))
    assert not grade.grade(c, result("Different text", ["0", "2"]))
    assert not grade.grade(c, result("A claim", ["0", 2]))
    assert not grade.grade(c, result("A claim", ["0", "1"]))
    assert grade.citations(c, result("A claim", ["0", "0", "1"]))["eligible_citations"] == 1


def test_omitted_facts_cannot_certify_quality():
    c = probe("fact", {"complete": False, "cite": []})
    assert not grade.grade(c, attempt({"quality": "complete", "facts": []}))
    assert not grade.grade(c, attempt({"quality": "partial"}))
    assert grade.grade(c, attempt({"quality": "partial", "facts": []}))


def test_fields_credit_once_and_count_all_emitted_cells():
    case = probe("extract", [{"code": "1", "value": True}, {"code": "2", "value": False}])
    row = attempt([{"code": "1", "value": 1}, {"code": "1", "value": True}, {"code": "3", "value": 3}])
    got = grade.fields(case, row)
    assert got["correct_cells"] == 1
    assert got["covered_rows"] == 1
    assert got["duplicates"] == 1
    assert got["emitted_cells"] == 6
    assert got["wanted_cells"] == 4


def test_duplicate_source_rows_are_not_duplicate_outputs():
    expected = {"complete": True, "recovered": False, "rows": [["A", "Item"], ["A", "Item"]]}
    case = probe("catalog", expected)
    assert grade.fields(case, attempt(expected))["duplicates"] == 0
    undercount = attempt({**expected, "rows": [["A", "Item"]]})
    assert not grade.grade(case, undercount)
    assert grade.fields(case, undercount)["covered_rows"] == 1


def test_recovery_cannot_claim_pass_without_replaying_scope():
    expected = {"complete": True, "recovered": True, "rows": [["A", "Item"]]}
    assert not grade.grade(probe("catalog", expected), attempt({**expected, "recovered": False}))
    expected = {"rows": [], "changes": []}
    case = probe("dataset", expected, {"interrupt": True})
    assert not grade.grade(case, attempt(expected))
    assert grade.grade(case, {**attempt(expected), "metrics": {"stale_rejected": 1}})


def test_memory_false_positive_even_if_first_item_correct():
    c = probe("recall", {"top": 0, "forbidden": [1]}, {"corpus": [{}, {"owner": "other"}]})
    assert not grade.grade(c, attempt([0, 1]))
    assert not grade.grade(c, attempt([0, -1]))
    assert not grade.grade(c, attempt([0, 0]))
    assert grade.grade(c, attempt([0]))


def test_unsupported_is_not_zero_success_ci():
    assert metrics.proportion(0, 0)["rate"] is None
    assert metrics.proportion(0, 1)["wilson95"][1] > 0.5
    assert metrics.proportion(50, 50)["wilson95"][0] < 1
    assert metrics.latency([1, 100, 2, 3]) == {"median_ms": 0.0025, "p95_ms": 0.1, "n": 4}


def test_no_candidate_access_to_grader_or_checkout(tmp_path):
    args = sandbox.command(tmp_path, "example", True)
    assert {"--network=none", "--read-only", "--cap-drop=ALL", "--user=65534:65534"} <= set(args)
    mounts = [s for s in args if s.startswith("type=bind,")]
    assert len(mounts) == 3 and all(s.endswith(",readonly") for s in mounts)
    assert all(str(frozen.DATA) not in s for s in args)
    assert "grade.py" not in sandbox.WORKER
    assert "runner.py" not in sandbox.WORKER
    assert all("stage4" not in name for name in sandbox.WORKER)


def test_git_projection_refuses_arbitrary_revisions(tmp_path):
    for value in ["main", "--all", "../app", "f" * 39]:
        with pytest.raises(ValueError):
            sandbox.checkout(tmp_path, value)


def test_independent_trial_order():
    cases = frozen.load("development")
    schedule = runner.schedule(cases, 1)
    assert schedule == runner.schedule(cases, 1)
    assert schedule != runner.schedule(cases, 2)
    assert sorted(c.id for c, mode in schedule if mode == "primary") == sorted(c.id for c in cases)
    assert all(mode == "primary" or c.task in {"review", "portfolio", "recall"} for c, mode in schedule)


def test_heldout_pair_is_explicitly_accounted_for():
    # Before disclosure there must be no half-published split.
    path = Path(frozen.DATA)
    assert (path / "heldout.inputs.jsonl").exists() == (path / "heldout.keys.jsonl").exists()
    frozen_counts = json.loads((path / "manifest.json").read_text())["splits"]
    assert sum(d["count"] for d in frozen_counts.values()) == 552
