"""Confirm lookup provenance and human review via the real task boundary."""
from copy import deepcopy
import json
import socket

from playwright.async_api import async_playwright
import pytest
import pytest_asyncio
from sqlalchemy import select

from app.cognition.skills import field_registry
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, SkillRevision, transaction
from conftest import OTHER_AUTH
from field_transfer_probe import CASES, SKILLS, attempt, post


pytestmark = pytest.mark.browser


@pytest_asyncio.fixture
async def lab(client, monkeypatch):
    with socket.socket() as local:
        local.bind(("127.0.0.1", 0))
        port = local.getsockname()[1]
        cfg = settings()
        for key, value in (("fixture_mode", True), ("fixture_port", port), ("ai_provider", "local"),
                           ("memory_enabled", True), ("agent_memory_enabled", True)):
            monkeypatch.setattr(cfg, key, value)

        def create():
            return post(client, "/api/websites", name="Field reviewer", allowed_domains=["127.0.0.1"],
                        base_url=f"http://127.0.0.1:{port}/local", authorized=True,
                        configuration={"respect_robots": False, "delay_seconds": .1,
                                       "max_duration_seconds": 60, "screenshots": False})
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            try:
                yield create, browser
            finally:
                await browser.close()


def query(client, site):
    response = client.get(SKILLS, params={"website_id": site["id"]})
    assert response.status_code == 200
    return response.json()["items"]


def task_id(site):
    with transaction() as session:
        return session.scalar(select(Job.id).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()).limit(1))


async def training(client, lab):
    create, browser = lab
    site = create()
    metrics = await attempt(client, browser, site, CASES[0], "training")
    assert metrics["verified"] and metrics["calls"] == ["synthesize", "verify"]
    job_id = task_id(site)
    with transaction() as session:
        job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
        source = field_registry.source(session, job, task)
        assert source.reading.shape.kind == "identifier"
    entry, = query(client, site)
    return site, browser, entry


def form(entry, action="approve"):
    return {"revision": entry["revision"], "digest": entry["digest"],
            "action": action, "acknowledge_lookup": True}


async def test_literal_selection_requires_current_source_and_specific_owner_approval(client, lab):
    site, _, item = await training(client, lab)
    assert item["state"] == "candidate" and item["uses"] == 0
    assert item["lookup"] == {"kind": "identifier", "pattern": "LL-DDD", "precision": 0, "unit": ""}
    assert item["fields"] == [CASES[0].label] and item["operations"] == ["propose_field_citation"]
    assert item["validation"]["challenges"] == item["validation"]["passed"] == item["fixture_count"]
    assert item["validation"]["passed"] > item["validation"]["baseline_passed"]
    with transaction() as session:
        serialized = json.dumps(session.get(SkillRevision, item["id"]).manifest)
        assert all(text not in serialized for text in (CASES[0].source, CASES[0].original, site["base_url"]))
    assert not client.get(SKILLS, headers=OTHER_AUTH).json()["items"]
    path = f"{SKILLS}/{item['id']}/review"
    assert client.post(path, headers=OTHER_AUTH, json=form(item)).status_code == 404
    assert client.post(path, json={**form(item), "acknowledge_lookup": False,
                                  "acknowledge_mapping": True}).status_code == 409
    assert client.post(path, json={**form(item), "acknowledge_lookup": "true"}).status_code == 422
    assert client.post(path, json={**form(item), "digest": "3" * 64}).status_code == 409
    approved = post(client, path, **form(item))
    assert approved["state"] == "active" and approved["version"] == item["version"]
    assert client.post(path, json=form(item)).status_code == 409


async def test_feedback_or_substituted_observation_blocks_activation(client, lab):
    _, _, item = await training(client, lab)
    path = f"{SKILLS}/{item['id']}/review"
    with transaction() as session:
        row = session.get(SkillRevision, item["id"])
        source = session.get(MemoryEntry, row.episode_id)
        source.usefulness = -1
    assert client.post(path, json=form(item)).status_code == 422
    with transaction() as session:
        row = session.get(SkillRevision, item["id"])
        session.get(MemoryEntry, row.episode_id).usefulness = 0
        step = session.scalar(select(AgentStep).where(AgentStep.job_id == row.source_job_id))
        changed = deepcopy(step.observation)
        changed["research_chunks"][0]["quote"] = "Altered evidence"
        step.observation = changed
    assert client.post(path, json=form(item)).status_code == 422
