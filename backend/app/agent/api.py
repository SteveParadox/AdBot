import hashlib
import json
import time
from typing import Annotated, Literal

from pydantic import Field

from ..schemas import Strict

from fastapi import APIRouter, Header, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..db import AgentMemory, AgentStep, AgentTask, Job, PageVisit, Session, Website, emit, transaction
from ..jobs import make_job
from ..api_support import Limit, Offset, Owner, collection, output, owned
from .contracts import ReviewInput, TaskInput
from .search import validate_post_endpoints
from ..security import Policy

router = APIRouter(prefix="/api/agent", tags=["autonomous agent"])


def task_for(session, identifier, owner):
    job = owned(session, Job, identifier, owner)
    task = session.get(AgentTask, identifier)
    if not task:
        raise HTTPException(404, "Agent task not found")
    return job, task


def task_output(job, task):
    elapsed = max(0, (job.completed_at or time.time()) - job.started_at) if job.started_at else 0
    directory = task.memory.get("directory") or {}
    structured = task.memory.get("structured_capture") or {}
    records = directory.get("records", {})
    route = task.memory.get("execution_route") or {}
    entity = route.get("entity") or directory.get("entity") or ""
    result = task.result or {}
    verification = result.get("verification") or {}
    planning = task.memory.get("planning")
    # Earlier semantic inventories had no source-type gate. Preserve the stored
    # run for inspection without presenting its matches as verified.
    if entity.startswith("semantic:") and result.get("directory") and verification.get("complete") and not verification.get("dimensions"):
        result = {**result, "partial": True, "verification": {**verification, "complete": False,
                  "historical_unverified": True, "explanation": "This run did not verify the requested source type."}}
        if planning and planning.get("plan"):
            nodes = [
                {**node, "status": "blocked", "outcome": "The requested source type was unverified."}
                if node["kind"] == "verify" else node for node in planning["plan"].get("subtasks", [])
            ]
            planning = {**planning, "plan": {**planning["plan"], "subtasks": nodes}}
    return output(job) | {
        "traffic_kind": "automated",
        "automation_session_id": job.id,
        "objective": task.objective,
        "mode": task.mode,
        "options": task.options,
        "result": result,
        "pending_step_id": task.pending_step_id,
        "memory": {**task.memory, "planning": planning} if planning else task.memory,
        "prompt_tokens": task.prompt_tokens,
        "completion_tokens": task.completion_tokens,
        "model_calls": task.model_calls,
        "model_latency_ms": task.model_latency_ms,
        "planning": planning,
        "execution": {
            "strategy": "structured_discovery" if structured else route.get(
                "name", (task.memory.get("planning") or {}).get("route")
                or ("directory_collection" if directory.get("pages") else "general"),
            ),
            "entity": entity or None,
            "collection_kind": directory.get("collection_kind"),
            "collection_url": structured.get("source_url") or directory.get("collection_url"),
            "unique_records": len(structured["records"]) if structured else len(records),
            "matched_records": (len(result.get("structured_records", [])) if structured and verification.get("complete") else
                                sum(row.get("classification") == "match" for row in records.values())),
            "advertised_total": (structured["expected_count"] if structured else
                                 directory["totals"][0] if len(directory.get("totals", [])) == 1 else None),
            "directory_pages": len(directory.get("pages", [])),
            "recovery_actions": directory.get("recovery_actions", 0),
            "classification_calls": (structured.get("classification_calls", 0) if structured else
                                     directory.get("classification_calls", 0)),
            "prevented_repetitions": task.memory.get("prevented_repetitions", 0) + directory.get("repeated_pages", 0),
            "evidence_count": (len(task.result.get("evidence", [])) if task.result else
                               len(task.memory.get("evidence", [])) + sum(row.get("classification") == "match" for row in records.values())),
        },
        "budget": {
            "elapsed_seconds": elapsed,
            "remaining_seconds": max(0, job.snapshot["configuration"]["max_duration_seconds"] - elapsed),
            "remaining_pages": max(0, job.snapshot["configuration"]["max_pages"] - job.pages_visited),
            "remaining_tokens": max(0, task.options["max_tokens"] - task.prompt_tokens - task.completion_tokens),
        },
    }


class CollaborationMemberInput(Strict):
    item_id: str = Field(min_length=1, max_length=64)
    role: Literal["researcher", "extractor", "analyst", "verifier", "writer"]
    objective: str = Field(min_length=8, max_length=4000)
    dependencies: list[str] = Field(default_factory=list, max_length=20)
    max_steps: int = Field(ge=1, le=500, strict=True)
    max_tokens: int = Field(ge=2000, le=1000000, strict=True)


class CollaborationBudgetInput(Strict):
    tokens: int = Field(gt=0, strict=True)
    steps: int = Field(gt=0, strict=True)
    pages: int = Field(gt=0, strict=True)
    seconds: int = Field(gt=0, strict=True)


class CollaborationInput(Strict):
    website_id: str = Field(min_length=1, max_length=36)
    objective: str = Field(min_length=8, max_length=4000)
    members: list[CollaborationMemberInput] = Field(min_length=2, max_length=20)
    budget: CollaborationBudgetInput


@router.post("/collaborations", status_code=201)
def create_collaboration(
    data: CollaborationInput, owner: Owner,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=160)],
):
    from ..automation import get_policy
    from ..cognition.orchestration.contracts import AgentRole, CollaborationPlan, WorkItem
    from ..cognition.orchestration.workspace import KEY, register

    cfg = settings()
    if not cfg.agent_collaboration_enabled:
        raise HTTPException(403, "Collaborative research is disabled")
    digest = hashlib.sha256(json.dumps(data.model_dump(), sort_keys=True).encode()).hexdigest()
    key = "collaboration:" + hashlib.sha256(idempotency_key.encode()).hexdigest()

    def replay(session):
        previous = session.scalar(select(Job).where(Job.owner == owner, Job.idempotency_key == key))
        if previous is None:
            return None
        manifest = previous.snapshot.get(KEY)
        if (previous.payload_hash != digest or not manifest or manifest["id"] != previous.id):
            raise HTTPException(409, "Idempotency key was used for a different collaboration")
        return manifest

    try:
        CollaborationPlan(owner, data.objective, tuple(
            WorkItem(m.item_id, AgentRole(m.role), m.objective, tuple(m.dependencies))
            for m in data.members
        ))
        with transaction() as session:
            get_policy(session, lock=True)
            existing = replay(session)
            if existing is not None:
                return existing
            website = owned(session, Website, data.website_id, owner)
            if website.configuration.get("extraction_dataset_id"):
                raise ValueError("Collaborations do not support dataset extraction")
            if cfg.ai_provider == "disabled":
                raise HTTPException(503, "Collaborative research requires a configured AI provider")
            ids = {}
            for index, member in enumerate(data.members):
                task_input = TaskInput(
                    website_id=website.id, objective=member.objective, mode="supervised",
                    max_steps=member.max_steps, max_tokens=member.max_tokens,
                    allow_form_input=False, allow_search_input=False, allow_downloads=False,
                    session_persistence=False, memory_enabled=False, visual_reasoning=False,
                    output_format="answer",
                )
                job, _ = enqueue_agent_task(
                    session, website, task_input, cfg, key if index == 0 else None, digest,
                )
                ids[member.item_id] = job.id
            members = [
                {"job_id": ids[m.item_id], "role": m.role, "objective": m.objective,
                 "dependencies": [ids[d] for d in m.dependencies]}
                for m in data.members
            ]
            return register(session, owner, data.objective, members, data.budget.model_dump())
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    except IntegrityError:
        with Session() as session:
            existing = replay(session)
            if existing is not None:
                return existing
        raise HTTPException(409, "Concurrent collaboration creation conflict") from None


@router.get("/collaborations")
def list_collaborations(owner: Owner, offset: Offset = 0, limit: Limit = 25):
    from ..cognition.orchestration.workspace import KEY

    with Session() as session:
        # Only anchor jobs carry the namespaced collaboration idempotency key.
        query = select(Job).where(Job.owner == owner, Job.job_type == "agent",
                                  Job.idempotency_key.like("collaboration:%"))
        rows = session.scalars(query.order_by(Job.created_at.desc()).offset(offset).limit(limit)).all()
        return {"items": [
            {"id": job.id, "objective": job.snapshot[KEY]["objective"], "created_at": job.created_at}
            for job in rows if isinstance(job.snapshot.get(KEY), dict)
            and job.snapshot[KEY].get("id") == job.id
        ]}


@router.get("/collaborations/{identifier}")
def collaboration_report(identifier: str, owner: Owner):
    from ..cognition.orchestration.workspace import report

    try:
        with Session() as session:
            return report(session, owner, identifier)
    except LookupError:
        raise HTTPException(404, "Research collaboration not found") from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/config")
def configuration(owner: Owner):
    cfg = settings()
    return {
        "collaboration_enabled": cfg.agent_collaboration_enabled,
        "provider": cfg.ai_provider,
        "model": cfg.ai_model,
        "fallback_provider": cfg.ai_fallback_provider,
        "fallback_model": cfg.ai_fallback_model if cfg.ai_fallback_provider != "disabled" else None,
        "configured": cfg.ai_provider != "disabled",
        "max_steps": cfg.agent_max_steps,
        "max_tokens": cfg.agent_max_tokens,
        "provider_rpm": cfg.ai_provider_rpm,
        "provider_tpm": cfg.ai_provider_tpm,
        "memory_enabled": cfg.agent_memory_enabled,
        "visual_reasoning": cfg.vision_available(),
        "session_persistence": cfg.browser_session_persistence,
        "max_tabs": cfg.agent_max_tabs,
        "max_concurrency": cfg.max_concurrency,
        "max_agent_browser_concurrency": min(cfg.max_concurrency, cfg.max_browser_sessions, cfg.max_concurrent_agents),
        "default_target_max_pages": cfg.agent_default_target_max_pages,
        "default_target_max_duration_seconds": cfg.agent_default_target_max_duration_seconds,
        "max_request_chars": cfg.ai_max_request_chars,
        "max_output_tokens": cfg.ai_max_output_tokens,
        "collection_max_rows": cfg.agent_collection_max_rows,
        "classification_max_calls": cfg.agent_classification_max_calls,
        "max_evidence_records": cfg.agent_max_evidence_records,
        "ollama_context_tokens": cfg.ai_ollama_context_tokens,
        "model_timeout_seconds": cfg.ai_timeout_seconds,
        "primary_fallback_timeout_seconds": cfg.ai_primary_fallback_timeout_seconds,
    }


def resolved_task_options(data: TaskInput, cfg):
    vision = cfg.vision_available()
    if data.visual_reasoning is True and not vision:
        raise HTTPException(422, "No configured vision-capable model is available")
    if data.session_persistence is True and not cfg.browser_session_persistence:
        raise HTTPException(422, "Encrypted session persistence is not enabled by the server")
    options = data.model_dump(exclude={"priority", "depends_on"})
    options["visual_reasoning"] = vision if data.visual_reasoning is None else data.visual_reasoning
    options["session_persistence"] = bool(cfg.browser_session_persistence) if data.session_persistence is None else data.session_persistence
    # Distinguish automatic budgets from explicit smaller budgets in request hashes.
    options["max_tokens"] = min(data.max_tokens, cfg.agent_max_tokens) if data.max_tokens is not None else cfg.agent_max_tokens
    return options


def enqueue_agent_task(session, website, data, cfg, idempotency_key, digest):
    """Create a native agent job inside the caller's transaction."""
    options = resolved_task_options(data, cfg)
    options["max_steps"] = min(data.max_steps, cfg.agent_max_steps)
    options["memory_enabled"] = data.memory_enabled and cfg.agent_memory_enabled
    try:
        validate_post_endpoints(options["approved_post_search"], Policy(website.allowed_domains, website.configuration))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    from .planning import specification, initial_plan
    from .routing import directory_intent

    if cfg.ai_provider == "disabled" and not directory_intent(
        data.objective, options, bool(data.dataset_id or website.configuration.get("extraction_dataset_id"))
    ):
        raise HTTPException(503, "This task requires a configured AI provider")
    job = make_job(
        session, website, priority=data.priority, depends_on=data.depends_on, dataset_id=data.dataset_id
    )
    extraction = job.snapshot.get("extraction")
    if data.dataset_query is not None and not extraction:
        raise HTTPException(422, "Dataset queries require a configured extraction dataset")
    if extraction:
        from ..extraction.query import resolve_query
        try:
            options["dataset_query"] = resolve_query(data.objective, extraction["definition"], options.get("dataset_query"))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    spec = specification(data.objective, data.success_criteria, options, website.allowed_domains)
    job.job_type = "agent"
    job.idempotency_key, job.payload_hash = idempotency_key, digest
    task = AgentTask(
        job_id=job.id,
        objective=data.objective,
        mode=data.mode,
        options=options,
        memory={"planning": initial_plan(spec, options["max_steps"], bool(job.snapshot.get("extraction")))},
    )
    session.add(task)
    session.flush()
    emit(session, job.id, "agent_queued", "Goal-driven task queued", objective=data.objective)
    return job, task


@router.post("/tasks", status_code=201)
def create_task(data: TaskInput, owner: Owner, idempotency_key: Annotated[str | None, Header(max_length=160)] = None):
    cfg = settings()
    request_values = (
        data.model_dump(exclude={"priority", "depends_on"})
        if not data.priority and not data.depends_on
        else data.model_dump()
    )
    for optional in ("dataset_id", "output_format", "dataset_query"):
        if request_values.get(optional) is None:
            request_values.pop(optional, None)
    digest = hashlib.sha256(json.dumps(request_values, sort_keys=True).encode()).hexdigest()
    accepted_digests = {digest}
    # Requests made before capability defaults changed had false for omitted flags.
    # Only permit legacy replay when the caller actually omitted the new defaults.
    old_defaults = dict(request_values)
    for flag in ("visual_reasoning", "session_persistence", "allow_downloads"):
        if flag not in data.model_fields_set:
            old_defaults[flag] = False
    replay_values = [request_values, old_defaults]
    if data.max_tokens is None:
        # Earlier clients omitted the budget and were hashed with 60,000 tokens.
        replay_values += [{**values, "max_tokens": 60000} for values in replay_values]
    for values in replay_values:
        accepted_digests.add(hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest())
        if data.allow_search_input and not data.approved_post_search:
            legacy_values = {k: v for k, v in values.items()
                             if k not in {"allow_search_input", "approved_post_search"}}
            accepted_digests.add(hashlib.sha256(json.dumps(legacy_values, sort_keys=True).encode()).hexdigest())
    try:
        with transaction() as session:
            website = owned(session, Website, data.website_id, owner)
            if idempotency_key:
                previous = session.scalar(select(Job).where(Job.owner == owner, Job.idempotency_key == idempotency_key))
                if previous:
                    if previous.job_type != "agent" or previous.payload_hash not in accepted_digests:
                        raise HTTPException(409, "Idempotency key was used for a different request")
                    return task_output(previous, session.get(AgentTask, previous.id))
            job, task = enqueue_agent_task(session, website, data, cfg, idempotency_key, digest)
            return task_output(job, task)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    except IntegrityError:
        with Session() as session:
            old = session.scalar(select(Job).where(Job.owner == owner, Job.idempotency_key == idempotency_key))
            if old and old.job_type == "agent" and old.payload_hash in accepted_digests:
                return task_output(old, session.get(AgentTask, old.id))
        raise HTTPException(409, "Concurrent task creation conflict; retry with the same key") from None


@router.post("/preview")
def preview(data: TaskInput, owner: Owner):
    from .planning import specification, initial_plan

    with Session() as session:
        website = owned(session, Website, data.website_id, owner)
        if data.dataset_id:
            from ..db import Dataset

            dataset = owned(session, Dataset, data.dataset_id, owner)
            if dataset.website_id != website.id:
                raise HTTPException(422, "Dataset must belong to the selected website")
        try:
            options = resolved_task_options(data, settings())
            validate_post_endpoints(options["approved_post_search"], Policy(website.allowed_domains, website.configuration))
            dataset_id = data.dataset_id or website.configuration.get("extraction_dataset_id")
            if dataset_id:
                from ..db import Dataset, ExtractionSchema
                from ..extraction.query import resolve_query
                dataset = owned(session, Dataset, dataset_id, owner)
                if dataset.website_id != website.id:
                    raise HTTPException(422, "Dataset must belong to the selected website")
                definition = session.get(ExtractionSchema, dataset.schema_id).definition
                options["dataset_query"] = resolve_query(data.objective, definition, options.get("dataset_query"))
            elif data.dataset_query is not None:
                raise HTTPException(422, "Dataset queries require a configured extraction dataset")
            spec = specification(data.objective, data.success_criteria, options, website.allowed_domains)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return initial_plan(
            spec,
            min(data.max_steps, settings().agent_max_steps),
            bool(data.dataset_id or website.configuration.get("extraction_dataset_id")),
        )


@router.get("/tasks")
def tasks(owner: Owner, offset: Offset = 0, limit: Limit = 25):
    with Session() as session:
        query = select(Job).where(Job.owner == owner, Job.job_type == "agent").order_by(Job.created_at.desc())
        rows = session.scalars(query.offset(offset).limit(limit)).all()
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        task_rows = {task.job_id: task for task in session.scalars(
            select(AgentTask).where(AgentTask.job_id.in_([job.id for job in rows]))
        )} if rows else {}
        return {"items": [task_output(job, task_rows[job.id]) for job in rows], "total": total}


@router.get("/tasks/{identifier}")
def task(identifier: str, owner: Owner):
    with Session() as session:
        return task_output(*task_for(session, identifier, owner))


@router.get("/tasks/{identifier}/steps")
def steps(identifier: str, owner: Owner, offset: Offset = 0, limit: Limit = 100, after_id: int = 0,
          newest_first: bool = False, through_number: Annotated[int | None, Query(ge=1)] = None):
    with Session() as session:
        task_for(session, identifier, owner)
        order = AgentStep.number.desc() if newest_first else AgentStep.number.asc()
        query = select(AgentStep).where(AgentStep.job_id == identifier, AgentStep.id > after_id)
        if through_number is not None:
            query = query.where(AgentStep.number <= through_number)
        return collection(session, query.order_by(order), offset, limit)


@router.post("/tasks/{identifier}/review")
def review(identifier: str, data: ReviewInput, owner: Owner):
    with transaction() as session:
        job, task = task_for(session, identifier, owner)
        step = session.get(AgentStep, data.step_id)
        if (
            job.status not in {"running", "paused", "waiting_user"}
            or not step
            or step.job_id != identifier
            or task.pending_step_id != step.id
            or step.status != "waiting_user"
            or step.approved is not None
        ):
            raise HTTPException(409, "This review is stale or already answered")
        changed = session.execute(
            update(AgentStep)
            .where(AgentStep.id == step.id, AgentStep.status == "waiting_user", AgentStep.approved.is_(None))
            .values(approved=data.approved, user_answer=data.answer)
        ).rowcount
        if not changed:
            raise HTTPException(409, "This review is stale or already answered")
        emit(
            session,
            identifier,
            "review_answered",
            "User approved action" if data.approved else "User declined action",
            step_id=step.id,
        )
        return {"accepted": True}


@router.get("/memories")
def memories(owner: Owner, offset: Offset = 0, limit: Limit = 25):
    with Session() as session:
        return collection(
            session,
            select(AgentMemory)
            .where(AgentMemory.owner == owner, AgentMemory.expires_at > time.time())
            .order_by(AgentMemory.created_at.desc()),
            offset,
            limit,
        )


@router.delete("/memories/{identifier}", status_code=204)
def delete_memory(identifier: str, owner: Owner):
    with transaction() as session:
        item = session.get(AgentMemory, identifier)
        if not item or item.owner != owner:
            raise HTTPException(404, "Memory not found")
        session.delete(item)


@router.get("/metrics")
def metrics(owner: Owner):
    with Session() as session:
        jobs = session.scalars(select(Job).where(Job.owner == owner, Job.job_type == "agent")).all()
        counts = {status: sum(j.status == status for j in jobs) for status in {j.status for j in jobs}}
        finished = [j for j in jobs if j.completed_at]
        tasks = session.scalars(select(AgentTask).join(Job).where(Job.owner == owner)).all()
        calls = sum(t.model_calls for t in tasks)
        steps = session.execute(
            select(AgentStep.status, func.count())
            .join(AgentTask)
            .join(Job)
            .where(Job.owner == owner)
            .group_by(AgentStep.status)
        ).all()
        visits = session.scalars(select(PageVisit).join(Job).where(Job.owner == owner, Job.job_type == "agent")).all()
        total_steps = sum(n for _, n in steps)
        return {
            "traffic_kind": "automated",
            "tasks": len(jobs),
            "statuses": counts,
            "success_rate": counts.get("completed", 0) / len(finished) if finished else None,
            "average_seconds": sum(j.completed_at - j.started_at for j in finished if j.started_at) / len(finished)
            if finished
            else 0,
            "steps": dict(steps),
            "average_steps": sum(n for _, n in steps) / len(jobs) if jobs else 0,
            "tokens": sum(t.prompt_tokens + t.completion_tokens for t in tasks),
            "model_calls": calls,
            "average_model_latency_ms": sum(t.model_latency_ms for t in tasks) / calls if calls else 0,
            "navigation_failure_rate": sum(
                bool(p.error) or (p.http_status is not None and p.http_status >= 400) for p in visits
            )
            / len(visits)
            if visits
            else None,
            "action_replan_rate": dict(steps).get("failed", 0) / total_steps if total_steps else 0,
            "recovery_attempts": sum(j.retry_count for j in jobs),
            "uninterrupted_session_rate": sum(j.retry_count == 0 for j in jobs) / len(jobs) if jobs else None,
        }
