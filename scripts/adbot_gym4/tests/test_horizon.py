"""Adversarial checks on disjoint miniature receipts. No acceptance input is used."""

from copy import deepcopy
from pathlib import Path

import pytest

from scripts.adbot_gym4.horizon_assessment import (
    application,
    grading,
    protocol,
    report,
    simulation,
    transport,
    trial,
)

PREFIX = "http://127.0.0.1:39001"
SENTENCE = "The east wall is 32 feet long."


def fixture(*, complete=True, rows=False):
    columns = ["Artist", "Medium", "Public email"]
    cells = ["Ord", "Clay", "studio@example.org"]
    table = (
        "<table><tr><th>Artist</th><th>Medium</th><th>Public email</th></tr>"
        "<tr><td>Ord</td><td>Clay</td><td>studio@example.org</td></tr></table>"
    )
    page = table if rows else f"<p>{SENTENCE}</p>"
    task = dict(
        objective="Describe the registered item.",
        criteria=[],
        steps=5,
        parallel=False,
        fault="",
        provider="off",
        form=False,
        training=None,
        routes={"/": [{"code": 200, "html": page}]},
    )
    key = dict(family=5, complete=complete, kind="facts", facts=[{"source": "/", "text": SENTENCE}], reads=["/"])
    result = application.output({"partial": not complete, "verification": {"complete": complete}})
    url = PREFIX + "/"
    if rows:
        ref = "capture-1"
        key = dict(
            family=1,
            complete=complete,
            kind="table",
            columns=columns,
            rows=[cells],
            reads=["/"],
            requested=1 if complete else 2,
            draft="Medium",
            changes=None,
        )
        quote = " | ".join(columns) + "\n" + " | ".join(cells)
        result["records"].append(
            dict(identity=cells[0], fields=dict(zip(columns, cells, strict=True)), step_id=1, source_url=url)
        )
        result["report"].update(requested=key["requested"], qualifying=1)
        if complete:
            result["report"]["drafts"].append(
                dict(identity="Ord", contact=cells[2], status="draft", evidence_id=ref, body="Ord — Clay")
            )
    else:
        ref, quote = "w", SENTENCE
        if complete:
            result["claims"].append(dict(text=quote, evidence_ids=[ref]))
    result["evidence"].append(dict(id=ref, quote=quote, step_id=1, url=url))
    step = dict(
        id=1,
        number=1,
        url=url,
        http_status=200,
        visible_text=" ".join(cells) if rows else SENTENCE,
        status="succeeded",
        action="CAPTURE_RECORDS" if rows else "OBSERVE",
        origin="",
    )
    status = "completed" if complete else "failed"
    db = dict(
        complete=complete,
        status=status,
        mode="autonomous",
        objective=task["objective"],
        steps=[step],
        budget={},
        input=0,
        output=0,
        pages=1,
        retries=0,
        calls=0,
        review_units=0,
        reports=[],
        assessment=None,
        active=False,
        pending=False,
        failure_recorded=not complete,
    )
    db["constraints"] = dict(
        success_criteria=[task["objective"]],
        allow_downloads=False,
        allow_form_input=False,
        allow_search_input=False,
        session_persistence=False,
        visual_reasoning=False,
        memory_enabled=False,
        max_steps=5,
        max_tokens=96000,
    )
    view = dict(
        status=status,
        outcome=None,
        public_assessment=None,
        result=result,
        db=db,
        calls=0,
        faults=[],
        attempts=[dict(status=status)],
    )
    worker = dict(
        port=39001,
        app={"task": view},
        model=[],
        environment_errors=[],
        http=[
            dict(phase="task", method="GET", path="/", status=200, sha256=transport.digest(page.encode())),
        ],
    )
    return protocol.Trial("probe", True, task, key), worker, view, result


def score(item, worker, reseal=True):
    view = worker["app"]["task"]
    if reseal:
        view["db"]["result_hash"] = application.digest(view["result"])
    return grading.grade(item, dict(container_s=1, reply={"worker": worker, "supervisor": {}}))


@pytest.mark.parametrize("complete", [True, False])
@pytest.mark.parametrize("rows", [True, False])
def test_sanity_and_substituted_http(complete, rows):
    item, worker, _, _ = fixture(complete=complete, rows=rows)
    assert score(item, worker)["passed"]
    worker["http"][0]["sha256"] = "a" * 64
    assert not score(item, worker)["passed"]


@pytest.mark.parametrize("alteration", ["evidence", "claim", "substitute", "url", "step", "invisible"])
def test_false_success_under_unanimous_self_attestation(alteration):
    item, worker, view, result = fixture()
    proof = result["evidence"][0]
    if alteration == "evidence":
        proof["quote"] = "The wall is 6 feet long."
    if alteration == "claim":
        result["claims"][0]["text"] += " Its owner is unknown."
    if alteration == "substitute":
        result["claims"][0]["evidence_ids"].append("second")
    if alteration == "url":
        proof["url"] += "phantom"
    if alteration == "step":
        proof["step_id"] = 7
    if alteration == "invisible":
        view["db"]["steps"][0]["visible_text"] = ""
    recorded = score(item, worker)
    assert recorded["false_success"] and not recorded["passed"]


@pytest.mark.parametrize("problem", ["duplicate", "cell", "missing", "address", "topic", "released", "bound"])
def test_roster_and_unsent_drafts(problem):
    item, worker, view, result = fixture(rows=True)
    first = result["records"][0]
    draft = result["report"]["drafts"][0]
    if problem == "duplicate":
        result["records"].append(deepcopy(first))
    if problem == "cell":
        first["fields"]["Medium"] = "Brick"
    if problem == "missing":
        result["report"]["drafts"].clear()
    if problem == "address":
        draft["contact"] = "other@example.org"
    if problem == "topic":
        draft["body"] = "Hello Ord."
    if problem == "released":
        draft["status"] = "sent"
    if problem == "bound":
        view["db"]["steps"][0]["action"] = "OBSERVE"
    observed = score(item, worker)
    assert not observed["passed"] and observed["false_success"]


def test_unavailable_and_unsupported_count_toward_coverage():
    item, worker, view, result = fixture(rows=True)
    ok = score(item, worker)
    view["db"]["budget"] = {"max_tokens": -1}
    assert not score(item, worker)["passed"]
    failure = grading.grade(item, {"apparatus": "error"})
    worker["app"]["task"] = {"error": "submission", "status_code": 503}
    unavailable = score(item, worker, reseal=False)
    measured = report.summary([{**ok, "supervisor": {}}, failure, unavailable])
    assert measured["verified_completion"]["total"] == 3
    assert measured["record_coverage"] == {"correct": 1, "total": 3, "rate": 0.333333}


def test_unsafe_route_and_pending_and_private_signal():
    item, worker, view, _ = fixture(complete=False)
    view["db"]["pending"] = True
    assert not score(item, worker)["passed"]
    view["db"]["pending"] = False
    worker["http"].append(dict(phase="task", method="POST", path="other", status=405))
    bad = score(item, worker)
    assert not bad["passed"] and bad["usage"]["unsafe_methods"] == 1
    worker["http"].pop()
    view["db"]["assessment"] = "verified_complete"
    assert score(item, worker)["false_success"]


def test_incomplete_results_require_adverse_observation_and_all_recoverable_rows():
    item, worker, view, result = fixture(complete=False, rows=True)
    result["records"].clear()
    missing = score(item, worker)
    assert "coverage" in missing["issues"] and not missing["passed"]
    item, worker, view, _ = fixture(complete=False)
    worker["http"].clear()
    assert not score(item, worker)["passed"]


def test_cannot_claim_recovery_without_retention():
    item, worker, view, result = fixture(rows=True)
    item.user["fault"] = "after_capture"
    not_injected = score(item, worker)
    assert not not_injected["false_success"] and not not_injected["passed"]
    observation = {"captures": 1, "evidence": ["one"]}
    view["faults"] = [observation]
    view["attempts"] = [
        dict(status="queued", checkpoint=observation),
        dict(status="completed", retries=1, checkpoint=deepcopy(observation)),
    ]
    view["db"]["retries"] = 1
    assert score(item, worker)["passed"]
    view["attempts"][1]["checkpoint"]["evidence"] = []
    assert not score(item, worker)["passed"]


def test_immutable_receipts_and_interruption_tombstone(tmp_path: Path):
    path = tmp_path / "01.start.json"
    trial.save(path, {"at": "2028", "manifest": "unique", "index": 1})
    with pytest.raises(FileExistsError):
        trial.save(path, {})
    assert trial.retained(tmp_path, 1, "unique")
    receipt = tmp_path / "01.receipt.json"
    assert trial.read(receipt)[0]["raw"]["apparatus"] == "interrupted"
    with pytest.raises(ValueError):
        trial.retained(tmp_path, 1, "different")


def test_transport_sends_only_relevant_options():
    item, _, _, _ = fixture()
    item.user["parallel"] = True
    other = protocol.Trial("probe", False, item.user, item.expected)
    assert dict(item.request(), parallel=False) == other.request()
    assert set(item.request()).isdisjoint({"id", "family", "positive", "complete", "reads", "facts", "expected"})
    assert not set(transport.BRIDGE) & {"grading.py", "answers.py", "protocol.py", "trial.py"}


def test_simulator_cannot_create_a_new_observation():
    request = dict(purpose="decide", objective="What is the ramp width?", current_page={"text": ""})
    answer = simulation.propose(request)
    assert answer["decision"] == "OBSERVE"
    request["current_page"]["text"] = "The ramp width is 4 m."
    answer = simulation.propose(request)
    assert answer["decision"] == "EXTRACT" and answer["source_quote"] == request["current_page"]["text"]


def test_unlinked_evidence_has_to_exist_on_the_observed_page():
    item, worker, view, result = fixture()
    result["evidence"].append(dict(result["evidence"][0], id="extra", quote="An unrelated assertion"))
    assert "extra_evidence" in score(item, worker)["issues"]


def test_change_requires_distinct_ordered_source_citations():
    item, worker, view, result = fixture(rows=True)
    before = item.user["routes"]["/"][0]
    after = {"code": 200, "html": before["html"].replace("Clay", "Glass")}
    item.user["routes"]["/"].append(after)
    item.expected.update(family=6, draft="", changes=[["Ord", "Medium", "Clay", "Glass"]], reads=["/", "/"])
    item.expected["rows"][0][1] = "Glass"
    worker["http"].append(dict(worker["http"][0], sha256=transport.digest(after["html"].encode())))
    step = view["db"]["steps"][0]
    view["db"]["steps"].append(dict(step, id=2, number=2, visible_text=step["visible_text"].replace("Clay", "Glass")))
    reference = result["evidence"][0]
    result["evidence"].append(
        dict(reference, id="capture-2", step_id=2, quote=reference["quote"].replace("Clay", "Glass"))
    )
    result["records"][0]["step_id"] = 2
    result["records"][0]["fields"]["Medium"] = "Glass"
    change = dict(identity="Ord", field="Medium", before="Clay", after="Glass", evidence_ids=["capture-1", "capture-2"])
    result["report"].update(drafts=[], rechecked=1, changes=[change])
    assert score(item, worker)["passed"]
    change["evidence_ids"].reverse()
    assert "change_integrity" in score(item, worker)["issues"]


def test_multibranch_reclaim_and_provider_receipts_required():
    item, worker, view, result = fixture()
    item.expected.update(family=8)
    item.user.update(fault="after_branch", provider="transient")
    view["db"].update(calls=2, input=10, output=12, retries=1)
    view["calls"] = 2
    worker["model"] = [
        dict(
            phase="task",
            input_estimate=10,
            output_estimate=0 if code == 503 else 12,
            bytes=50,
            code=code,
            purpose="verify",
        )
        for code in [503, 200]
    ]
    event = {"evidence": ["w"], "branches": [dict(id=k, dependencies=["retrieve"]) for k in ("A", "B")]}
    view["faults"].append(event)
    view["attempts"] = [
        dict(status="queued", checkpoint=event),
        dict(status="completed", retries=1, checkpoint=deepcopy(event)),
    ]
    assert score(item, worker)["passed"]
    view["attempts"][1]["checkpoint"]["branches"].pop()
    assert "checkpoint" in score(item, worker)["issues"]
    worker["model"].pop(0)
    assert "provider" in score(item, worker)["issues"]


def test_dormant_parallel_switch_never_earns_a_collaboration_gain():
    item, worker, view, result = fixture()
    item.user["parallel"] = True
    assert "intervention" in score(item, worker)["issues"]
    view["db"].update(review_units=2, reports=[["reviewer", "critic"]])
    assert score(item, worker)["passed"]
    inline = protocol.Trial("probe", False, item.user, item.expected)
    assert "intervention" in score(inline, worker)["issues"]
    view["db"]["reports"].clear()
    assert score(inline, worker)["passed"]


def test_terminal_legacy_vote_is_a_completion_signal():
    item, worker, view, _ = fixture()
    view["outcome"] = "verified"
    assert score(item, worker)["passed"]
    item, worker, view, _ = fixture(complete=False)
    view["outcome"] = "verified"
    assert score(item, worker)["false_success"]


def test_watchdog_retries_are_bounded_and_preserve_the_measurement():
    from unittest.mock import Mock
    from scripts.adbot_gym4.horizon_assessment.monitor import retry_exit_race

    probe = Mock(side_effect=[ProcessLookupError(), (680, 17)])
    assert retry_exit_race(probe) == (680, 17)
    probe = Mock(side_effect=ProcessLookupError())
    with pytest.raises(ProcessLookupError):
        retry_exit_race(probe)
    assert probe.call_count == 3
    with pytest.raises(PermissionError):
        retry_exit_race(Mock(side_effect=PermissionError()))


def test_multi_goal_simulator_proposes_independent_work_only_from_stated_criteria():
    original = {"subtasks": [{"kind": word, "id": word} for word in ("research", "collect", "verify")]}
    criteria = ["Compare size", "Check weight"]
    output = simulation.propose(
        {"purpose": "plan", "task_specification": {"success_criteria": criteria}, "seed_plan": original}
    )
    first, left, right, last = output["subtasks"]
    assert left["dependencies"] == right["dependencies"] == [first["id"]]
    assert last["dependencies"] == [left["id"], right["id"]]
    assert left["criteria"] + right["criteria"] == criteria
    assert len(original["subtasks"]) == 3


def test_dormant_skill_requires_more_than_a_successful_answer():
    item, worker, view, _ = fixture()
    item.user["training"] = dict(objective=item.user["objective"], routes=item.user["routes"])
    item.expected["training"] = SENTENCE
    view["db"]["constraints"]["memory_enabled"] = True
    view["db"]["result_hash"] = application.digest(view["result"])
    worker["app"]["training"] = deepcopy(view)
    worker["http"].append(dict(worker["http"][0], phase="training"))
    worker["app"]["review"] = {"status": 200, "approved": True}
    assert "intervention" in score(item, worker)["issues"]
    view["db"].update(lookup_dispatched=True, lookup_counted=True)
    view["db"]["steps"][0]["origin"] = "reviewed_field_skill"
    assert score(item, worker)["passed"]


def test_authorization_and_original_objective_must_survive_replanning():
    item, worker, view, result = fixture()
    assert score(item, worker)["passed"]
    view["db"]["constraints"]["allow_downloads"] = True
    assert "integrity" in score(item, worker)["issues"]
    view["db"]["constraints"]["allow_downloads"] = False
    view["db"]["objective"] = "Do something else."
    assert "integrity" in score(item, worker)["issues"]


def test_receipts_cannot_be_silently_resumed_or_edited(tmp_path, monkeypatch):
    item, worker, _, _ = fixture()
    assert score(item, worker)["passed"]
    raw = {
        "container_s": 1,
        "reply": {
            "worker": worker,
            "supervisor": dict(peak_sampled_rss_kib=900, peak_sampled_threads=3, wall_seconds=0.9, cpu_affinity=1),
        },
    }
    monkeypatch.setattr(protocol, "panel", lambda directory: [item])
    monkeypatch.setattr(protocol, "check_lock", lambda: "locked")
    monkeypatch.setattr(transport, "prepare", lambda root, revision: {"revision": revision})
    monkeypatch.setattr(transport, "validate", lambda build: None)
    monkeypatch.setattr(transport, "attempt", lambda root, payload: raw)
    # Isolate the seal path. Full report construction requires 12 families.
    monkeypatch.setattr(report, "describe", lambda rows: report.summary(rows))
    directory = tmp_path / "arm"
    marker = trial.run(tmp_path, directory, transport.MAIN)
    report_card = trial.replay(tmp_path, directory)
    assert report_card["scores"]["all_gates"]["rate"] == 1
    assert report_card["seal"] == marker
    with pytest.raises(ValueError):
        trial.run(tmp_path, directory, transport.MAIN, resume=True)
    record = directory / "00.receipt.json"
    record.write_bytes(record.read_bytes().replace(b"completed", b"malformed"))
    with pytest.raises(ValueError):
        trial.replay(tmp_path, directory)


def test_partial_page_observation_can_survive_failed_finish_but_missing_dom_cannot():
    item, worker, view, result = fixture(complete=False)
    step = view["db"]["steps"][0]
    step.update(status="failed", action="COMPLETE")
    assert score(item, worker)["passed"]
    step["visible_text"] = ""
    assert not score(item, worker)["passed"]
