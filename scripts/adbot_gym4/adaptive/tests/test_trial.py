"""Commission the evaluator without accessing validation or final data."""

import json

import pytest

from scripts.adbot_gym4.adaptive.grade import grade, roles
from scripts.adbot_gym4.adaptive.trial import HERE, load, project


def population():
    material = json.loads((HERE / "panels.json").read_text())
    return load(HERE / "public" / "phase3", material["phase3"])


def test_no_truth_or_case_identity_in_projection():
    samples, keys = population()
    for item, key in zip(samples, keys, strict=True):
        payload = project(dict(item, label=key["label"], answer=key, private=True))
        assert set(payload) == {"objective", "entity", "passages"}
        assert all(set(x) <= {"text", "source", "subject", "lineage"} for x in payload["passages"])
        assert item["id"] not in json.dumps(payload)


def test_missing_evidence_ambiguous_direction_and_errors():
    samples, keys = population()
    rows = [dict(actual=dict(label=k["label"], evidence=[], contradiction=k["contradiction"]),
                 elapsed_us=1) for k in keys]
    metrics, _ = grade(samples, keys, rows, draws=2)
    assert metrics["macro_f1"] == 1
    assert metrics["counterfactual"]["labels"]["rate"] == 1
    assert metrics["counterfactual"]["evidenced"]["rate"] == 0
    assert metrics["unsupported_acceptance"]["rate"] == 1
    for key, sample, row in zip(keys, samples, rows, strict=True):
        row["actual"]["evidence"] = [i for i, p in enumerate(sample["passages"]) if p["id"] in key["evidence"]]
    metrics, _ = grade(samples, keys, rows, draws=2)
    assert metrics["counterfactual"]["evidenced"]["rate"] == 1
    rows[0] = {"elapsed_us": 0, "error": "timeout"}
    metrics, _ = grade(samples, keys, rows, draws=2)
    assert metrics["correct"]["n"] == len(samples)-1
    assert metrics["counterfactual"]["evidenced"]["n"] == len(samples)//2-1
    rows[0] = {"actual": {"label": "match", "evidence": [True]}, "elapsed_us": 0}
    with pytest.raises(ValueError):
        grade(samples, keys, rows)


def test_manifest_and_exact_character_spans(tmp_path):
    material = json.loads((HERE / "panels.json").read_text())
    (tmp_path / "inputs.jsonl").write_text("{}\n")
    with pytest.raises(ValueError, match="Manifest"):
        load(tmp_path, material["phase1"])
    sample = {"objective": "Find A without B."}
    key = {"mandatory": ["without B"]}
    partial = roles(sample, key, {"roles": {"mandatory": ["B"]}})["mandatory"]
    assert partial["right"] == 1 < partial["expected"]
    assert partial["missed"] == ["without B"]
    with pytest.raises(ValueError):
        roles(sample, key, {"roles": {"mandatory": ["C"]}})
