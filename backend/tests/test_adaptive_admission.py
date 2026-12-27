"""Regression probes from the independent lease, dispatch and budget audit."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent.adaptive.inventory import open_inventory
from app.agent.navigation import Documents
from app.agent.runner import AgentRunner
from app.browser import BrowserCrashed, NavigationTimeout, RateLimited
from app.config import settings
from app.db import AgentTask, Job, PageVisit, Website, transaction
from app.jobs import recover_expired, claim
from test_adaptive_inventory import fixture_server, observed_site, OBJECTIVE  # noqa: F401


@pytest.fixture
def started(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)

    def start(*, pages=1, **options):
        changes = {k: target[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
        changes.update(
            authorized=True,
            configuration={**changes["configuration"], "respect_robots": False, "max_pages": pages, "retries": 1},
        )
        assert client.patch("/api/websites/" + target["id"], json=changes).status_code == 200
        result = client.post(
            "/api/agent/tasks",
            json=dict(website_id=target["id"], adaptive=True, objective=OBJECTIVE, mode="autonomous", **options),
        )
        assert result.status_code == 201, result.text
        worker = AgentRunner(*claim())
        assert worker.id == result.json()["id"]
        return worker

    return start


@pytest.mark.browser
async def test_default_supervised_inventory_allows_review_free_document_reads_only(client, target, observed_site):  # noqa: F811
    from app.worker import execute

    result = client.post("/api/agent/tasks", json=dict(website_id=target["id"], adaptive=True, objective=OBJECTIVE))
    assert result.status_code == 201, result.text
    await execute(*claim())
    with transaction() as db:
        job = db.get(Job, result.json()["id"])
        assert db.get(AgentTask, job.id).mode == "supervised"
        assert job.status == "completed" and job.pages_visited == 3
        assert job.execution_state["objective_outcome"]["outcome"] == "verified_complete"
        assert sorted(observed_site[1]) == sorted(("GET", path) for path in observed_site[0])


class Page:
    def __init__(self, runner, attempts, mode):
        self.main_frame = object()
        self.context = SimpleNamespace(browser=SimpleNamespace(is_connected=lambda: True))
        self.url = runner.snapshot["base_url"]
        self.attempts = attempts
        self.mode = mode
        self.documents = Documents(runner, runner.memory)

        async def goto_document(url, *, page, **kwargs):
            return await self.documents.goto(page, url, **kwargs)

        runner.controller = SimpleNamespace(goto_document=goto_document)
        runner.read_ticket = open_inventory(runner).ticket

    def is_closed(self):
        return self.mode == "crash"

    async def content(self):
        return "<main>Test</main>"

    async def goto(self, url, **kwargs):
        from unittest.mock import AsyncMock

        async def fulfill(**kwargs):
            assert kwargs["status"] == reply.status

        reply = SimpleNamespace(status=429 if self.mode == "rate-limited" else 200, url=url, headers={})

        async def transfer(method, address, headers, read, publish, *, document):
            assert address == url and method == "GET"
            await document()
            self.attempts.append(1)
            await publish(None, reply.status, {}, b"<main>Test</main>")

        self.documents._transfer = transfer
        self.documents._document_headers = AsyncMock(return_value={})
        route = SimpleNamespace(
            request=SimpleNamespace(frame=self.main_frame, url=url, method="GET", post_data_buffer=None),
            fulfill=fulfill,
        )
        await self.documents.read(route)
        if self.mode == "timeout" and len(self.attempts) == 1:
            raise NavigationTimeout("Load event after the page timeout")
        if self.mode == "crash":
            raise RuntimeError("Interrupted after the read")
        if self.mode == "cancel":
            raise asyncio.CancelledError
        return reply


def count(runner):
    with transaction() as db:
        job = db.get(Job, runner.id)
        return job.pages_visited, len(db.scalars(select(PageVisit).where(PageVisit.job_id == runner.id)).all())


def reclaim(runner):
    with transaction() as db:
        db.get(Job, runner.id).lease_until = 0
    recover_expired()
    identifier, token = claim()
    assert identifier == runner.id and token != runner.token
    return AgentRunner(identifier, token)


@pytest.mark.parametrize("mode", ["timeout", "crash", "rate-limited", "cancel", "ok"])
async def test_every_handoff_spends_the_page_even_if_no_observation(mode, started):
    runner = started()
    attempts = []
    page = Page(runner, attempts, mode)
    if mode in {"timeout", "ok"}:
        _, visit, error = await runner.visit(page, page.url)
        assert visit and bool(error) == (mode == "timeout")
        assert count(runner) == (1, 1)
    else:
        with pytest.raises(
            {"crash": BrowserCrashed, "rate-limited": RateLimited, "cancel": asyncio.CancelledError}[mode]
        ):
            await runner.visit(page, page.url)
        assert count(runner) == (1, 0)
        if mode == "crash":
            restored = reclaim(runner)
            with pytest.raises((ValueError, InterruptedError)):
                page = Page(restored, attempts, "ok")
                await restored.visit(page, page.url)
    assert len(attempts) == 1


async def test_a_second_attempt_requires_another_page(started):
    runner = started(pages=2)
    attempts = []
    page = Page(runner, attempts, "timeout")
    _, visit, error = await runner.visit(page, page.url)
    assert len(attempts) == 2 and visit and not error
    assert count(runner) == (2, 1)


async def test_background_asset_request_rechecks_active_authority(started, monkeypatch):
    import httpx

    runner = started()
    page = Page(runner, [], "ok")
    runner.proxy = runner.snapshot["base_url"]
    with transaction() as db:
        target = db.get(Website, runner.memory_namespace)
        target.configuration = {**target.configuration, "excluded_patterns": ["*/asset"]}

    async def never(*args):
        pytest.fail("Attempted delivery after revocation")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", never)
    with pytest.raises((ValueError, PermissionError, InterruptedError)):
        await page.documents._transfer("GET", page.url + "asset", {}, None, never)
    assert count(runner) == (0, 0)


@pytest.mark.parametrize("change", ["website", "revision", "disabled", "waiting", "restriction", "envelope"])
def test_stale_scope(change, started, monkeypatch):
    from app.agent.adaptive.read_scope import window

    runner = started()
    with transaction() as db:
        job = db.get(Job, runner.id)
        task = db.get(AgentTask, runner.id)
        if change == "website":
            site = db.get(Website, job.website_id)
            site.configuration = {**site.configuration, "excluded_patterns": ["*/items"]}
        elif change == "revision":
            job.snapshot = {**job.snapshot, "evaluator_digest": "0" * 64}
        elif change == "disabled":
            monkeypatch.setattr(settings(), "adaptive_intelligence", False)
        elif change == "waiting":
            job.status = "waiting_user"
        elif change == "restriction":
            task.memory = {**task.memory, "policy_restrictions": ["denied"]}
        elif change == "envelope":
            task.memory = {k: v for k, v in task.memory.items() if k != "adaptive_budget"}
    with pytest.raises((ValueError, PermissionError, InterruptedError)):
        with transaction() as db:
            window(db, runner, runner.snapshot["base_url"])
    with pytest.raises((ValueError, PermissionError, InterruptedError)):
        runner.account(11, 20, 0, True, {"purpose": "verify"})
    with transaction() as db:
        assert db.get(AgentTask, runner.id).model_calls == 0


def test_absent_prior_envelope_cannot_restore_larger_capacity(started):
    runner = started()
    with transaction() as db:
        task = db.get(AgentTask, runner.id)
        task.memory = {k: v for k, v in task.memory.items() if k != "adaptive_budget"}
    with pytest.raises((ValueError, InterruptedError)):
        reclaim(runner)


def test_current_system_limits_tighten_restore(started, monkeypatch):
    runner = started(max_steps=10, max_tokens=4000)
    monkeypatch.setattr(settings(), "agent_max_tokens", 2000)
    monkeypatch.setattr(settings(), "agent_max_steps", 2)
    restored = reclaim(runner)
    assert restored.deadline == runner.deadline
    assert restored.options["max_tokens"] == 2000
    assert restored.options["max_steps"] == 2


def test_stale_save_cannot_replace_damaged_revision(started):
    runner = started()
    with transaction() as db:
        task = db.get(AgentTask, runner.id)
        changed = deepcopy(task.memory)
        changed["planning"]["specification"]["evaluator"]["revision"] += 1
        task.memory = changed
    with pytest.raises((ValueError, InterruptedError)), transaction() as db:
        runner._persist_memory(db, deepcopy(runner.memory))


@pytest.mark.parametrize("damage", ["no_anchor", "spent", "prompt", "steps", "pages", "missing_requests", "calls"])
def test_damaged_counters_cannot_replenish_limits(started, damage):
    runner = started(max_steps=3)
    with transaction() as db:
        job = db.get(Job, runner.id)
        task = db.get(AgentTask, runner.id)
        if damage == "no_anchor":
            job.execution_state = {k: v for k, v in job.execution_state.items() if k != "adaptive_limits"}
        if damage == "spent":
            job.execution_state = {**job.execution_state, "observed_steps": 3}
        if damage == "steps":
            job.execution_state = {**job.execution_state, "observed_steps": -1}
        if damage == "pages":
            job.pages_visited = -3
        if damage == "prompt":
            task.prompt_tokens = -1
        if damage == "calls":
            task.model_calls = -1
        if damage == "missing_requests":
            task.model_calls = 1
    with pytest.raises((ValueError, PermissionError, InterruptedError)):
        open_inventory(reclaim(runner))


def test_dispatch_after_late_preflight_cannot_spend_verification_reserve(started, monkeypatch):
    import time
    from app.agent.adaptive.read_scope import check_fetch

    runner = started()
    book = open_inventory(runner)
    runner.read_ticket = book.ticket
    monkeypatch.setattr(time, "time", lambda: runner.deadline - 0.25)
    with pytest.raises((InterruptedError, ValueError)):
        check_fetch(runner, book.resume_url)
    assert count(runner) == (0, 0)
