"""Hold a publication receipt fixed while changing one observation or step."""

from copy import deepcopy
import json
import os
from types import SimpleNamespace as Row
from app.agent import landing
from app.agent.contracts import Decision


def test_recheck():
    objective = "Click trails and verify the Atlas page opens."
    task = Row(objective=objective, job_id="one", options={"mode": "autonomous", "success_criteria": [objective]})
    intent = landing.request(objective, task.options)
    entry = dict(role="link", tag="a", name="Trails", href="https://guide.test/book", actionable=True, element_id="t")
    base = dict(
        url="https://guide.test/news",
        tab_id="one",
        title="News",
        text="News",
        http_status=200,
        headings=["News"],
        elements=[entry],
        observation_metrics=dict(truncated=False, blocking_modal=False),
    )
    result = dict(base, url=entry["href"], headings=["Atlas"], text="Atlas", title="Atlas", elements=[])
    click = Decision(
        decision="CLICK",
        target={"element_id": "t"},
        observation="Guide",
        reason="Visit",
        expected_result="Map",
        confidence=1,
    ).model_dump()
    out = dict(
        trace=[dict(phase="action", status="completed", action="CLICK")],
        interaction=dict(verified=True, changed=True),
        semantic=dict(name="Trails", element_id="t"),
        after_url=result["url"],
        activation=landing.activation(10, click, base, result),
    )
    first = Row(id=10, number=1, observation=base, outcome=out, decision=click, approved=None, status="succeeded")
    _, suggestion = intent.propose(result, 11)
    second = Row(id=11, number=2, observation=result, decision=suggestion.model_dump(), status="succeeded", outcome={})
    source, checks = intent.verify(first, second, objective)
    receipt = dict(
        claims=suggestion.model_dump()["claims"],
        evidence=[dict(source, verification_status="verified")],
        verification=checks.model_dump(),
    )
    verdicts = {}
    for case in [
        "clean",
        "rebound",
        "missing_status",
        "contradictory",
        "redirect",
        "approval",
        "retry",
        "post_error",
        "missing_dispatch",
        "uncertain",
        "overwritten",
        "stale",
        "wrong_claim",
        "abandoned",
        "duplicate",
    ]:
        a, b, answer = deepcopy((first, second, receipt))
        rows = [a, b]
        if case == "rebound":
            a.observation["elements"][0]["name"] = "Other"
        if case == "missing_status":
            b.observation["http_status"] = None
        if case == "contradictory":
            b.observation["text"] = "Atlas\n403 Forbidden"
        if case == "redirect":
            b.observation["url"] += "?other=true"
        if case == "approval":
            a.approved = False
        if case == "retry":
            a.status = "interrupted"
        if case == "post_error":
            rows.append(Row(id=12, number=3, status="failed", outcome={"error": "Stopped"}, decision={}))
        if case == "missing_dispatch":
            a.outcome["activation"] = None
        if case == "uncertain":
            a.outcome["uncertain_submission"] = True
        if case == "overwritten":
            b.decision["reason"] = "Pending"
        if case == "stale":
            b.observation["headings"] = ["Earlier"]
        if case == "wrong_claim":
            answer["claims"][0]["text"] = "Other"
        if case == "abandoned":
            b.status = "failed"
        if case == "duplicate":
            x = deepcopy(a)
            x.id = 12
            x.number = 3
            rows.append(x)
        verdicts[case] = landing.current(Row(scalars=lambda query: rows), task, answer)
    with open(os.environ["CLICK_REVIEW"], "x") as fp:
        print(json.dumps(verdicts, sort_keys=True), file=fp)
    assert {name for name, accepted in verdicts.items() if accepted} == {"clean"}
