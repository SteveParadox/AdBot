"""Lease-fenced runner for the shared durable worker."""

import asyncio
import time

from sqlalchemy import select

from ..agent.model_accounting import AdmissionScopeChanged, check_model_admission, local_ledger
from ..agent.publication import ProjectionChanged, commit_fence, lock_controls
from ..agent.review_protocol import digest
from ..concurrency import database_call
from ..config import ResearchBudget, settings
from ..db import Job, ResearchConversation, ResearchTask, Session, emit, transaction
from ..jobs import owned_job
from .contracts import Mode, Question
from .memory import MAX_ENTITIES, MAX_SOURCES, MAX_TURNS, build_context
from .publication import matches_result, within_budget
from .service import Research


def previous_turns(session, conversation_id, owner, before=float("inf")):
    rows = session.execute(
        select(ResearchTask.job_id, ResearchTask.question, ResearchTask.mode,
               ResearchTask.result["answer"].as_string().label("answer"),
               ResearchTask.result["sources"].label("sources"),
               ResearchTask.result["products"].label("products"),
               ResearchTask.result["conversation_memory"].label("memory"))
        .join(Job, Job.id == ResearchTask.job_id)
        .join(ResearchConversation, ResearchConversation.id == ResearchTask.conversation_id)
        .where(ResearchTask.conversation_id == conversation_id, ResearchTask.created_at < before,
               ResearchConversation.owner == owner, Job.owner == owner, Job.status == "completed")
        .order_by(ResearchTask.created_at.desc(), ResearchTask.job_id.desc()).limit(MAX_TURNS)
    ).all()
    return [{
        "id": row.job_id, "question": row.question["question"], "mode": row.mode,
        "country": row.question.get("country"), "freshness": row.question.get("freshness"),
        "answer": (row.answer or "")[:900],
        "sources": [{k: source.get(k) for k in ("id", "title", "url")} for source in (row.sources or [])[:MAX_SOURCES]],
        "products": [{k: product.get(k) for k in ("name", "model", "url", "source_id")}
                     for product in (row.products or [])[:MAX_ENTITIES]],
        "memory": row.memory,
    } for row in reversed(rows)]


def _scoped_task(session, job):
    return session.scalar(select(ResearchTask).join(
        ResearchConversation, ResearchConversation.id == ResearchTask.conversation_id
    ).where(ResearchTask.job_id == job.id, ResearchConversation.owner == job.owner)
        .with_for_update(read=True, of=ResearchConversation))


class ResearchRunner:
    def __init__(self, job_id, token):
        self.id, self.token = job_id, token
        self.gate = asyncio.Event()
        self.usage_lock = asyncio.Lock()
        self.gate.set()
        with Session() as session:
            job = owned_job(session, job_id, token)
            task = _scoped_task(session, job)
            if task is None or job.job_type != "research":
                raise PermissionError("Research conversation unavailable")
            self.owner, self.mode, self.intent, self.started = job.owner, task.mode, task.intent, job.started_at
            self.question = Question.model_validate(task.question)
            self.budget = ResearchBudget.model_validate(task.budget)
            self.usage = dict(task.usage)
            self.conversation = task.conversation_id
            if self.question.conversation_id not in (None, self.conversation):
                raise PermissionError("Research conversation changed")
            self.saved = job.execution_state.get("research_checkpoint")
            before = job.snapshot.get("research_history_before", task.created_at)
            self.context = job.snapshot.get("research_context")
            self.history = [] if self.context is not None else previous_turns(session, task.conversation_id, job.owner, before)
            if self.context is None:
                self.context = build_context(self.question, self.history, self.intent, self.mode)
        self.cfg = {"max_duration_seconds": self.budget.seconds}
        self.deadline = self.started + self.budget.seconds
        self.result = None
        self.result_digest = None

    def event(self, name, message, details):
        with transaction() as session:
            job = owned_job(session, self.id, self.token, write=True)
            if job.cancel_requested:
                raise asyncio.CancelledError
            emit(session, self.id, name, message, **details)

    async def publish(self, name, message, **details):
        await database_call(self.event, name, message, details)

    def record_usage(self, delta, hint_binding=None):
        with transaction() as session:
            if delta.get("model_calls"):
                lock_controls(session)
            job = owned_job(session, self.id, self.token, write=True)
            if delta.get("model_calls"):
                lease_until = check_model_admission(session, job, self.gate)
                task = _scoped_task(session, job)
                if (task is None or job.job_type != "research" or job.owner != self.owner
                        or task.conversation_id != self.conversation):
                    raise AdmissionScopeChanged("Worker scope changed during model admission")
                if hint_binding is not None:
                    from ..cognition.memory.service import Scope
                    hint_binding.require(session, Scope(job.owner))
            else:
                if job.cancel_requested and delta.keys() != {"tokens_charged"}:
                    raise asyncio.CancelledError
                task = session.get(ResearchTask, self.id)
            task.usage = {**task.usage, **{key: task.usage.get(key, 0) + value for key, value in delta.items()}}
            if delta.get("model_calls"):
                commit_fence(session, lease_until, self.deadline)

    @local_ledger
    async def charge(self, *, hint_binding=None, **delta):
        async with self.usage_lock:
            await database_call(self.record_usage, delta, hint_binding)
            # Keep an independent tally for the final locked comparison,
            # including recoverable reservations and settled refunds.
            for key, value in delta.items():
                self.usage[key] = self.usage.get(key, 0) + value

    # The bound callback explicitly supports the extra, non-counter argument.
    charge.checks_memory_admission = True

    def record_checkpoint(self, state):
        with transaction() as session:
            job = owned_job(session, self.id, self.token, write=True)
            if job.cancel_requested:
                raise asyncio.CancelledError
            job.execution_state = {**job.execution_state, "research_checkpoint": state}

    async def checkpoint(self, state):
        await database_call(self.record_checkpoint, state)

    async def run(self):
        if not settings().research_enabled:
            raise RuntimeError("Public research is disabled by the operator")
        if self.deadline <= time.time() or not within_budget(self.usage, self.budget.model_dump()):
            raise RuntimeError("Research usage exceeds its current budget")
        deadline = time.monotonic() + max(0.1, self.deadline - time.time())
        engine = Research(self.owner, self.question, self.mode, self.intent, self.budget,
                          deadline, self.history, self.publish, self.gate, usage=self.usage, charge=self.charge,
                          context=self.context, conversation=self.conversation, checkpoint=self.checkpoint, saved=self.saved)
        self.result = await engine.run()
        # Bind this exact projection after verification. Nothing from a
        # previous lease, including a checkpoint digest, authorizes release.
        self.result_digest = digest(self.result)

    def persist(self, session):
        task = session.get(ResearchTask, self.id)
        if self.result is None:
            raise RuntimeError("Research ended without a durable result")
        task.result = self.result
        from ..cognition.memory.integration import task_outcome
        from ..cognition.memory.service import best_effort
        best_effort(task_outcome, session, session.get(Job, self.id), self.question.question, self.result,
                    self.conversation, require_corroboration=self.mode == Mode.FACT_CHECK)
        # The memory writer operates inside this transaction. Its writes
        # and the stream must roll back together if the projection changed.
        if not matches_result(self, self.result) or (
                task.result is not self.result and not matches_result(self, task.result)):
            raise ProjectionChanged
        for index, paragraph in enumerate(self.result["answer"].split("\n\n")[:30]):
            if paragraph:
                emit(session, self.id, "answer_chunk", "Answer segment", index=index, text=paragraph)
