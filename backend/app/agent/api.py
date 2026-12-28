import hashlib
import json
import time
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..db import AgentMemory, AgentStep, AgentTask, Job, PageVisit, Session, Website, emit, transaction
from ..jobs import TERMINAL, make_job
from ..api_support import Limit, Offset, Owner, collection, owned
from . import report_views
from .contracts import EvidenceInquiry, ReviewInput, TaskInput
from .search import validate_post_endpoints
from ..security import Policy

router = APIRouter(prefix="/api/agent", tags=["autonomous agent"])


def task_for(session, identifier, owner):
    job = owned(session, Job, identifier, owner)
    task = session.get(AgentTask, identifier)
    if not task:
        raise HTTPException(404, "Agent task not found")
    return job, task


def _plan_view(state, *, running, terminal, confirmed):
    """A saved selection is a resume point. Only a running worker can own it.

    Derive this view from the job on every read, including queue cancellation
    and lease expiry. Never rewrite the underlying checkpoint or its receipts.
    """
    if not isinstance(state, dict) or not state.get("plan"):
        return state
    nodes = []
    for node in state["plan"].get("subtasks", []):
        if node.get("kind") == "verify" and node.get("status") == "completed" and not confirmed:
            node = {**node, "status": "blocked" if terminal else "pending", "evidence_ids": [],
                    "outcome": "Final verification was not published." if terminal else ""}
        elif not running and node.get("status") == "active":
            node = {**node, "status": "blocked" if terminal else "pending",
                    "outcome": "The job stopped before this subtask finished." if terminal else node.get("outcome", "")}
        nodes.append(node)
    selection = {} if running else {"active_subtask": None, "ready_subtasks": []}
    return {**state, **selection, "plan": {**state["plan"], "subtasks": nodes}}


def task_output(job, task):
    now = job.completed_at or time.time()
    elapsed = max(0, now - job.started_at) if job.started_at else 0
    from .adaptive.contract import bound
    result, progress, receipt = report_views.read(job, task)
    visible = progress if bound(job, task) else task.memory
    options = task.options if isinstance(task.options, dict) else {}
    state = job.execution_state if isinstance(job.execution_state, dict) else {}
    adaptive = visible.get("adaptive_budget") or {}
    maximum_calls = adaptive.get("max_model_calls")
    submitted = options.get("max_steps", settings().agent_max_steps)
    step_ceiling = min(submitted, adaptive.get("max_steps", submitted))
    steps = state.get("observed_steps")
    if steps is None and not job.started_at:
        steps = 0
    elif type(steps) is not int or steps < 0:
        steps = None
    directory = progress.get("directory") or {}
    structured = progress.get("structured_capture") or {}
    records = directory.get("records") or {}
    route = progress.get("execution_route") or {}
    entity = route.get("entity") or directory.get("entity") or ""
    report = (result or progress.get("research_partial") or {}).get("report")
    if route.get("name") != "report" or not isinstance(report, dict) or report.get("version") != 1:
        report = None
    verification = result.get("verification") or {}
    planning = progress.get("planning")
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
    verification = result.get("verification") or {}
    supported = {key for check in verification.get("checks", []) if check.get("met") for key in check.get("evidence_ids", [])}
    supported.update(key for ids in verification.get("supported_criteria", {}).values() for key in ids)
    if verification.get("historical_unverified"):
        supported.clear()
    available_ids = {row["id"] for row in result.get("evidence", progress.get("evidence", []))}
    phase = ("partially_completed" if result.get("partial") else "completed" if job.status == "completed" else
             "failed" if job.status == "failed" else visible.get("current_stage", "inspecting_content"))
    provider_request = (visible.get("model_requests") or [{}])[-1]
    review = visible.get("claim_review")
    confirmed = job.status == "completed" and verification.get("complete") is True and not result.get("partial")
    from .effects import summary
    effects = summary(job.execution_state or {})
    uncertain = bool(effects["uncertain"])
    confirmed = confirmed and not uncertain
    running = (job.status == "running" and job.lease_until > now
               and (job.execution_state or {}).get("worker_started") and not job.cancel_requested)
    lifecycle = {"running": running, "terminal": job.status in TERMINAL, "confirmed": confirmed}
    planning = _plan_view(planning, **lifecycle)
    if "planning" in result:
        result = {**result, "planning": _plan_view(result["planning"], **lifecycle)}
    outcome = ("unverified_effect" if uncertain else "verified" if confirmed else "partial" if result.get("partial")
               else "failed" if job.status == "failed" else "cancelled" if job.status == "cancelled" else "unresolved")
    from .adaptive.reasoning import presentation
    from .adaptive.priority import presentation as learning_progress
    return report_views.job_output(job, receipt) | {
        **(learning_progress(job, task) if visible and bound(job, task) else {}),
        **(presentation(visible, job, task, confirmed, now) if bound(job, task) else {}),
        "traffic_kind": "automated",
        "automation_session_id": job.id,
        "objective": task.objective,
        "mode": task.mode,
        "options": options,
        "result": result,
        "pending_step_id": task.pending_step_id,
        "memory": {key: planning if key == "planning" else value for key, value in progress.items()
                   if key not in {"capture_receipts", "report_capture", "report_recheck_step"}},
        "prompt_tokens": task.prompt_tokens,
        "completion_tokens": task.completion_tokens,
        "model_calls": task.model_calls,
        "model_latency_ms": task.model_latency_ms,
        "planning": planning,
        "execution": {
            "strategy": "structured_discovery" if structured else route.get(
                "name", (visible.get("planning") or {}).get("route")
                or ("directory_collection" if directory.get("pages") else "general"),
            ),
            "entity": entity or None,
            "collection_kind": directory.get("collection_kind"),
            "collection_url": structured.get("source_url") or directory.get("collection_url"),
            "unique_records": (report.get("candidate_identities", 0) if report else
                               len(structured["records"]) if structured else len(records)),
            "matched_records": (report.get("qualifying", 0) if report else
                                len(result.get("structured_records", [])) if structured and verification.get("complete") else
                                sum(row.get("classification") == "match" for row in records.values())),
            "advertised_total": (structured["expected_count"] if structured else
                                 directory["totals"][0] if len(directory.get("totals", [])) == 1 else None),
            "directory_pages": len(directory.get("pages", [])),
            "recovery_actions": directory.get("recovery_actions", 0),
            "classification_calls": (structured.get("classification_calls", 0) if structured else
                                     directory.get("classification_calls", 0)),
            "prevented_repetitions": visible.get("prevented_repetitions", 0) + directory.get("repeated_pages", 0),
            "evidence_count": (len(result.get("evidence", [])) if result else
                               len(progress.get("evidence", [])) + sum(row.get("classification") == "match" for row in records.values())),
            "verified_evidence_count": len(supported & available_ids),
            "phase": phase,
            "requirement_coverage": {key: bool(ids) for key, ids in visible.get("research_coverage", {}).get("criteria", {}).items()},
            "coverage_verified": confirmed,
            "assessment": {
                "outcome": outcome,
                "objective_outcome": receipt,
                "record_review": progress.get("quantity_review"),
                "effects": effects,
                "runtime": visible.get("runtime_kind", "unknown"),
                "review": review,
                "model": provider_request.get("model"),
                "routing": provider_request.get("routing"),
            },
            "page_relevance": visible.get("page_relevance"),
            "provider": (visible.get("model_requests") or [{}])[-1].get("provider"),
            "provider_failures": len(visible.get("provider_failures", [])),
            "observation_telemetry": visible.get("observation_telemetry"),
            "time_to_first_evidence": max(0, visible["first_evidence_at"] - job.started_at)
                if visible.get("first_evidence_at") and job.started_at else None,
        },
        "budget": {
            "effective_max_steps": step_ceiling,
            "remaining_steps": max(0, step_ceiling - steps) if steps is not None else None,
            "elapsed_seconds": elapsed,
            "remaining_seconds": max(0, min(job.snapshot["configuration"]["max_duration_seconds"] - elapsed,
                                            adaptive.get("deadline", float("inf")) - now)),
            "remaining_pages": max(0, job.snapshot["configuration"]["max_pages"] - job.pages_visited),
            "remaining_tokens": max(0, min(options.get("max_tokens", 0), adaptive.get("max_tokens", options.get("max_tokens", 0)))
                                    - task.prompt_tokens - task.completion_tokens),
            "remaining_model_calls": max(0, maximum_calls - task.model_calls) if maximum_calls is not None else None,
            "adaptive_tier": adaptive.get("tier"),
        },
    }


@router.get("/config")
def configuration(owner: Owner):
    from .adaptive.advice import deployment

    cfg = settings()
    return {
        "adaptive_intelligence": cfg.adaptive_intelligence,
        "adaptive_advice": cfg.adaptive_intelligence and bool(deployment(cfg)),
        "adaptive_learning": cfg.adaptive_intelligence and cfg.adaptive_learning,
        "adaptive_experience": (cfg.adaptive_intelligence and cfg.adaptive_learning and cfg.adaptive_experience
                                and cfg.memory_enabled and cfg.agent_memory_enabled),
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


def _bind_evaluator(session, owner, data, options, website):
    if not data.adaptive:
        return
    from .adaptive.observe import private_address
    if private_address(website.base_url):
        raise HTTPException(422, "Use a public target without sensitive fields")
    if data.dataset_id or website.configuration.get("extraction_dataset_id"):
        raise HTTPException(422, "Use a read-only target without an extraction dataset")
    if data.adaptive_experience:
        from ..cognition.memory.service import policy
        from .adaptive.transfer import REVISION

        current = policy(session, owner)
        if not current.enabled:
            raise HTTPException(409, "Workspace retention is disabled")
        options["experience_scope"] = [data.adaptive_experience, REVISION, current.revision]
    if data.revision_of:
        from .adaptive.contract import revision
        job, previous = task_for(session, data.revision_of, owner)
        if job.website_id != website.id:
            raise HTTPException(404, "Agent task not found")
        if job.status not in TERMINAL:
            raise HTTPException(409, "Finish or cancel the previous revision before replacing its objective")
        options["prior_evaluation"] = revision(job, previous)


def resolved_task_options(data: TaskInput, cfg):
    if data.adaptive and not cfg.adaptive_intelligence:
        raise HTTPException(403, "Adaptive task intelligence is disabled")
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
    if data.adaptive_experience and not (cfg.adaptive_experience and cfg.agent_memory_enabled and cfg.memory_enabled):
        raise HTTPException(403, "Reviewed reading strategies are disabled")
    if data.adaptive_advice:
        from .adaptive.advice import deployment

        options["advice_identity"] = deployment(cfg)
    if data.adaptive_learning:
        from .adaptive.learning import REVISION

        if not cfg.adaptive_learning:
            raise HTTPException(403, "Task-specific reading priority is disabled")
        options["learning_revision"] = REVISION
    if data.adaptive:
        options.update(allow_form_input=False, allow_search_input=False, allow_downloads=False, memory_enabled=False,
                       session_persistence=False, visual_reasoning=False)
    return options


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
            options = resolved_task_options(data, cfg)
            _bind_evaluator(session, owner, data, options, website)
            options["max_steps"] = min(data.max_steps, cfg.agent_max_steps)
            options["memory_enabled"] = not data.adaptive and data.memory_enabled and cfg.agent_memory_enabled
            try:
                validate_post_endpoints(options["approved_post_search"], Policy(website.allowed_domains, website.configuration))
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            from .planning import specification, initial_plan
            from .routing import directory_intent
            from .report_contract import compile_report

            has_dataset = bool(data.dataset_id or website.configuration.get("extraction_dataset_id"))
            if (not data.adaptive and cfg.ai_provider == "disabled" and not directory_intent(data.objective, options, has_dataset)
                    and not compile_report(data.objective, options, has_dataset)):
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
            try:
                spec = specification(data.objective, data.success_criteria, options, website.allowed_domains)
            except ValueError as exc:
                if data.adaptive:
                    raise HTTPException(422, str(exc)) from None
                raise
            if data.adaptive and spec["ambiguities"]:
                raise HTTPException(422, spec["ambiguities"][0]["detail"])
            if data.adaptive:
                job.snapshot = {**job.snapshot, "evaluator_digest": spec["evaluator"]["digest"]}
                if data.adaptive_experience:
                    job.snapshot = {**job.snapshot, "experience_scope": options["experience_scope"]}
                if data.adaptive_learning:
                    job.snapshot = {**job.snapshot, "learning_revision": options["learning_revision"]}
                if data.adaptive_advice:
                    job.snapshot = {**job.snapshot, "advice_identity": options["advice_identity"]}
            job.job_type = "agent"
            job.idempotency_key, job.payload_hash = idempotency_key, digest
            task = AgentTask(
                job_id=job.id,
                objective=data.objective,
                mode=data.mode,
                options=options,
                memory={"planning": initial_plan(spec, options["max_steps"], bool(job.snapshot.get("extraction"))),
                        "runtime_kind": "fixture" if settings().fixture_mode else "configured"},
            )
            session.add(task)
            session.flush()
            emit(session, job.id, "agent_queued", "Goal-driven task queued", objective=data.objective)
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
            _bind_evaluator(session, owner, data, options, website)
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
        job, task = task_for(session, identifier, owner)
        order = AgentStep.number.desc() if newest_first else AgentStep.number.asc()
        query = select(AgentStep).where(AgentStep.job_id == identifier, AgentStep.id > after_id)
        if through_number is not None:
            query = query.where(AgentStep.number <= through_number)
        page = collection(session, query.order_by(order), offset, limit)
        result, _, _ = report_views.read(job, task)
        page["items"] = [report_views.step_output(job, task, row, result=result) for row in page["items"]]
        return page


@router.post("/tasks/{identifier}/check-evidence")
def check_evidence(identifier: str, data: EvidenceInquiry, owner: Owner):
    """Read-only question about one delivered record. No new authority or conclusion for the original task."""
    from .adaptive.inspection import inspect_record, question

    with Session() as session:
        job, task = task_for(session, identifier, owner)
        try:
            plan = question(data.question)
        except (ValueError, IndexError):
            raise HTTPException(422, "Ask one yes or no question about the selected record") from None
        try:
            return inspect_record(session, job, task, data, plan)
        except (KeyError, TypeError, AttributeError, IndexError, ValueError, OverflowError, PermissionError):
            raise HTTPException(409, "No current, verified record for this question") from None


@router.post("/tasks/{identifier}/review")
def review(identifier: str, data: ReviewInput, owner: Owner):
    from .publication import DeadlineExpired, commit_fence, review_window

    with transaction() as session:
        # Missing and foreign tasks must have the same preflight response
        # as GET. Re-read all review authority under lock before writing.
        token = task_for(session, identifier, owner)[0].lease_token
        try:
            job, task, lease, deadline = review_window(session, identifier, token)
        except (InterruptedError, DeadlineExpired):
            raise HTTPException(409, "This review is stale or already answered") from None
        if job.owner != owner:
            raise HTTPException(404, "Resource not found")
        step = session.scalar(select(AgentStep).where(AgentStep.job_id == identifier)
                              .order_by(AgentStep.number.desc()).limit(1).with_for_update()
                              .execution_options(populate_existing=True))
        if (
            job.status not in {"running", "paused", "waiting_user"}
            or not step
            or step.id != data.step_id
            or task.pending_step_id != step.id
            or step.status != "waiting_user"
            or step.approved is not None
        ):
            raise HTTPException(409, "This review is stale or already answered")
        applied = dict(approved=data.approved, user_answer=data.answer)
        if task.options.get("adaptive"):
            from .adaptive.read_scope import confirm_read
            # Additional instructions require a new, independently validated
            # objective. Never persist unvalidated review prose as authority.
            if data.answer.strip():
                applied.update(approved=False, user_answer="Revision requested")
            elif data.approved:
                try:
                    binding = confirm_read(session, job, task, step)
                except (KeyError, TypeError, AttributeError, IndexError, ValueError, PermissionError):
                    raise HTTPException(409, "The reviewed source changed or is unavailable") from None
                applied.update(user_answer="", outcome={"read_review": binding})
            else:
                applied.update(user_answer="")
        changed = session.execute(
            update(AgentStep)
            .where(AgentStep.id == step.id, AgentStep.status == "waiting_user", AgentStep.approved.is_(None))
            .values(**applied)
        ).rowcount
        if not changed:
            raise HTTPException(409, "This review is stale or already answered")
        emit(
            session,
            identifier,
            "review_answered",
            "User approved action" if applied["approved"] else "User declined action",
            step_id=step.id,
        )
        try:
            commit_fence(session, lease, deadline)
        except (InterruptedError, DeadlineExpired):
            raise HTTPException(409, "This review expired before the answer was recorded") from None
        return {"accepted": True}


@router.get("/memories")
def memories(owner: Owner, offset: Offset = 0, limit: Limit = 25):
    with Session() as session:
        if settings().memory_enabled:
            from ..db import MemoryEntry
            from ..cognition.memory.service import public
            query = select(MemoryEntry).where(
                MemoryEntry.owner == owner, MemoryEntry.access == "workspace", MemoryEntry.expires_at > time.time()
            ).order_by(MemoryEntry.created_at.desc(), MemoryEntry.id)
            total = session.scalar(select(func.count()).select_from(query.subquery()))
            return {"items": [{**public(row), "objective": row.content[:160], "content": {"summary": row.content, "provenance": row.provenance}} for row in session.scalars(query.offset(offset).limit(limit))], "total": total}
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
        if not item:
            from ..db import MemoryEntry
            from ..cognition.memory.service import Scope, forget
            row = session.scalar(select(MemoryEntry).where(
                MemoryEntry.id == identifier, MemoryEntry.owner == owner, MemoryEntry.access == "workspace"))
            if not row:
                raise HTTPException(404, "Memory not found")
            forget(session, Scope(owner, row.namespace, row.task_id, row.agent_id), [identifier])
            return
        if item.owner != owner:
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
