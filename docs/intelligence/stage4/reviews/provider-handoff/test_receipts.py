"""Verify the offline archive without running the application or relying on worker exit status."""

import hashlib
import json
from pathlib import Path

import pytest

import compare
import durable
import interruptions

ROOT = Path(__file__).resolve().parent
PANELS = {
    "provider-handoff-v1": compare.EXPECTED,
    "provider-interruptions-v1": interruptions.EXTRA,
    "provider-durable-v1": durable.CASES,
}


def read(path):
    receipt = json.loads(path.read_text(encoding="utf-8"))
    scripts = {"compare.py", "probe.py"}
    if receipt["protocol"] == "provider-interruptions-v1":
        scripts.add("interruptions.py")
    elif receipt["protocol"] == "provider-durable-v1":
        scripts.add("durable.py")
    assert receipt["source_sha256"] == {
        filename: hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() for filename in scripts
    }
    return receipt


@pytest.mark.parametrize("path", sorted(ROOT.glob("*.json")), ids=lambda path: path.name)
def test_archived_receipt(path):
    receipt = read(path)
    protocol = receipt["protocol"]
    definitions = PANELS[protocol]
    assert receipt["results"]
    for run in receipt["results"]:
        assert [case["name"] for case in run["samples"]] == list(definitions)
        assert run["total"] == len(definitions)
        assert run["passed"] == sum(not case["failed_checks"] for case in run["samples"])
        for case in run["samples"]:
            assert not case.get("exposed")
            if protocol == "provider-handoff-v1":
                assert compare.grade(case) == case["failed_checks"]
            if protocol == "provider-durable-v1":
                stage, _, count, prompt, completion = definitions[case["name"]]
                assert case["outcome"] == ("ok" if stage == "normal" else "CancelledError")
                assert case["trigger"] == ([] if stage == "normal" else [stage])
                assert case["wire_count"] == count
                assert case["quota"] == [count, prompt + completion]
                matched = case["task"][1:] == [prompt, completion]
                assert case["failed_checks"] == ([] if matched else ["task_tokens"])


def test_combined_runtime(monkeypatch):
    """Require all three complete panels on one corrected runtime before sign-off."""
    records = [read(ROOT / name) for name in ("final.json", "interruptions-final.json", "durable-final.json")]
    assert [record["protocol"] for record in records] == list(PANELS)
    assert all(len(record["results"]) == 1 for record in records)
    runs = [record["results"][0] for record in records]
    assert len({(run["revision"], run["app_tree"]) for run in runs}) == 1
    for run in runs:
        assert run["passed"] == run["total"]
    for case in runs[1]["samples"]:
        name = case["name"]
        monkeypatch.setitem(compare.EXPECTED, name, interruptions.EXTRA[name])
        assert not compare.grade(case)
        assert case["cancel_trigger"] == (["after_sql_commit"] if name.startswith("cancel_") else [])
        assert case["sql"]["A"][2] == (62.5 if name == "success_low_quota" else 0)
        if name.startswith("slow_") and name != "slow_health":
            assert [row[1] for row in case["wire"]] == ["json_schema", "json_object"]


def test_executor_stop_and_reconciliation():
    """Supplemental stop checks use a separately frozen, real executor workload."""
    receipts = sorted((ROOT / "cleanup").glob("*.json"))
    assert ROOT / "cleanup" / "final.json" in receipts
    for path in receipts:
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["protocol"] == "provider-executor-wait-v1"
        assert document["source_sha256"] == {
            filename: hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
            for filename in ("compare.py", "probe.py", "cleanup/check.py")
        }
        for run in document["results"]:
            rows = run["samples"]
            assert [(row["executor"], row["delayed"]) for row in rows] == [
                (mode, delayed) for mode in ("standalone", "managed") for delayed in (False, True)
            ]
            assert run["total"] == len(rows) == 4
            assert run["passed"] == sum(not row["failed_checks"] for row in rows)
            for row in rows:
                assert row["calls"] == 1 and row["cancelled"]
                if row["delayed"]:
                    assert row["quota"] in ([1, 19], [0, 0])
                    assert row["stopped_while_blocked"] == (not row["failed_checks"])
                else:
                    assert row["quota"] == [0, 0]
            if path.name == "final.json":
                assert run["passed"] == 4
                assert run["revision"] == read(ROOT / "final.json")["results"][0]["revision"]
