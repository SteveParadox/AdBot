"""Previous results are hints for the next read, never substitute answers."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.cognition.memory.route_context import choices, prioritize
from app.cognition.memory.service import Scope
from app.db import AgentStep, AgentTask, Job, transaction
from app.security import Policy


ROOT = "https://shelves.invalid/"
QUERY = "What is the enrollment of Elm College?"
PRIOR = "What is the district of Elm College?"


def index():
    return {"url": ROOT, "http_status": 200, "elements": [
        dict(role="link", name=name, href=ROOT + name, ordinary_link=True, visible=True, actionable=True)
        for name in ("Apple", "Cherry")
    ]}


def rows():
    base = dict(namespace="local", category="semantic", kind="research", usefulness=0)
    return [dict(base, subject="elm college", predicate="enrollment", source_job_id="answer"),
            dict(base, subject="", predicate="", source_job_id="prior",
                 content="The district of Elm College is Cherry.")]


def pins(page=None):
    return choices(page or index(), {}, Policy(["shelves.invalid"]))


@pytest.mark.parametrize("change", [
    {"role": "button"}, {"frame": {"id": "third"}}, {"href": ROOT + "Apple"}, {"name": "APPLE!"},
    {"href": "https://elsewhere.invalid/a"}, {"href": ROOT + "Cherry?event=1"}, {"form": {"method": "POST"}},
    {"visible": False}, {"actionable": False}, {"ambiguous": True}, {"sensitive": True}, {"ordinary_link": False},
])
def test_unavailable_ambiguous_or_unrelated_choices_cannot_rerank(monkeypatch, change):
    from app.config import settings

    monkeypatch.setattr(settings(), "authorized_domains", "shelves.invalid")
    assert pins() == (ROOT, {"apple": ROOT + "Apple", "cherry": ROOT + "Cherry"})
    page = index()
    page["elements"][-1].update(change)
    assert not pins(page)
    assert not choices(index(), {}, Policy(["shelves.invalid"], {"excluded_patterns": ["*/Cherry"]}))
    assert not choices(index(), {"evidence": [{"id": "current"}]}, Policy(["shelves.invalid"]))


@pytest.mark.parametrize("change", [
    "valid", "owner", "site", "disabled", "query", "step", "changed", "different_prior", "retired", "redirect",
    "prior_receipt", "failed", "denied", "unhelpful", "other_context", "user", "extra_hint", "wrong_destination",
])
def test_only_matching_successful_history_reorders_existing_candidates(target, change):
    scope = Scope("local-owner", target["id"], "current-task")
    items = rows()
    for item in items:
        item["namespace"] = scope.namespace
    if change == "user":
        items.append({"kind": "user"})
    if change == "extra_hint":
        items.append(items[1].copy())
    if change == "unhelpful":
        items[1]["usefulness"] = -1
    if change == "other_context":
        items[1]["namespace"] = "workspace"
    elements = index()["elements"]
    if change == "changed":
        elements[0]["name"] = "Pear"
    if change == "retired":
        elements[1]["actionable"] = False
    observed = ROOT, {"apple": ROOT + "Apple", "cherry": ROOT + "Cherry"}
    with transaction() as session:
        for identifier in ("prior", "answer"):
            prior = identifier == "prior"
            state = {"objective_outcome": {"outcome": "verified_complete"}, "observed_steps": 1 if prior else 2}
            if prior and change == "prior_receipt":
                state["objective_outcome"]["outcome"] = "verified_partial"
            job = Job(id=identifier, owner="other" if change == "owner" else scope.owner, website_id=scope.namespace,
                      job_type="agent", status="failed" if change == "failed" else "completed", snapshot={},
                      cancel_requested=change == "denied", execution_state=state)
            session.add(job)
            session.flush()
            objective = PRIOR if prior else QUERY
            if prior and change == "different_prior":
                objective = PRIOR.replace("Elm", "Oak")
            session.add(AgentTask(job_id=identifier, mode="autonomous", options={"memory_enabled": change != "disabled"},
                                  objective=objective))
            session.flush()
            url = ROOT + ("Apple" if change == "wrong_destination" else "Cherry")
            session.add(AgentStep(job_id=identifier, number=1,
                                  status="failed" if change == "step" else "succeeded",
                                  observation={"url": ROOT, "elements": elements},
                                  decision={"decision": "COMPLETE" if prior else "NAVIGATE", "url": url},
                                  outcome={"after_url": url + ("/" if change == "redirect" else "")}))
        session.flush()
        if change == "site":
            scope = Scope(scope.owner, "other", scope.task_id)
        before = deepcopy(items)
        result = prioritize(session, scope, QUERY + (" now" if change == "query" else ""), items, observed)
        assert result == (before[::-1] if change == "valid" else before)
        assert items == before


def test_explicit_label_in_objective_cannot_be_overridden():
    observed = ROOT, {"elm": ROOT + "Elm", "cherry": ROOT + "Cherry"}
    data = rows()
    assert prioritize(SimpleNamespace(), Scope("owner", "local", "task"), QUERY, data, observed) == data
