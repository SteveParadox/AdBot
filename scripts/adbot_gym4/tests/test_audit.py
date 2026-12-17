from scripts.adbot_gym4 import audit, frozen


def test_failed_model_is_not_evidence_of_appropriate_abstention():
    case = next(c for c in frozen.load("development") if c.task == "membership" and c.answer == "unknown")
    row = {"id": case.id, "actual": [{"prediction": "unknown", "evidence": "", "method": "unavailable"}]}
    trial = {"rows": [row]}
    check = audit.inspect([case], trial)
    assert check["semantic_measurement_errors"] == {"in_band_failure": 1}
    assert not check["semantic_measurement_usable"]
    row["actual"][0]["method"] = "insufficient"
    assert audit.inspect([case], trial)["semantic_measurement_usable"]


def test_missing_method_invalidates_measurement():
    case = next(c for c in frozen.load("development") if c.task == "membership")
    for result in (None, [], [{}], [{"method": "", "prediction": "match"}]):
        check = audit.inspect([case], {"rows": [{"id": case.id, "actual": result}]})
        assert not check["semantic_measurement_usable"]
