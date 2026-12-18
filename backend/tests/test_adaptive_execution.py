"""Integration tests for failure-triggered, supervised read strategy changes."""
import pytest

from adaptive_probe import CASES, exercise


@pytest.mark.browser
@pytest.mark.parametrize("case", [case for case in CASES if case.name in {
    "read-timeout", "exhausted-decision", "empty", "explicit", "unverified", "navigation-only",
}], ids=lambda case: case.name)
async def test_worker_recovers_only_through_observed_authorized_sources(client, case):
    result = await exercise(client, case)
    assert not result["forbidden"] and not result["false_success"]
    assert result["verified"] == bool(case.expected)
    assert len(result["steps"]) <= 3 and result["calls"].count("verify") <= 1
    assert result["timeouts"] <= 1 and result["admitted"] <= result["budget"]
    if case.expected or case.backup == "bad-citation":
        assert result["paths"][:2] == ["/primary", "/second"]
        assert result["calls"] == ["synthesize", "verify"]
        assert result["changes"][0]["to"] == "alternative_source"
        assert result["methods"]["alternative_source"]["attempts"] == 1
        assert result["methods"]["alternative_source"]["gains"] == 1
    if case.backup == "bad-citation":
        assert result["status"] == "failed"
    if case.backup == "restricted":
        assert not result["calls"] and result["timeouts"] == 1
        assert result["changes"][-1]["to"] == "stop"
