"""Fault injection at the boundary between an action receipt and worker progress."""
import asyncio
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent import runner as runner_module
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.browser import BrowserCrashed
from app.db import AgentStep, AgentTask, AutomationEvent, Job, transaction
from app.jobs import claim
from app.worker import execute
from test_agent import agent_config, new_task  # noqa: F401


ROOT = "http://127.0.0.1:8765/"
TARGET = ROOT + "birch-basin"
NAME = "Birch Basin"
QUOTE = "The area of Birch Basin is 178 square kilometres."


class Guide:
    """No sockets or provider. Only NAVIGATE to the observed link is available."""

    def __init__(self):
        self.engine = SimpleNamespace(phase=nullcontext)
        self.observer = SimpleNamespace(structural_groups={}, safe_text=str, sanitize=lambda data: data)
        self.page = SimpleNamespace(url=ROOT)
        self.active = "t1"
        self.tabs = {"t1": {"page": self.page, "purpose": "Guide", "history": [ROOT]}}
        self.dispatched = []

    async def navigate(self, url):
        assert url in {ROOT, TARGET}
        self.page.url = url

    def needs_review(self, action, mode):
        return False

    async def observe(self, **options):
        document = self.page.url == TARGET
        link = dict(element_id="guide", role="link", actionable=True, ordinary_link=True,
                    visible=True, href=TARGET, name=NAME)
        return dict(url=self.page.url, http_status=200, screenshot_path=None, fingerprint=self.page.url,
                    title=NAME if document else "Guide", text=QUOTE if document else "", headings=[],
                    elements=[] if document else [link], record_groups=[],
                    research_chunks=[{"quote": QUOTE, "heading": NAME}] if document else [])

    async def act(self, action, options, approved=False, **kwargs):
        if action.decision == "SWITCH_TAB":
            assert action.tab_id == self.active
            return {}
        assert action.decision == "NAVIGATE" and action.url == TARGET
        self.dispatched.append(action.url)
        await self.navigate(action.url)
        return {}


@pytest.mark.parametrize("failure", ["browser", "cancel", "lost_lease", "invalid", "lost_ack", "rollback", "transaction_abort"])
async def test_committed_read_survives_failed_progress_checkpoint(client, target, agent_config, monkeypatch, failure):  # noqa: F811
    task = new_task(client, target, "Visit Birch Basin. What is the area?", mode="autonomous",
                    memory_enabled=False, max_steps=4)
    guide = Guide()
    receipts = []
    checkpoint = AgentRunner.checkpoint
    call = runner_module.database_call
    emit = runner_module.emit

    async def lost_ack(fn, *args, **kwargs):
        result = await call(fn, *args, **kwargs)
        if fn.__name__ == "record_success":
            with transaction() as session:
                step = session.scalar(select(AgentStep).where(AgentStep.job_id == task["id"]))
                receipts.append((step.id, step.outcome))
            raise BrowserCrashed("Lost response after commit")
        return result

    def rollback(session, job_id, kind, *args, **kwargs):
        if kind == "agent_action_completed":
            session.flush()
            if failure == "transaction_abort":
                raise RuntimeError("Write cancelled before commit")
            raise ValueError("Rollback before commit")
        emit(session, job_id, kind, *args, **kwargs)

    if failure == "lost_ack":
        monkeypatch.setattr(runner_module, "database_call", lost_ack)
    if failure in {"rollback", "transaction_abort"}:
        monkeypatch.setattr(agent_config, "agent_max_retries", 1)
        monkeypatch.setattr(runner_module, "emit", rollback)

    async def interrupt(self, controller):
        with transaction() as session:
            step = session.scalar(select(AgentStep).where(AgentStep.job_id == self.id))
            if step and step.status == "succeeded" and not receipts:
                receipts.append((step.id, step.outcome))
                job = session.get(Job, self.id)
                if failure == "lost_lease":
                    job.lease_token = "other"
                if failure == "cancel":
                    job.cancel_requested = True
        if receipts:
            if failure == "browser":
                raise BrowserCrashed("Progress checkpoint interrupted")
            if failure == "invalid":
                raise ValueError("Invalid progress snapshot")
            if failure == "cancel":
                raise asyncio.CancelledError
        await checkpoint(self, controller)

    async def execute_steps(self, page, context):
        self.controller = guide

        async def permitted(url):
            return self.policy.check(url)

        self.permitted = permitted
        self.research_mode = True
        route = select_route(self.objective, self.options)
        await self.execute_routed_steps(guide, route, True)

    async def run(self):
        await self.execute_page(None, None)

    monkeypatch.setattr(AgentRunner, "execute_steps", execute_steps)
    monkeypatch.setattr(AgentRunner, "run", run)
    monkeypatch.setattr(AgentRunner, "checkpoint", interrupt)
    await execute(*claim())
    with transaction() as session:
        job = session.get(Job, task["id"])
        assert guide.dispatched == [TARGET]
        step, = session.scalars(select(AgentStep).where(AgentStep.job_id == job.id))
        events = list(session.scalars(select(AutomationEvent.event_type).where(AutomationEvent.job_id == job.id)))
        if failure == "transaction_abort":
            assert not receipts and job.status == "failed"
            memory = session.get(AgentTask, task["id"]).memory
            assert not memory["evidence"] and not memory["recent_actions"]
            assert not memory.get("research_partial")
            assert "agent_action_completed" not in events
            assert "Write cancelled before commit" in job.error_message
            return
        if failure == "rollback":
            assert not receipts and job.status == step.status == "failed"
            memory = session.get(AgentTask, task["id"]).memory
            assert not memory["evidence"] and not memory["recent_actions"]
            assert "agent_action_completed" not in events
            assert "agent_replanning" in events
            assert step.outcome["cause"] == "Rollback before commit"
            return
        assert len(receipts) == 1, job.error_message
        assert (step.status, step.outcome) == ("succeeded", receipts[0][1])
        assert step.observation["url"] == ROOT
        assert step.outcome["evidence_observation"]["url"] == TARGET
        saved = session.get(AgentTask, task["id"])
        source, = saved.memory["evidence"]
        assert (source["url"], source["step_id"], source["quote"]) == (TARGET, step.id, QUOTE)
        assert not saved.memory["failures"]
        assert not job.execution_state.get("uncertain_effect")
        assert events.count("agent_action_completed") == 1
        assert not {"agent_replanning", "agent_action_failed", "goal_verified"}.intersection(events)
        assert job.status == {"browser": "queued", "lost_ack": "queued", "cancel": "cancelled", "lost_lease": "running",
                              "invalid": "failed"}[failure]

    if failure in {"browser", "lost_ack"}:
        resumed = AgentRunner(*claim())
        next_guide = Guide()
        await resumed.restore_tabs(next_guide)
        assert next_guide.page.url == TARGET
        assert not next_guide.dispatched
        assert resumed.memory["evidence"] == [source]
