"""Unseen tool categories exercised through the real worker and a loopback catalog."""
import pytest
from fastapi.responses import HTMLResponse

from app import fixture
from app.agent.classification import AssessmentBatch
from app.agent.model import ModelClient
from app.config import settings
from app.jobs import claim
from app.worker import execute
from test_browser import fixture_server  # noqa: F401

WATER = "Removes dissolved salts from seawater to produce drinking water."
SNOW = "Predicts when mountain snow will break loose and slide down a slope."
INCIDENTAL = "Audits shipping contracts for desalination equipment manufacturers."


@fixture.app.get("/transfer-probe/{mode}", response_class=HTMLResponse)
def catalog(mode: str):
    second = {
        "labels": "Separates salt from brackish groundwater.",
        "mixed": SNOW,
        "partial": "Specifications will be announced next month.",
        "dispute": INCIDENTAL,
    }[mode]
    cards = []
    for name, description in (("North", WATER), ("South", second)):
        label = ('<span itemprop="category">Desalination</span>'
                 if mode == "labels" or (mode in {"partial", "dispute"} and name == "North") else "")
        cards.append(f'<article><h2><a href="/unit/{name}">{name}</a></h2>{label}<p>{description}</p></article>')
    return "<main><h1>Tools</h1><p>2 tools</p>" + "".join(cards) + "</main>"


@pytest.mark.browser
@pytest.mark.parametrize("mode,topic,names", [
    ("labels", "desalination", ["North", "South"]),
    ("mixed", "desalination", ["North"]),
    ("mixed", "avalanche forecasting", ["South"]),
    ("partial", "desalination", ["North"]),
    ("dispute", "desalination", ["North"]),
])
async def test_objective_controls_catalog_membership(
    client, target, fixture_server, monkeypatch, mode, topic, names,  # noqa: F811
):
    # Simulate semantic judgment only. Discovery, evidence binding, coverage,
    # durable publication and the decision to abstain run in the application.
    semantic = mode in {"mixed", "dispute"}
    monkeypatch.setattr(settings(), "ai_provider", "local" if semantic else "disabled")
    calls = []

    async def assess(self, kind, payload, *_args, **_kwargs):
        review = payload.get("phase") == "review"
        calls.append(review)
        assert semantic and kind == "classify"
        assert payload["entity"] == f"{topic} tools"
        supporting = {"desalination tools": WATER, "avalanche forecasting tools": SNOW}[payload["entity"]]
        records = []
        for row in payload["records"]:
            position, excerpt = next((i, text) for i, text in enumerate(row["excerpts"], 1)
                                     if any(sentence in text for sentence in (WATER, SNOW, INCIDENTAL)))
            verdict = "match" if supporting in excerpt else "excluded"
            if mode == "dispute":
                assert INCIDENTAL in excerpt
                verdict = "excluded" if review else "match"
            records.append({"id": row["id"], "evidence": position, "classification": verdict})
        return AssessmentBatch(records=records)

    monkeypatch.setattr(ModelClient, "request", assess)
    url = f"http://127.0.0.1:8765/transfer-probe/{mode}"
    site = {key: target[key] for key in ("name", "allowed_domains", "configuration")}
    site.update(base_url=url, authorized=True)
    site["configuration"].update(screenshots=False, max_duration_seconds=60)
    assert client.patch(f"/api/websites/{target['id']}", json=site).status_code == 200
    response = client.post("/api/agent/tasks", json={
        "website_id": target["id"], "objective": f"List all {topic} tools.", "max_steps": 5, "memory_enabled": False,
    })
    assert response.status_code == 201, response.text
    path = "/api/agent/tasks/" + response.json()["id"]
    await execute(*claim())
    task = client.get(path).json()
    complete = mode in {"labels", "mixed"}
    assert task["status"] == ("completed" if complete else "failed"), task.get("error_message")
    assert calls == ([False, True] if semantic else [])
    answer = task["result"]
    assert answer["partial"] is not complete
    assert answer["verification"]["complete"] is complete
    assert answer["verification"]["dimensions"]["directory_coverage"]
    assert answer["directory"]["unique_records"] == 2
    assert answer["directory"]["unknown"] == (0 if complete else 1)
    assert [row["text"] for row in answer["claims"]] == names
    steps = {step["id"]: step for step in client.get(path + "/steps").json()["items"]}
    for item, source in zip(answer["claims"], answer["evidence"], strict=True):
        assert item["evidence_ids"] == [source["id"]]
        assert source["url"] == url
        step = steps[source["step_id"]]
        observed = next(row for row in step["observation"]["directory"]["rows"] if row["name"] == item["text"])
        assert source["source_url"] == observed["href"]
        assert source["classification_quote"] in observed["quote"] == source["quote"]
        if mode == "mixed":
            expected = WATER if topic == "desalination" else SNOW
            assert expected in source["classification_quote"]
