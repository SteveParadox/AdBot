import time
import asyncio
import json
import hashlib
from asyncio import Lock
from dataclasses import asdict, replace
from urllib.parse import urlsplit

from playwright.async_api import Error as BrowserError

from sqlalchemy import event as sql_event, func, select

from ..browser import BrowserCrashed, Runner
from ..config import settings
from ..concurrency import database_call
from ..db import AgentStep, AgentTask, Website, emit, transaction
from ..document_status import usable_document
from ..jobs import owned_job
from . import qualification, source_scope
from .adaptation import limited_recovery, observed_frontier, read_issue, record_read, retired_sources
from .contracts import AnswerDraft, Decision, ExcerptSelection, Verification
from .controller import Controller, NavigationFailed
from .directory import DirectoryCollection, directory_link, directory_result, matching_collection
from .routing import (ExecutionRoute, InformationalAssessment, RouteAssessment, ambiguous_subject, assessed_entity,
                      collection_kinds, exhaustive_request, factual_question, inventory_route, requested_operation, select_route,
                      task_text_only, title_lookup, words)
from .memory import action_key, decrypt_session, encrypt_session, relevant_memories, semantic_action_key
from .model import (ModelAccountingError, ModelDeadlineExceeded, ModelBudgetExceeded, ModelCallBudgetExceeded,
                    ModelClient, ModelContextExceeded, ModelError, ModelProvidersUnavailable,
                    ModelRefusal, ModelUnclearRejection)
from .model_accounting import AdmissionScopeChanged, HintsRevoked, check_model_admission, local_ledger
from .publication import commit_fence, lock_controls
from .read_proposals import ReadProposals, enumeration_destination
from .budgeting import adaptive_budget, model_call_available
from .structure import add_capture, classification_request
from .discovery import (
    MAX_SEARCH_ATTEMPTS, automatic_capture, compact_page, concepts, frontier_candidate, navigation_candidate, relevant_group_signatures,
    requested_link, search_attempt_key, search_control, search_query_allowed, task_token_allowance,
    title_navigation_candidate, update_frontier,
)
from .research import (
    capture_evidence, comparison_coverage, comparison_dimensions, comparison_entities, coverage, destination_key, guard_navigation, ranked_chunks,
    lookup_excerpts, terms,
)


def _scoped_task(session, job):
    """Check the current site owner while loading the leased task."""
    return session.scalar(select(AgentTask).where(
        AgentTask.job_id == job.id,
        select(Website.id).where(Website.id == job.website_id, Website.owner == job.owner).exists(),
    ))


class AgentRunner(Runner):
    def __init__(self, job_id, token):
        super().__init__(job_id, token)
        self.model = ModelClient()
        self.model.on_provider_event = self.report_provider_failure
        self.classification_account_lock = Lock()
        with transaction() as session:
            job = owned_job(session, self.id, self.token, write=True)
            task = _scoped_task(session, job)
            if task is None or job.job_type != "agent":
                raise PermissionError("Agent website unavailable")
            self.options = {
                **task.options,
                "memory_enabled": (task.options.get("memory_enabled") is True and settings().agent_memory_enabled
                                   and job.status == "running" and not job.cancel_requested and not job.pause_requested),
                "session_persistence": bool(task.options.get("session_persistence")
                                            and settings().browser_session_persistence),
            }
            self.deadline = job.started_at + self.cfg["max_duration_seconds"]
            self.objective, self.mode = task.objective, task.mode
            self.memory_owner, self.memory_namespace = job.owner, job.website_id
            self.isolated_reviews = job.execution_state.get("isolated_reviews", 0)
            self.memory = {
                "visited_urls": [],
                "evidence": [],
                "failures": [],
                "answers": [],
                "recent_actions": [],
                **(task.memory or {}),
            }
            from .adaptive.contract import bound, require_enabled, validate_scope
            if bound(job, task):
                require_enabled(self.options)
                self.evaluator = validate_scope(self.memory, job, task)
                from .adaptive.advice import permit
                permit(job, task)
            route = select_route(self.objective, self.options, bool(self.snapshot.get("extraction")))
            cached_route = self.memory.get("execution_route")
            if cached_route and route.name == "general" and not self.snapshot.get("extraction"):
                route = ExecutionRoute(**cached_route)
            envelope = adaptive_budget(
                self.objective, route, {**self.options, "mode": self.mode},
                started_at=job.started_at, duration=self.cfg["max_duration_seconds"],
                previous=self.memory.get("adaptive_budget"),
            )
            if self.options.get("adaptive"):
                from .adaptive.limits import anchor
                anchor(job, task, envelope)
            self.memory["adaptive_budget"] = envelope
            self.deadline = envelope["deadline"]
            self.options["max_tokens"] = envelope["max_tokens"]
            self.options["max_steps"] = envelope["max_steps"]
            # Commit the absolute deadline before any model call or browser work.
            task.memory = {**task.memory, "adaptive_budget": envelope}
            self.restored_session = (
                decrypt_session(task.encrypted_session) if self.options["session_persistence"] else None
            )
            self.embedding_cache = {}
            self.hints = (
                relevant_memories(session, job.owner, job.website_id, self.objective)
                if self.options["memory_enabled"] and not self.options.get("adaptive")
                else []
            )

    def _legacy_hints(self):
        from ..cognition.memory.service import Scope, agent_recall_allowed
        with transaction() as session:
            if not agent_recall_allowed(session, Scope(self.memory_owner, self.memory_namespace, self.id), self.token):
                return []
            return relevant_memories(session, self.memory_owner, self.memory_namespace, self.objective)

    def context_options(self):
        headers = {"X-AdBot-Automation": "true", "X-AdBot-Session": self.id}
        return {
            "accept_downloads": False,
            "extra_http_headers": headers,
            **({"storage_state": self.restored_session} if self.restored_session else {}),
        }

    def proxy_method_allowed(self, method, url):
        return self.controller.allow_proxy_method(method, url) if hasattr(self, "controller") else False

    async def reserve_effect(self, step_id, request, field_key=None):
        from .effects import reserve
        return await database_call(
            reserve, self.id, self.token, step_id, request.method, request.url,
            request.headers.get("content-type", ""), request.post_data_buffer or b"", field_key,
        )

    async def goto_document(self, page, url, **options):
        if getattr(self, "options", {}).get("adaptive"):
            from .adaptive.limits import cutoff

            seconds = cutoff(self, self.deadline) - time.time()
            options["timeout"] = max(1, min(options["timeout"], int(seconds * 1000)))
            async with asyncio.timeout(seconds):
                return await self.controller.goto_document(url, page=page, **options)
        return await self.controller.goto_document(url, page=page, **options)

    async def dispatch_effect(self, step_id, key):
        from .effects import handoff
        return await database_call(handoff, self.id, self.token, step_id, key)

    def handle_popup(self, popup, initial):
        # Controller owns popup handling and explicit tab creation for agent jobs.
        pass

    def response_for(self, page):
        if not hasattr(self, "controller"):
            return super().response_for(page)
        return next((tab.get("last_response") for tab in self.controller.tabs.values() if tab["page"] == page), None)

    async def handle_dialog(self, dialog):
        # Controller attaches one handler to every agent tab, including the first.
        pass

    def account(self, prompt, completion, latency, reserve, reservation=None, *, session=None, usage=None):
        if session is None:
            with transaction() as current:
                if reserve:
                    lock_controls(current)
                return self.account(prompt, completion, latency, reserve, reservation, session=current, usage=usage)
        job = owned_job(session, self.id, self.token, write=True)
        if reserve:
            lease_until = check_model_admission(session, job, self.gate)
            task = _scoped_task(session, job)
            if (task is None or job.job_type != "agent"
                    or (job.owner, job.website_id) != (self.memory_owner, self.memory_namespace)):
                raise AdmissionScopeChanged("Worker scope changed during model admission")
            binding = (reservation or {}).get("hint_binding")
            if binding is not None:
                from ..cognition.memory.service import Scope
                if self.options.get("memory_enabled") is not True:
                    raise HintsRevoked
                binding.require(session, Scope(job.owner, job.website_id, self.id),
                                objective=self.objective, lease_token=self.token)
            envelope = task.memory.get("adaptive_budget")
            if envelope and envelope["deadline"] <= time.time():
                raise ModelDeadlineExceeded("Task time budget exhausted before provider dispatch")
            from .adaptive.contract import bound
            if self.options.get("adaptive") or bound(job, task):
                from .adaptive.read_scope import check_scope

                check_scope(session, self, job, task, self.snapshot["base_url"])
                from .adaptive.advice import reserve as reserve_advice

                metadata = reservation or {}
                from .adaptive.limits import cutoff

                lease_until = cutoff(self, lease_until)
                reserve_advice(session, job, task, metadata.get("reading"), metadata, envelope["max_tokens"],
                               task.prompt_tokens + task.completion_tokens, prompt + completion)
            if not model_call_available(envelope, task.model_calls, (reservation or {}).get("purpose")):
                raise ModelCallBudgetExceeded("Task model-call budget exhausted before provider dispatch")
            provider_index = (reservation or {}).get("provider_index", 0)
            maximum = min(self.options["max_tokens"], envelope["max_tokens"]) if envelope else self.options["max_tokens"]
            spent = task.prompt_tokens + task.completion_tokens
            finalization_estimate = None
            if (reservation or {}).get("purpose") == "decide" and getattr(self, "research_mode", False):
                cfg = settings()
                passages = self.memory.get("evidence", [])[:12]
                evidence_bytes = sum(len(row["quote"].encode("utf-8")) for row in passages)
                criteria_bytes = sum(len(item.encode("utf-8")) for item in self.research_criteria())
                # Estimate schema and instructions, excerpts, synthesis, and verifier output/reasoning.
                finalization_estimate = (1200 + (evidence_bytes + criteria_bytes) // 3
                                         + cfg.ai_max_output_tokens
                                         + (min(1536, cfg.ai_max_output_tokens) if getattr(self, "informational_mode", False) else 0))
            available, held, final = task_token_allowance(
                maximum, spent, fallback_reserve=settings().agent_fallback_tokens,
                primary=(reservation or {}).get("primary_attempt", provider_index == 0) and len(settings().model_providers()) > 1,
                purpose=(reservation or {}).get("purpose"),
                finalization_estimate=finalization_estimate,
                handoff=bool(getattr(getattr(self, "model", None), "fallback_active", False)
                             or getattr(self, "fallback_notified", 0)),
            )
            if prompt + completion > available:
                raise ModelBudgetExceeded(
                    f"Model token budget exhausted before request: {prompt} estimated input + {completion} reserved output, "
                    f"{max(0, maximum - spent)} remaining, {held} held for fallback, {final} held for finalization",
                    available_tokens=available,
                )
            # A purpose-specific first choice does not consume the task's
            # fallback reserve or disable the hold during a schema retry.
            selected = (reservation or {}).get("routing", {}).get("source") in {"evaluated", "capability"}
            if getattr(self, "fallback_notified", 0) != provider_index:
                cfg = settings()
                order = [name.strip() for name in cfg.ai_provider_order.split(",") if name.strip()]
                provider = (reservation or {}).get("provider") or (
                    order[provider_index] if provider_index < len(order) else "local"
                )
                emit(
                    session,
                    self.id,
                    "model_selection" if selected else "model_fallback",
                    f"Using {provider} for this task",
                    provider=provider,
                    model=settings().model_providers()[provider_index][2],
                )
            if (reservation or {}).get("isolated_review"):
                from .isolated_review import MAX_RECHECKS

                # Debit with dispatch, independently of the last browser checkpoint.
                used = job.execution_state.get("isolated_reviews", 0)
                if reservation["purpose"] != "verify" or type(used) is not int or not 0 <= used < MAX_RECHECKS:
                    raise ModelCallBudgetExceeded("Isolated claim review budget exhausted")
                job.execution_state = {**job.execution_state, "isolated_reviews": used + 1}
            task.model_calls += 1
            metrics = list(task.memory.get("model_requests", self.memory.get("model_requests", ())))
            metrics.append({k: v for k, v in (reservation or {}).items() if k in {
                "purpose", "provider", "model", "request_chars", "estimated_input_tokens", "routing",
            }})
            del metrics[:-100]
            task.memory = {**task.memory, "current_stage": self.memory.get("current_stage"), "model_requests": list(metrics)}
            task.prompt_tokens += prompt
            task.completion_tokens += completion
            commit_fence(session, lease_until, envelope.get("deadline") if envelope else None)
            # The caller may still roll back this transaction (e.g. shared
            # extraction accounting). Do not leak a refused reservation into
            # a future checkpoint or disable the fallback budget.
            current = session.get_transaction()

            @sql_event.listens_for(session, "after_commit", once=True)
            def publish_admission(committed):
                if committed.get_transaction() is current and not committed.in_nested_transaction():
                    self.memory["model_requests"] = metrics
                    if not selected:
                        self.fallback_notified = provider_index

            return (prompt, completion)
        # Already issued work still needs its original ledger reconciled.
        task = session.get(AgentTask, self.id)
        task.prompt_tokens += prompt - reservation[0]
        task.completion_tokens += completion - reservation[1]
        task.model_latency_ms += latency
        if usage is not None:
            identifier, totals = usage
            task.memory = {**task.memory, "model_usage": {
                **task.memory.get("model_usage", {}), identifier: totals,
            }}

    async def provider_notice(self, kind, message, **details):
        def save_notice():
            with transaction() as session:
                failure = kind == "model_provider_unavailable"
                owned_job(session, self.id, self.token, write=failure)
                emit(session, self.id, kind, message, **details)
                if failure:
                    # A terminal provider failure can end the job before any
                    # subsequent browser checkpoint. Commit telemetry atomically.
                    task = session.get(AgentTask, self.id)
                    fields = ("provider", "model", "failure_category", "retry_after")
                    entry = {k: details[k] for k in fields if k in details}
                    history = [*task.memory.get("provider_failures", []), entry][-30:]
                    task.memory = {**task.memory, "provider_failures": history}
                    return history
        return await database_call(save_notice)

    async def report_provider_failure(self, event):
        async with self.classification_account_lock:
            self.memory["provider_failures"] = await self.provider_notice(
                "model_provider_unavailable",
                f"{event['provider']}: {event['reason']}",
                **event,
            )

    def check_retry_capacity(self, purpose):
        with transaction() as session:
            job = owned_job(session, self.id, self.token)
            if job.cancel_requested:
                raise asyncio.CancelledError
            task = session.get(AgentTask, self.id)
            if not model_call_available(task.memory.get("adaptive_budget"), task.model_calls, purpose):
                raise ModelCallBudgetExceeded("No task calls remain for provider recovery")

    async def ask_model(self, kind, payload, schema, observation=None, *, wait_for_provider=True, client=None,
                        isolated_review=False, reading=None):
        extra = {}
        if getattr(self, "options", {}).get("adaptive") or reading is not None:
            from .adaptive.advice import PROMPT, Batch, Selection, available, handoff

            if (not isinstance(reading, Batch) or not available(self.options) or schema is not Selection
                    or kind != "route" or client or wait_for_provider or observation or isolated_review
                    or payload != json.loads(reading.content)):
                raise PermissionError("Only local prioritization of observed readings is available")
            extra = {"system_prompt": PROMPT, "pinned_local": (settings().ai_base_url, settings().ai_model),
                     "before_send": lambda validate_quota: handoff(self, reading, validate_quota)}
        research = getattr(self, "research_mode", False)
        image = (
            settings().artifact_dir / observation["screenshot_path"]
            if observation and observation.get("screenshot_path") and self.options["visual_reasoning"]
            and settings().vision_available()
            and (not research or not observation.get("elements") or observation.get("dialogs")
                 or set(words(self.objective)) & {"layout", "appearance", "color", "colour", "screenshot"})
            else None
        )
        inference_admissions = 0

        @local_ledger
        async def account_async(*args):
            nonlocal inference_admissions
            if len(args) >= 5 and args[3] and isinstance(args[4], dict):
                args = (*args[:4], {**args[4], "purpose": kind})
                if isolated_review:
                    args[4]["isolated_review"] = True
                if reading is not None:
                    args[4]["reading"] = reading
            # All model purposes share one serialized admission/accounting path.
            async with self.classification_account_lock:
                if not args[3] and hasattr(selected_client, "usage_totals"):
                    snapshot = (selected_client.usage_id, dict(selected_client.usage_totals))
                    result = await database_call(self.account, *args, usage=snapshot)
                else:
                    result = await database_call(self.account, *args)
                if args[3]:
                    inference_admissions += 1
                return result

        provider_waits = 0
        while True:
            remaining = self.deadline - time.time() - 5
            if remaining <= 0:
                raise ModelDeadlineExceeded("Task time budget exhausted before model request")
            if hasattr(self, "gate"):
                try:
                    async with asyncio.timeout(remaining):
                        await self.gate.wait()
                except TimeoutError:
                    raise ModelDeadlineExceeded("Task time budget exhausted while paused before model request") from None
                remaining = self.deadline - time.time() - 5
                if remaining <= 0:
                    raise ModelDeadlineExceeded("Task time budget exhausted while paused before model request")
            try:
                self.memory["current_stage"] = {"synthesize": "generating_answer", "verify": "verifying_information",
                                                 "decide": "inspecting_content"}.get(kind, "reasoning")
                time_reserve = (min(20, remaining / 4) if research and kind == "decide"
                                and self.memory.get("evidence") else 0)
                selected_client = client or self.model
                tier = self.memory.get("adaptive_budget", {}).get("tier")
                attempt_limit = 1 if isolated_review or reading is not None else (4 if tier == "configured" else 3)
                selected_client.provider_attempt_limit = max(0, attempt_limit - inference_admissions)
                try:
                    return await selected_client.request(
                        kind, payload, schema, account_async, image, timeout_cap_seconds=remaining - time_reserve, **extra,
                    )
                finally:
                    # Each client owns its counters; avoid double counting cumulative
                    # snapshots when parallel classifiers settle independently.
                    if hasattr(selected_client, "usage_totals"):
                        self.memory.setdefault("model_usage", {})[selected_client.usage_id] = dict(selected_client.usage_totals)
            except ModelProvidersUnavailable as exc:
                if (not wait_for_provider or exc.retry_after is None or provider_waits >= 2
                        or provider_waits and exc.retry_after > 1):
                    raise
                if inference_admissions >= attempt_limit:
                    if selected_client.provider_attempt_limit == 0:
                        raise
                    # Surface the transport's exhausted-attempt result before
                    # opening any client or waiting out an irrelevant cooldown.
                    continue
                if self.memory.get("adaptive_budget", {}).get("max_model_calls") is not None:
                    await database_call(self.check_retry_capacity, kind)
                if kind == "decide" and getattr(self, "comparison_mode", False) and exc.retry_after > 8:
                    raise
                remaining = self.deadline - time.time() - 5
                if exc.retry_after >= remaining:
                    raise ModelDeadlineExceeded("Model providers cannot recover within the remaining task time budget") from exc
                await self.provider_notice(
                    "model_waiting",
                    f"Model providers temporarily unavailable; retrying in {exc.retry_after:.1f}s",
                    retry_after=exc.retry_after,
                    providers=exc.failures,
                )
                # This is inference recovery before dispatch, not a browser action.
                # Preserve the schema, observation and action budget. Each
                # admission independently rechecks any optional history.
                provider_waits += 1
                await asyncio.sleep(exc.retry_after)

    def _persist_memory(self, session, saved_memory):
        """A full snapshot may never roll back the resolved task budget."""
        from .review_protocol import digest

        pending = self.options.get("adaptive") and getattr(self, "pending_priority", None)
        if pending:
            # Serialize the authorization check before the task lock, as for reads.
            from .adaptive.read_scope import window
            from .publication import commit_fence

            job, lease, deadline = window(session, self, self.snapshot["base_url"], document=False)
            task = session.get(AgentTask, self.id)
        else:
            job = owned_job(session, self.id, self.token, write=True)
            task = session.get(AgentTask, self.id, with_for_update=True)
        if job.lease_until <= time.time():
            raise InterruptedError("Worker lease expired before checkpoint")
        if (not isinstance(saved_memory.get("adaptive_budget"), dict)
                or digest(task.memory.get("adaptive_budget")) != digest(saved_memory["adaptive_budget"])):
            raise InterruptedError("The task budget changed before checkpoint")
        if self.options.get("adaptive"):
            from .adaptive.limits import checkpoint
            saved_memory = checkpoint(job, task, self, saved_memory)
        task.memory = saved_memory
        if pending:
            from .adaptive.priority import checkpoint as save_priority
            save_priority(session, job, self, pending)
            commit_fence(session, lease, min(deadline, self.deadline))
        return task

    async def _checkpoint_data(self, controller):
        from ..public_urls import sensitive_url

        # Never persist a bearer URL, or restore a modified version of one.
        # Recovery can reopen the authorized base URL if no safe tab remains.
        self.memory["tabs"] = [
            {"tab_id": key, "url": tab["page"].url, "purpose": tab["purpose"],
             "history": [url for url in tab["history"][-30:] if not sensitive_url(url)]}
            for key, tab in controller.tabs.items() if not sensitive_url(tab["page"].url)
        ]
        self.memory["active_tab"] = controller.active
        # Keep working memory bounded. Durable per-step observations remain in SQL.
        self.memory["recent_actions"] = self.memory["recent_actions"][-12:]
        self.memory["failures"] = self.memory["failures"][-30:]
        self.memory["answers"] = self.memory["answers"][-10:]
        state = await controller.context.storage_state() if self.options["session_persistence"] else None
        return json.loads(json.dumps(self.memory)), state

    def _write_checkpoint(self, session, saved_memory, state):
        task = self._persist_memory(session, saved_memory)
        if state is not None:
            task.encrypted_session = encrypt_session(state)

    async def checkpoint(self, controller):
        snapshot = await self._checkpoint_data(controller)

        def save_checkpoint():
            with transaction() as session:
                self._write_checkpoint(session, *snapshot)

        if getattr(self, "pending_priority", None):
            from .adaptive.limits import checked_call
            await checked_call(self, save_checkpoint)
        else:
            await database_call(save_checkpoint)

    async def review(self, step_id, decision, controller, observation):
        if not controller.needs_review(decision, self.mode):
            return False
        from .publication import commit_fence, review_window

        def request_review():
            with transaction() as session:
                job, task, lease, deadline = review_window(session, self.id, self.token)
                step = session.get(AgentStep, step_id)
                if (not step or step.job_id != self.id or task.pending_step_id is not None
                        or step.approved is not None or step.status not in {"observed", "executing"}):
                    raise InterruptedError("Review step is no longer available")
                task.pending_step_id = step_id
                step.status = "waiting_user"
                job.status = "waiting_user"
                emit(session, self.id, "review_requested",
                     decision.text if decision.decision == "ASK_USER" else "Review proposed browser action",
                     step_id=step_id, decision=decision.model_dump())
                commit_fence(session, lease, deadline)

        def consume_review():
            with transaction() as session:
                job, task, lease, deadline = review_window(session, self.id, self.token)
                step = session.get(AgentStep, step_id)
                if (not step or task.pending_step_id != step_id or step.job_id != job.id
                        or step.status != "waiting_user"):
                    raise InterruptedError("The requested review is no longer current")
                if step.approved is not None:
                    # Publish the approval and release the review gate atomically.
                    # A handoff must never depend on the next watcher tick.
                    task.pending_step_id = None
                    if job.status == "waiting_user" and not job.pause_requested:
                        job.status = "running"
                    commit_fence(session, lease, deadline)
                return step.approved, step.user_answer

        await database_call(request_review)
        while True:
            await self.gate.wait()
            approved, answer = await database_call(consume_review)
            if approved is not None:
                break
            await asyncio.sleep(0.25)
        if answer:
            if self.options.get("adaptive"):
                self.revision_requested = True
                raise PermissionError("New instructions require a revised objective")
            self.memory["answers"].append(answer)
        if not approved:
            raise ValueError("User declined the proposed action")
        if self.options.get("adaptive"):
            from .adaptive.observe import same_read
            if not same_read(observation, await controller.observe(structure="adaptive")):
                raise ValueError("The approved observation or destination changed")
            return True
        current = await controller.observe()
        if current["fingerprint"] != observation["fingerprint"]:
            raise ValueError("Page changed while awaiting review; replanning required")
        return True

    async def extract(self, decision, observation, step_id):
        from .excerpts import Selection
        from .research import evidence_scope

        selection = Selection(decision)
        selection.add(observation, step_id)
        name = getattr(self, "factual_destination", None)
        if name and not selection.resolved():
            raise ValueError("A named-source request requires a literal excerpt from its current observation")
        for item in reversed(self.memory["evidence"]):
            if selection.resolved():
                break
            selection.add(item, item["step_id"])
        if not selection.resolved():
            def historical_sources():
                with transaction() as session:
                    owned_job(session, self.id, self.token)
                    rows = session.execute(
                        select(AgentStep.id, AgentStep.observation).where(AgentStep.job_id == self.id, AgentStep.id != step_id)
                        .order_by(AgentStep.number.desc()).execution_options(yield_per=10)
                    )
                    for identifier, earlier in rows:
                        selection.add(earlier or {}, identifier)
                        if selection.resolved():
                            break
            await database_call(historical_sources)
        matches = selection.finish()
        known = {(row["url"], row["quote"], evidence_scope(row)): row for row in self.memory["evidence"]}
        additions, result = [], {}
        for match in matches:
            url, source_step_id, quote = match
            context = selection.metadata(match)
            if name:
                context = source_scope.selection_context(self.memory, name, observation, quote)
            scope = evidence_scope({"quote": quote, **context})
            existing = known.get((url, quote, scope))
            if not context:
                previous = [row for (link, text, _), row in known.items() if link == url and text == quote]
                if len(previous) > 1:
                    raise ValueError("Source excerpt is ambiguous across observed records")
                existing = next(iter(previous), existing)
            if existing:
                item = {**existing, "already_collected": True}
            else:
                binding = f"{url}\0{quote}" + (f"\0{scope}" if scope else "")
                digest = hashlib.sha256(binding.encode()).hexdigest()[:24]
                item = {"id": f"evidence-{digest}", "url": url, "quote": quote, "step_id": source_step_id, **context}
                if not context and step_id == source_step_id and url == observation.get("url"):
                    item["source_title"] = observation.get("title", "")
                known[url, quote, scope] = item
                additions.append(item)
            result.setdefault(item["id"], item)
        if len(self.memory["evidence"]) + len(additions) > settings().agent_max_evidence_records:
            raise ValueError("Evidence budget exhausted")
        self.memory["evidence"].extend(additions)
        if len(result) == 1:
            item = next(iter(result.values()))
            text = decision.text.strip()
            return {**item, **({"summary": text} if text != item["quote"] else {})}
        return {"passages": list(result.values()), "evidence_ids": list(result)}

    async def complete(self, decision, *, confirm_navigation=False):
        from . import landing
        from .planning import can_reconcile_read_denial, evaluate

        evidence = {e["id"]: e for e in self.memory["evidence"]}
        if not source_scope.supported(self.memory.get("planning", {}).get("specification", {}),
                                      self.memory, list(evidence.values())):
            raise ValueError("Required source has no matching observed evidence")
        if any(key not in evidence for claim in decision.claims for key in claim.evidence_ids):
            if getattr(self, "research_mode", False):
                from .partial_review import withhold_unbound
                withhold_unbound(self.memory, decision.claims, evidence)
            raise ValueError("Completion cites missing or unobserved evidence")
        artifact_context = await database_call(self.artifact_verification_context)
        structured = self.memory.get("structured_capture")
        enumeration = getattr(self, "enumeration_mode", False)
        if enumeration and not structured:
            raise ValueError("Listing requires captured records with evidence of category membership")
        if enumeration:
            qualification.require_current(self.objective, self.memory)
        research = getattr(self, "research_mode", False)
        criteria = self.research_criteria() if research else self.verification_criteria()
        objective_criteria = list(criteria)
        claim_checks = {}
        planning = self.memory.get("planning")
        if planning and any(
            node["status"] in {"failed", "blocked"}
            and not (node["status"] == "blocked" and research and evidence and can_reconcile_read_denial(planning, node))
            for node in planning["plan"]["subtasks"]
        ):
            raise ValueError("Required plan subtasks have not completed because a mandatory phase is blocked or failed")
        if research:
            from .research import repair_exact_citations, claim_verification_criteria

            repair_exact_citations(decision.claims, evidence)
            comparison = getattr(self, "comparison_mode", False)
            if comparison:
                subjects = comparison_entities(self.objective, planning["plan"]["intent"].get("entities", []))
                cells = comparison_coverage(evidence.values(), subjects, self.research_dimensions())
                missing = [f"{subject} / {dimension}" for subject, dimensions in cells.items()
                           for dimension, ids in dimensions.items() if not ids]
                if missing:
                    self.memory["verification_feedback"] = {
                        "problems": missing[:12],
                        "instruction": "Gather observed evidence for the missing comparison cells before completing.",
                    }
                    raise ValueError("Comparison evidence is missing for a requested subject and dimension")
            claim_checks = claim_verification_criteria(decision.claims, evidence, verify_excerpts=True)
            if getattr(self, "recommendation_mode", False):
                criteria.append("The answer identifies concrete named options and explains their evidenced suitability, limitations and trade-offs for the user's objective; category descriptions or introductory text alone are insufficient.")
            if comparison:
                from .research import evidence_subjects
                if not any(len({subject for identifier in claim.evidence_ids
                                for subject in evidence_subjects(evidence[identifier], subjects)}) >= 2
                           for claim in decision.claims):
                    raise ValueError("Comparison requires a comparative claim citing evidence for at least two requested subjects")
                criteria.append("The answer explains supported similarities, differences or trade-offs between "
                                + ", ".join(subjects) + ". Every relative conclusion must cite the compared subjects.")
            if comparison and all(
                any(" ".join(claim.text.split()) == " ".join(evidence[key]["quote"].split())
                    for key in claim.evidence_ids) for claim in decision.claims
            ):
                raise ValueError("Comparison requires a synthesized answer grounded in the observed excerpts")
            criteria = list(dict.fromkeys([*criteria, *claim_checks]))
        elif not enumeration:
            from .research import claim_verification_criteria

            claim_checks = claim_verification_criteria(decision.claims, evidence)
            criteria = list(dict.fromkeys([*criteria, *claim_checks]))
        attempt = action_key({"decision": "COMPLETE", "claims": sorted(
            ({"text": " ".join(claim.text.casefold().split()), "evidence_ids": sorted(set(claim.evidence_ids))}
             for claim in decision.claims),
            key=lambda claim: (claim["text"], claim["evidence_ids"]),
        )})
        completion = self.memory.get("failed_completion", {})
        if not enumeration and completion.get("evidence_ids") == sorted(evidence):
            attempts = completion.get("attempts", [])
            if attempt in attempts or len(attempts) >= 2:
                raise ValueError("Completion already failed with this evidence; gather new sources before retrying")
        capture_criterion = "The captured records come from a relevant source and their observed fields satisfy the requested entity and constraints."
        coverage_criterion = "The quoted count is the full relevant inventory and all requested records have been covered."
        if (not structured and not self.snapshot.get("extraction") and task_text_only(self.objective, self.options)
                and exhaustive_request(self.objective)):
            raise ValueError("Exhaustive inventory completion requires coverage from an observed collection")
        if structured:
            criteria = list(dict.fromkeys([*criteria, capture_criterion]))
            if structured["exhaustive"]:
                if structured["expected_count"] != len(structured["records"]):
                    raise ValueError("Exhaustive coverage of the relevant record group could not be verified")
                criteria = [*criteria, coverage_criterion]
            if structured.get("restrict_to_objective"):
                await self.classify_structured(structured)
            if enumeration and not qualification.has_current_match(self.memory, structured):
                # An unrelated group does not invalidate the whole source.
                self.reject_enumeration_source(structured, reject_url=False)
                await self.checkpoint(self.controller)
                raise ValueError("This source yielded no qualifying records. Explore a different observed source.")
        qualified = self.enumeration_records(structured) if enumeration else {}
        if len(criteria) > 60:
            raise ValueError("Too many verification checks; consolidate related claims without dropping required criteria")
        verification_payload = {
                "objective": self.objective,
                "success_criteria": criteria,
                "claims": [c.model_dump() for c in decision.claims],
                "evidence": (self.verification_evidence(evidence, decision.claims) if research else list(evidence.values())),
                "artifact": artifact_context,
                **({"instructions": "Check the original objective and each claim against its cited excerpts. "
                                    "Copy each supplied criterion exactly. For Claim criteria use only the IDs "
                                    "attached to that claim; mark unmet if they do not support the entire claim. "
                                    "For objective criteria, confirm that the claims together actually answer the requirement. "
                                    "For comparisons, reject unrelated subjects and check each requested dimension for each subject. "
                                    "Do not confuse supported individual claims with full objective coverage. "
                                    "If sources materially disagree about a required fact, report the disagreement "
                                    "and leave that criterion unverified unless the answer explicitly accounts for it."}
                   if research else {}),
                **({"instructions": "Verify each supplied candidate from its observed fields and classification evidence. "
                                    "A detail page may directly document a qualifying record. A request with no explicit count "
                                    "or exhaustive requirement can be answered with the qualifying records found. Assess the tool's "
                                    "own function and preserve any scope or category constraints in the original objective. "
                                    "For accumulated records, cite every capture evidence ID that supports the accepted records. "
                                    "Do not assume one source represents a complete or exhaustive catalog."}
                   if enumeration else {}),
                **({"captured_records": {
                    **structured, "records": qualified,
                } if enumeration else structured} if structured else {}),
        }
        interrupted_review = None
        if confirm_navigation:
            verification = await database_call(landing.confirm, self, decision)
            if not await landing.rendered(self.controller.page, self.memory["evidence"][0]):
                raise ValueError("The named landing heading is hidden or has changed")
        elif research and not structured:
            from .isolated_review import InterruptedReview

            try:
                verification = await self.verify_research(verification_payload, claim_checks)
            except InterruptedReview as exc:
                # Review surviving approvals and checkpoint withheld IDs before
                # restoring the original failure to the provider recovery path.
                verification = exc.verification
                interrupted_review = exc.error
        else:
            verification = await self.ask_model("verify", verification_payload, Verification)
        if enumeration:
            reviewed = verification_payload.get("captured_records")
            if (qualified != self.enumeration_records(structured) or not isinstance(reviewed, dict)
                    or reviewed.get("records") != qualified):
                raise ValueError("The verified listing changed during review")
        checks = verification.checks
        verification_ids = {row["id"] for row in verification_payload["evidence"]}
        from .research import verification_failures
        from .claim_review import review

        problems = verification_failures(verification, criteria, verification_ids, claim_checks)
        offered = list(qualified.values()) if enumeration else [
            row for row in (structured or {}).get("records", {}).values() if row.get("classification", "match") == "match"
        ]
        if enumeration:
            # Enumeration publishes only grounded records. Bind the verifier's
            # checks and the captured evidence, omitting any proposed prose.
            problems.extend(await review(self, [], verification, {}, evidence))
        else:
            problems.extend(await review(self, decision.claims, verification, claim_checks, evidence,
                                         subjects if research and comparison else ()))
        if research:
            from .answer_scope import approved_claims, research_gaps
            answer = approved_claims(decision.claims, checks, claim_checks)
            contract = {"objective": self.objective, "success_criteria": self.options.get("success_criteria", [])}
            gaps = research_gaps(contract, [c.model_dump() for c in checks], evidence.values(), answer, memory=self.memory)
            problems.extend("Missing evidence for requested topic: " + gap[:160] for gap in gaps)
            problems.extend("Insufficient subject coverage: " + check.criterion[:160]
                            for check in checks if check.criterion not in claim_checks
                            and not self.research_check_supported(check, verification_ids))
        elif not enumeration:
            from .answer_scope import approved_claims, question_gaps

            contract = {"objective": self.objective, "success_criteria": self.options.get("success_criteria", [])}
            gaps = question_gaps(contract, [c.model_dump() for c in checks], evidence.values(),
                                 approved_claims(decision.claims, checks, claim_checks),
                                 records=offered, memory=self.memory)
            problems.extend("Missing evidence for requested topic: " + gap for gap in gaps)
        valid = not problems
        if structured:
            proof_ids = {identifier for identifier in evidence if identifier.startswith("capture-")}
            valid = valid and all(
                proof_ids.intersection(c.evidence_ids) for c in checks if c.criterion in {capture_criterion, coverage_criterion}
            )
        if enumeration:
            capture_check = next((check for check in checks if check.criterion == capture_criterion), None)
            required_proofs = {f"capture-{row['step_id']}" for row in qualified.values()}
            if not capture_check or not required_proofs <= set(capture_check.evidence_ids):
                problems.append("Not every qualifying record has a cited capture source")
                valid = False
        from .outcomes import backed_by_capture, quantity_request, quantity_verdict
        from .deliverables import missing_outputs
        dataset = (await database_call(self.dataset_review, True) if self.snapshot.get("extraction") else None)
        gaps = missing_outputs(
            self.objective, self.options.get("success_criteria", ()),
            {"structured_records": offered, "evidence": list(evidence.values()), "verification": verification.model_dump()},
            self.memory, policy=getattr(self, "policy", None), dataset=dataset,
        )
        quantity = quantity_request(self.objective, objective_criteria)
        retainable = True
        if quantity and quantity.get("unit") == "claims":
            from .answer_scope import approved_claims, fact_verdict

            review_count = fact_verdict(
                quantity, self.objective, objective_criteria,
                answer if research else approved_claims(decision.claims, checks, claim_checks),
                evidence.values(), {k for check in checks if check.met for k in check.evidence_ids},
            )
            self.memory["quantity_review"] = review_count
            if review_count["missing"]:
                problems.append(f"Observed {review_count['verified_count']} distinct cited statements. "
                                f"Missing checks: {', '.join(review_count['missing'])}")
                valid = False
        elif quantity:
            # Counts are independently computed from observed identities. Do
            # not give the verifier an opportunity to rewrite the target.
            accepted = {key for check in checks if check.met and check.criterion == capture_criterion
                        for key in check.evidence_ids}
            dataset_size = dataset.count if dataset is not None else None
            bindings = self.memory.get("capture_receipts", {})
            review_count = quantity_verdict(quantity, records=offered, observations=list(evidence.values()), bindings=bindings,
                                            supported=accepted, dataset_size=dataset_size)
            self.memory["quantity_review"] = review_count
            if review_count["missing"]:
                verified_count = review_count["verified_count"]
                problems.append(f"Observed {verified_count} distinct qualifying records. "
                                f"Required minimum {quantity['minimum']}. "
                                f"Missing checks: {', '.join(review_count['missing'])}")
                retainable = not set(review_count["missing"]) - {"record_count", "source_binding"}
                valid = False
        if gaps:
            valid = False
            problems.append("Requested outputs are missing or unsupported: " + ", ".join(gaps))
            if "source_authorization" in gaps or "excluded_fields" in gaps:
                retainable = False
            if enumeration or dataset:
                count = dataset.count if dataset else len(offered)
                review_count = self.memory.get("quantity_review", {}) if quantity else {}
                supported_count = review_count.get("verified_count", count) if retainable else 0
                self.memory["quantity_review"] = {
                    **review_count, "verified_count": supported_count,
                    "outcome": "verified_partial" if supported_count else "insufficient_evidence",
                    "missing": list(dict.fromkeys([*review_count.get("missing", ()), *gaps])),
                }
        if not valid:
            verification.complete = False
            if not research and not enumeration:
                prior = completion.get("attempts", []) if completion.get("evidence_ids") == sorted(evidence) else []
                self.memory["failed_completion"] = {"evidence_ids": sorted(evidence), "attempts": [*prior, attempt][-2:]}
                self.memory["verification_feedback"] = {"problems": problems[:12]}
            if research:
                from .research import citation_candidates

                self.keep_research_partial(verification, objective_criteria, verification_ids, claim_checks)
                partial = self.memory.get("research_partial") or {}
                if (planning and not partial.get("claims")
                        and not partial.get("verification", {}).get("supported_criteria")):
                    from .planning import reopen_research
                    reopen_research(planning, self.memory["evidence"])
                previous_attempts = completion.get("attempts", []) if completion.get("evidence_ids") == sorted(evidence) else []
                self.memory["failed_completion"] = {"evidence_ids": sorted(evidence), "attempts": [*previous_attempts, attempt][-12:]}
                self.memory["verification_feedback"] = {
                    "problems": problems[:12],
                    "claims": citation_candidates(decision.claims, evidence),
                    "instruction": "Repair citations using actual source excerpts or gather missing authorized evidence. "
                                   "Do not repeat an unchanged completion or weaken the objective.",
                }
                await self.checkpoint(self.controller)
                if interrupted_review is not None:
                    raise interrupted_review
            if enumeration:
                if (retainable and capture_check and capture_check.met and capture_check.evidence_ids
                        and set(capture_check.evidence_ids) <= verification_ids):
                    cited = set(capture_check.evidence_ids)
                    verified_records = [row for row in qualified.values() if f"capture-{row['step_id']}" in cited
                                        and backed_by_capture(row, evidence[f"capture-{row['step_id']}"],
                                                              self.memory["capture_receipts"])]
                    if verified_records:
                        old = self.memory.get("research_partial", {})
                        merged = qualification.merge_qualified_records(
                            old.get("structured_records", []), verified_records,
                            self.memory["enumeration_review"]["withheld"],
                        )
                        retained = {f"capture-{row['step_id']}" for row in merged.values()}
                        self.memory["research_partial"] = {
                            "partial": True, "claims": [], "structured_records": list(merged.values()),
                            "evidence": [row for key, row in evidence.items() if key in retained],
                            "verification": {"complete": False, "explanation": "These records qualified. The listing was not fully verified.",
                                             "missing_criteria": [criterion for criterion in criteria if criterion != capture_criterion]},
                        }
                self.memory["verification_feedback"] = {
                    "problems": problems[:12],
                    "instruction": "Continue discovery using a different observed record group or authorized source. "
                                   "Previously verified records are retained; do not recapture the rejected group.",
                }
                self.reject_enumeration_source(structured, reject_url=False)
                await self.checkpoint(self.controller)
            raise ValueError("Goal verification incomplete: " + (
                "; ".join(problems)[:380] if problems else "Required structured evidence was not verified"
            ))
        self.memory.pop("verification_feedback", None)
        if claim_checks:
            # Publish only citations independently confirmed for each paraphrase.
            by_criterion = {check.criterion: check for check in checks}
            for index, claim in enumerate(decision.claims, 1):
                criterion = f"Claim {index}: {claim.text}"
                if criterion in claim_checks:
                    claim.evidence_ids = list(dict.fromkeys(by_criterion[criterion].evidence_ids))
        supported_ids = {identifier for check in checks for identifier in check.evidence_ids}
        for identifier in supported_ids:
            if identifier in evidence:
                evidence[identifier]["verification_status"] = "verified"
        checkpoint_evidence = ([row for row in evidence.values() if row["id"] in supported_ids]
                               if research else self.memory["evidence"])
        if planning:
            if planning["specification"]["output_format"] in {"csv", "json"}:
                def validate_artifact():
                    with transaction() as session:
                        from ..db import DatasetExport
                        from ..extraction.exporter import intact

                        artifact = session.get(DatasetExport, self.id)
                        if (
                            not artifact
                            or not artifact.filename
                            or artifact.rows < 1
                            or artifact.format != planning["specification"]["output_format"]
                            or artifact.expires_at <= time.time()
                            or not intact(artifact)
                        ):
                            raise ValueError("Requested export has not been produced and verified")

                await database_call(validate_artifact)
            evaluate(
                planning,
                {"url": self.controller.page.url},
                checkpoint_evidence,
                dataset_count=await database_call(self.dataset_count),
                artifact=bool(self.memory.get("export_artifact")),
                verified=True,
                verified_criteria={c.criterion: c.evidence_ids for c in checks if c.met},
                source_verified=True if enumeration else None,
                collection_complete=True if enumeration else None,
            )
            if any(n["status"] != "completed" for n in planning["plan"]["subtasks"]):
                raise ValueError("Required plan subtasks have not completed")
        result = {
            "claims": [c.model_dump() for c in decision.claims],
            "evidence": list(evidence.values()),
            "verification": verification.model_dump(),
            "model": settings().ai_model,
            "models_used": sorted(self.model.models_used),
            "planning": self.memory.get("planning"),
            "artifact": self.memory.get("export_artifact"),
        }
        if research:
            result["claims"] = [claim.model_dump() for claim in decision.claims if set(claim.evidence_ids) <= supported_ids]
            if getattr(self, "comparison_mode", False):
                result["evidence"] = [row for row in evidence.values() if row["id"] in supported_ids]
            if not result["claims"] and not enumeration:
                raise ValueError("Research completion requires independently reviewed claims")
        if structured:
            result["structured_records"] = offered
        if enumeration:
            result["claims"] = []
        # Publication belongs to worker finalization, after the final checkpoint
        # and browser cleanup succeed. Verification alone is not completion.
        return result

    async def classify_structured(self, capture):
        from .classification import AssessmentBatch, validate_assessments

        cfg = settings()
        enumeration = getattr(self, "enumeration_mode", False)
        if enumeration:
            qualification.require_current(self.objective, self.memory)
        pending = [row for row in capture["records"].values() if not row.get("classification")]
        size = min(40, cfg.agent_classification_batch_rows, max(1, (cfg.ai_max_request_chars - 3500) // 3000))
        for offset in range(0, len(pending), size):
            count = (self.memory.get("enumeration_classification_calls", 0)
                     if getattr(self, "enumeration_mode", False) else capture.get("classification_calls", 0))
            if count >= cfg.agent_classification_max_calls:
                raise ValueError("Structured classification reached its configured call budget")
            rows = pending[offset:offset + size]
            payload = classification_request(self.objective, rows)
            capture["classification_calls"] = capture.get("classification_calls", 0) + 1
            if getattr(self, "enumeration_mode", False):
                self.memory["enumeration_classification_calls"] = count + 1
            result = await self.ask_model("classify", payload, AssessmentBatch, wait_for_provider=False)
            if enumeration:
                qualification.require_current(self.objective, self.memory)
            validate_assessments(payload, result)
            for assessment in result.records:
                row = rows[assessment.id - 1]
                row["classification"] = assessment.classification
                if assessment.evidence:
                    quote = payload["records"][assessment.id - 1]["excerpts"][assessment.evidence - 1]
                    if (getattr(self, "enumeration_mode", False) and assessment.classification == "match"
                            and len(set(words(quote)) - set(words(row["identity"]))) < 3):
                        row["classification"] = "unknown"
                    else:
                        row["classification_evidence"] = quote
            if enumeration:
                # Persist adverse votes before a later batch can be interrupted.
                qualification.refresh(self.objective, self.memory, cfg)
            await self.checkpoint(self.controller)
        if ((not getattr(self, "enumeration_mode", False) or capture["exhaustive"])
                and any(row["classification"] == "unknown" for row in capture["records"].values())):
            raise ValueError("Some records could not be classified against the requested entity")

    def capture_records(self, decision, observation, controller, step_id):
        if not usable_document(observation.get("http_status")):
            raise ValueError("A failed response or partial document cannot establish a qualifying collection")
        capture = decision.capture
        from .deliverables import requested_outputs, restrict_capture
        outputs = requested_outputs(self.objective, self.options.get("success_criteria", ()))
        exhaustive = outputs.exhaustive
        if getattr(self, "enumeration_mode", False):
            qualification.require_current(self.objective, self.memory)
            if any(proof.get("id") == f"capture-{step_id}" for proof in self.memory["evidence"]):
                raise ValueError("This capture step already has an observed source")
            capture = capture.model_copy(update={"exhaustive": exhaustive, "total_quote": capture.total_quote if exhaustive else None})
        group = controller.observer.structural_groups.get(capture.group)
        if group is None or not any(summary["id"] == capture.group for summary in observation.get("record_groups", [])):
            raise ValueError("The selected record group was not offered in this observation")
        if getattr(self, "enumeration_mode", False):
            from .structure import rejected_group

            if rejected_group(observation["url"], group, self.memory.get("rejected_collection_scopes", [])):
                raise ValueError("This observed collection was rejected. Choose a different source or record group.")
        if len(self.memory["evidence"]) >= settings().agent_max_evidence_records:
            raise ValueError("Evidence budget exhausted")
        self.policy.check(observation["url"])
        cfg = settings()
        group, capture = restrict_capture(outputs, group, capture)
        state = add_capture(
            self.memory.get("structured_capture", {}), group, capture, observation, step_id,
            max_rows=cfg.agent_collection_max_rows, max_bytes=cfg.agent_collection_max_bytes,
            exhaustive=exhaustive,
            enumeration=getattr(self, "enumeration_mode", False),
        )
        record_evidence = {
            "id": f"capture-{step_id}", "url": observation["url"], "step_id": step_id,
            "quote": "\n".join((group["label"], *group["context"], *(
                " | ".join(segment["value"] for segment in row["segments"]) for row in group["records"]
            )))[:4000],
        }
        self.memory["structured_capture"] = state
        self.memory["planning"]["route"] = "structured_discovery"
        self.memory["evidence"].append(record_evidence)
        from .outcomes import bind_capture
        bind_capture(self.memory, record_evidence, state["records"].values())
        if getattr(self, "enumeration_mode", False):
            qualification.refresh(self.objective, self.memory, cfg)
        return {"records": len(state["records"]), "expected_count": state["expected_count"], **record_evidence}

    async def restore_tabs(self, controller):
        from ..public_urls import sensitive_url

        previous_tabs = [
            {**tab, "history": [url for url in tab.get("history") or [] if not sensitive_url(url)]}
            for tab in self.memory.get("tabs", []) if not sensitive_url(tab["url"])
        ]
        if previous_tabs:
            first = previous_tabs[0]
            await controller.navigate(first["url"])
            controller.tabs["t1"]["purpose"] = first["purpose"]
            controller.tabs["t1"]["history"] = first.get("history") or [first["url"]]
            restored = {first["tab_id"]: "t1"}
            for tab in previous_tabs[1 : settings().agent_max_tabs]:
                d = Decision(
                    observation="Restore durable URL",
                    decision="OPEN_TAB",
                    url=tab["url"],
                    reason=tab["purpose"],
                    confidence=1,
                    expected_result="Restore tab",
                )
                await controller.act(d, self.options)
                controller.tabs[controller.active]["history"] = tab.get("history") or [tab["url"]]
                restored[tab["tab_id"]] = controller.active
            active = restored.get(self.memory.get("active_tab"), "t1")
            await controller.act(Decision(
                observation="Restore durable active tab", decision="SWITCH_TAB", tab_id=active,
                reason="Resume the previously active tab", confidence=1, expected_result="Restore tab focus",
            ), self.options)
        else:
            await controller.navigate(self.snapshot["base_url"])

    async def execution_route(self):
        cached = self.memory.get("execution_route")
        has_dataset = bool(self.snapshot.get("extraction"))
        route = select_route(self.objective, self.options, has_dataset)
        if self.options.get("adaptive"):
            if cached and cached != asdict(route):
                raise ValueError("A saved strategy cannot replace the bound evaluator")
            self.memory["execution_route"] = asdict(route)
            return route
        if cached and not (cached["name"] == "general" and route.name in {"informational", "research"}):
            return ExecutionRoute(**cached)
        if (not route.entity and route.name in {"general", "research"} and not has_dataset
                and task_text_only(self.objective, self.options) and exhaustive_request(self.objective)
                and settings().ai_provider != "disabled"):
            try:
                assessment = await self.ask_model("route", {
                    "objective": self.objective,
                    "instructions": "Identify a simple exhaustive inventory request. Copy the exact literal phrase "
                                    "naming the entity, without modifiers for additional operations or constraints. "
                                    "Return false for requests involving comparison, actions, filters, sorting, or multiple goals.",
                }, RouteAssessment, wait_for_provider=False)
                entity = assessed_entity(self.objective, assessment)
                if entity:
                    route = inventory_route(entity)
            except (ModelError, ModelBudgetExceeded):
                pass
        elif (route.name == "general" and not has_dataset and task_text_only(self.objective, self.options)
              and ambiguous_subject(self.objective) and settings().ai_provider != "disabled"):
            try:
                assessment = await self.ask_model("route", {
                    "objective": self.objective,
                    "instructions": "Identify whether this brief objective is a lookup about a subject. "
                                    "Copy the entire subject phrase verbatim. If it requests an operation or "
                                    "cannot reasonably be understood as an informational lookup, return false.",
                }, InformationalAssessment, wait_for_provider=False)
                if assessment.informational and assessment.subject.casefold().strip() == self.objective.casefold().strip():
                    route = ExecutionRoute("informational", "Find a relevant authorized source and answer with verified passages.")
            except (ModelError, ModelBudgetExceeded):
                pass
        self.memory["execution_route"] = asdict(route)
        return route

    async def finish_directory(self, directory, controller, observation, step_id, number, terminal):
        from .planning import evaluate

        with controller.engine.phase("verification"):
            if directory.state.get("source_relevance"):
                await self.classify_directory(directory, controller)
            if directory.state.get("terminal"):
                terminal = directory.blocker() or ""
            result = directory_result(directory.state, terminal or None)
            complete = result["verification"]["complete"]
            explanation = result["verification"]["explanation"]
            if complete:
                from .deliverables import missing_outputs
                gaps = missing_outputs(self.objective, self.options.get("success_criteria", ()), result, self.memory)
                if gaps:
                    complete = False
                    explanation = "Missing requested outputs: " + ", ".join(gaps)
                    result["verification"].update(complete=False, explanation=explanation)
                    result["partial"] = True
            preview = observation["screenshot_path"]
            preview_time = min(2, self.deadline - time.time() - 1)
            if not preview and preview_time > 0 and controller.page.url == observation["url"]:
                try:
                    async with asyncio.timeout(preview_time):
                        preview = await self.screenshot(controller.page)
                except (BrowserError, OSError, TimeoutError):
                    pass
            plan = self.memory["planning"]
            evaluate(plan, observation, result["evidence"], verified=complete,
                     source_verified=result["verification"]["dimensions"]["source_relevance"],
                     collection_complete=result["verification"]["dimensions"]["directory_coverage"]
                     and result["verification"]["dimensions"]["extraction_complete"])
            if complete and any(node["status"] != "completed" for node in plan["plan"]["subtasks"]):
                complete = False
                explanation = "Required plan subtasks have not completed"
                result["verification"].update(complete=False, explanation=explanation)
                result["partial"] = True
            if not complete:
                for node in plan["plan"]["subtasks"]:
                    if node["kind"] == "verify":
                        node.update(status="blocked", outcome=explanation)
                plan["active_subtask"] = None
            plan["last_observation"] = {
                "url": observation["url"], "fingerprint": observation["fingerprint"],
                "step": number, "active_subtask": plan["active_subtask"],
            }
            if complete:
                from .claim_review import completion_digest
                self.memory["completion_digest"] = completion_digest(result)
            await self.checkpoint(controller)

        decision = {
            "decision": "VERIFY_COLLECTION", "reason": explanation,
            "observation": "Requested record type, directory coverage and classified evidence",
            "expected_result": "Verified coverage and supporting sources for the requested inventory",
        }
        def persist_verification():
            with transaction() as session:
                owned_job(session, self.id, self.token)
                step = session.get(AgentStep, step_id)
                step.status = "succeeded" if complete else "failed"
                step.decision = decision
                step.outcome = {
                    "directory": {key: value for key, value in result["directory"].items() if key != "records"},
                    "verification": result["verification"], "error": None if complete else explanation,
                    "trace": controller.engine.trace.copy(),
                }
                if preview and not step.observation.get("screenshot_path"):
                    step.observation = {**step.observation, "screenshot_path": preview}
                    emit(session, self.id, "agent_preview_captured", "Last browser capture saved",
                         step_id=step_id, url=observation["url"], screenshot_path=preview)
                emit(session, self.id, "agent_verification", explanation, step_id=step_id,
                     complete=complete, dimensions=result["verification"]["dimensions"])
        await database_call(persist_verification)
        if not complete:
            raise RuntimeError(explanation)
        self.verified_result = result

    async def classify_directory(self, directory, controller):
        from .classification import AssessmentBatch, apply_assessments, assessment_payload, classification_groups

        config = settings()
        state = directory.state
        if config.ai_provider == "disabled" or not config.agent_classification_max_calls:
            return
        store = directory.save_classification

        async def assess(groups, expanded):
            rows = [group[0] for group in groups]
            payload = assessment_payload(directory.entity, rows, expanded=expanded)
            client = ModelClient()
            client.on_provider_event = self.model.on_provider_event
            client.active_provider_index = self.model.active_provider_index
            client.fallback_active = self.model.fallback_active
            result = await self.ask_model("classify", payload, AssessmentBatch, wait_for_provider=False, client=client)
            grounded = [dict(row) for row in rows]
            apply_assessments(grounded, payload, result)
            return grounded, client

        for expanded in (False, True):
            candidates = []
            for group in classification_groups(state["records"].values()):
                cached = next((row for row in group if row["classification"] != "unknown"), None)
                unresolved = [row for row in group if row["classification"] == "unknown"]
                if cached:
                    for row in unresolved:
                        store(row, cached)
                elif unresolved:
                    candidates.append(unresolved)
            batch_size = min(
                config.agent_classification_batch_rows,
                max(1, (config.ai_max_request_chars - 3000) // (1500 if expanded else 950)),
                max(1, (config.ai_max_output_tokens - 96) // 75),
            )
            batches = [candidates[offset:offset + batch_size] for offset in range(0, len(candidates), batch_size)]
            concurrency = config.agent_classification_concurrency
            for offset in range(0, len(batches), concurrency):
                remaining = config.agent_classification_max_calls - state.get("classification_calls", 0)
                if remaining <= 0 or self.deadline - time.time() <= 8:
                    return
                wave = batches[offset:offset + min(concurrency, remaining)]
                state["classification_calls"] = state.get("classification_calls", 0) + len(wave)
                answers = await asyncio.gather(*(assess(batch, expanded) for batch in wave), return_exceptions=True)
                usable = False
                for batch, answer in zip(wave, answers, strict=True):
                    if isinstance(answer, (ModelError, ModelBudgetExceeded)):
                        continue
                    if isinstance(answer, BaseException):
                        raise answer
                    usable = True
                    grounded, client = answer
                    self.model.models_used.update(client.models_used)
                    self.model.active_provider_index = client.active_provider_index
                    self.model.fallback_active = client.fallback_active
                    for group, verdict in zip(batch, grounded, strict=True):
                        if verdict["classification"] != "unknown":
                            for row in group:
                                store(row, verdict)
                await self.checkpoint(controller)
                if not usable:
                    return

    async def execute_page(self, page, context):
        try:
            await self.execute_steps(page, context)
        except ModelAccountingError:
            # The local ledger outcome is unknown. No further generation,
            # including partial-result verification, is safe in this attempt.
            raise
        except (RuntimeError, ValueError) as exc:
            # Never publish a partial answer from a tentative observation or
            # overwrite an action whose commit was not acknowledged.
            if getattr(self, "_pending_observation", False):
                raise
            recent = self.memory.get("recent_actions", [])
            if (getattr(self, "research_mode", False) and self.memory["evidence"]
                    and not self.memory.get("research_partial") and not isinstance(exc, BrowserCrashed)
                    and not (recent and recent[-1]["action"] == "COMPLETE")
                    and "may have modified external state" not in str(exc)):
                # Do not spend another model request after a terminal model or
                # budget failure. Literal excerpts remain explicitly unverified.
                # A revoked or rejected single-field proposal has no smaller
                # claim to verify. Keep only the observed source excerpts.
                # A rejected answer has already had a criterion-by-criterion
                # review. Never resubmit the same material without its claims
                # to obtain a weaker verdict.
                reviewed = self.memory.get("failed_completion", {}).get("evidence_ids")
                if (reviewed != sorted(row["id"] for row in self.memory["evidence"])
                        and not getattr(self, "reviewed_field", None)
                        and not isinstance(exc, (ModelError, ModelBudgetExceeded)) and self.deadline - time.time() > 8):
                    await self.verify_research_partial()
                if not self.memory.get("research_partial"):
                    from .progress import source_partial
                    evidence = self.verification_evidence({row["id"]: row for row in self.memory["evidence"]})
                    self.memory["research_partial"] = source_partial(evidence, self.research_criteria())
                    await self.checkpoint(self.controller)
            raise

    async def execute_steps(self, page, context):
        controller = Controller(self, context, page, self.memory)
        self.controller = controller
        await context.unroute("**/*")
        await context.route("**/*", controller.route)
        route = await self.execution_route()
        research = route.name in {"comparison", "research", "informational"} and not route.entity and not self.snapshot.get("extraction")
        self.research_mode = research
        # A model-assisted route may become informational after initialization.
        # Tighten and commit before any browser/model execution for that route.
        await database_call(self.persist_resolved_budget, route)
        envelope = self.memory["adaptive_budget"]
        if envelope["max_model_calls"] is None:
            await self.execute_routed_steps(controller, route, research)
            return
        timeout = asyncio.timeout(max(0, self.deadline - time.time()))
        try:
            async with timeout:
                await self.execute_routed_steps(controller, route, research)
        except TimeoutError:
            if not timeout.expired():
                raise
            raise ModelDeadlineExceeded("Adaptive research deadline exhausted") from None

    def persist_resolved_budget(self, route):
        with transaction() as session:
            job = owned_job(session, self.id, self.token, write=True)
            task = session.get(AgentTask, self.id)
            envelope = adaptive_budget(
                self.objective, route, {**task.options, "mode": self.mode},
                started_at=job.started_at, duration=self.cfg["max_duration_seconds"],
                previous=task.memory.get("adaptive_budget"),
            )
            if self.options.get("adaptive"):
                from .adaptive.limits import anchor
                anchor(job, task, envelope)
            task.memory = {**task.memory, "adaptive_budget": envelope, "execution_route": asdict(route)}
        self.memory["adaptive_budget"] = envelope
        self.deadline = envelope["deadline"]
        self.options["max_tokens"] = envelope["max_tokens"]
        self.options["max_steps"] = envelope["max_steps"]

    async def execute_routed_steps(self, controller, route, research):
        from . import landing, reports
        from .report_contract import compile_report

        target_page = landing.request(self.objective, self.options) if route.name == "navigation" else None

        adaptive = self.options.get("adaptive") is True
        if adaptive != (route.name == "adaptive"):
            raise ValueError("The saved strategy conflicts with the submitted task")
        report = None if adaptive else compile_report(self.objective, self.options, bool(self.snapshot.get("extraction")))
        if bool(report) != (route.name == "report"):
            raise RuntimeError("The saved report strategy differs from the original task")
        if report and self.memory.get("report_capture"):
            await database_call(reports.reconcile, self)
            reports.retain(report, self.memory)
        self.informational_mode = route.name == "informational"
        self.title_lookup_mode = self.informational_mode and title_lookup(self.objective)
        question = (self.informational_mode and self.mode == "autonomous" and not self.options["allow_form_input"]
                    and task_text_only(self.objective, self.options) and factual_question(self.objective))
        self.factual_lookup = bool(question)
        self.factual_destination = (source_scope.required_source(self.objective, self.options["success_criteria"])
                                    if self.informational_mode else None)
        self.comparison_mode = route.name == "comparison"
        self.recommendation_mode = research and requested_operation(self.objective) == "recommendation"
        enumeration = route.name == "enumeration"
        self.enumeration_mode = enumeration
        general_discovery = (route.name == "general" and self.mode == "autonomous"
                             and not self.options["allow_form_input"] and not self.snapshot.get("extraction"))
        def read_start():
            with transaction() as session:
                return session.scalar(
                    select(func.coalesce(func.max(AgentStep.number), 0)).where(AgentStep.job_id == self.id)
                )

        start = await database_call(read_start)
        if adaptive:
            from .adaptive.inventory import open_inventory
            from .adaptive.limits import checked_call
            if start >= self.options["max_steps"]:
                raise RuntimeError("Agent step budget exhausted before restoring an observation")
            inventory = await checked_call(self, open_inventory, self)
            self.memory["directory"] = inventory.state
            self.memory["reasoning"] = inventory.work.summary()
            self.read_ticket = inventory.ticket
            await controller.navigate(inventory.resume_url)
        else:
            await self.restore_tabs(controller)
        observe_options = {**({"research": True} if research else {})}
        cfg = settings()
        directory = DirectoryCollection(route.entity, self.memory.setdefault("directory", {}),
                                        max_rows=cfg.agent_collection_max_rows, max_bytes=cfg.agent_collection_max_bytes) if route.entity else None
        collection_mode = route.entity
        use_structure = not adaptive and not self.snapshot.get("extraction") and cfg.ai_provider != "disabled" and not self.informational_mode
        structure_options = {"structure": "enumeration" if enumeration else True} if use_structure else {}
        if report:
            structure_options = {"structure": "report"}
        if adaptive:
            structure_options = {"structure": "adaptive"}
        stagnant, last_fingerprint, consecutive_failures = 0, None, 0
        next_observation = None
        for number in range(start + 1, self.options["max_steps"] + 1):
            await self.gate.wait()
            controller.engine.trace = []
            controller.engine.dispatch_started = False
            controller.effect_step = controller.effect_key = controller.effect_operation = None
            controller.write_blocked = False
            use_directory = directory is not None and not self.memory.get("structured_capture")
            with controller.engine.phase("inspection"):
                observation = next_observation
                reused_observation = observation is not None
                next_observation = None
                if observation is None:
                    observation = (await controller.observe(directory=collection_mode) if use_directory else
                                   await controller.observe(**observe_options, **structure_options))
            await self.prepare_plan(observation, deterministic=adaptive or bool(report) or enumeration or directory is not None or (
                research and (bool(observation.get("research_chunks")) or len(comparison_entities(self.objective)) >= 2)
            ))
            permissions = self.memory["planning"]["specification"]["permissions"]
            read_search = bool(permissions.get("read_search"))
            auto_search = read_search and not self.factual_destination and (
                not self.factual_lookup or usable_document(observation.get("http_status"))
            )
            approved_posts = permissions.get("approved_post_search", []) if read_search else []
            if research and not reused_observation:
                self.rank_research(observation)
            if observation["url"] not in self.memory["visited_urls"]:
                self.memory["visited_urls"].append(observation["url"])
            if enumeration or use_directory:
                visited = self.memory.setdefault("research_destinations", {})
                visited[destination_key(observation["url"])] = (
                    len(self.memory["evidence"]) + (len(directory.state["records"]) if use_directory else 0)
                )
                if len(visited) > 100:
                    visited.pop(next(iter(visited)))
            if research or enumeration or use_directory or general_discovery:
                self.remember_discovery(observation)
            if report:
                report_groups = reports.observe(report, observation, controller.observer)
            if adaptive:
                observation.update(captured_at=int(time.time()), evaluator_digest=inventory.digest)
            def record_observation():
                with transaction() as session:
                    job = owned_job(session, self.id, self.token, write=True)
                    job.execution_state = {**job.execution_state, "observed_steps": number}
                    # A bound snapshot uses the assigned step ID. Never alias the
                    # mutable worker dictionary as the flushed column's old value.
                    step = AgentStep(job_id=self.id, number=number, observation={} if adaptive else observation)
                    session.add(step)
                    session.flush()
                    step_id = step.id
                    if adaptive:
                        from ..db import PageVisit
                        from .adaptive.inventory import bind_step, check_visit
                        if type(observation.get("visit_id")) is not int:
                            raise ValueError("Unconfirmed document response")
                        visit = session.get(PageVisit, observation["visit_id"])
                        step.observation = bind_step(step.id, self.id, observation, visit=visit)
                        check_visit(step, visit, time.time())
                        observation.update(step.observation)
                    emit(
                        session,
                        self.id,
                        "agent_observed",
                        "Page observed",
                        step_id=step_id,
                        url=observation["url"],
                        screenshot_path=observation["screenshot_path"],
                    )
                    remaining_pages = self.cfg["max_pages"] - job.pages_visited
                    prior = None
                    if adaptive and self.options.get("adaptive_learning"):
                        from .adaptive.priority import previous
                        prior = previous(job, self)
                return step_id, remaining_pages, prior

            step_id, remaining_pages, prior = await database_call(record_observation)
            inventory_read = None
            if adaptive:
                await asyncio.to_thread(inventory.record, step_id, observation)
                self.memory["directory"] = inventory.state
                self.memory["reasoning"] = inventory.work.summary()
                from .adaptive.advice import order
                from .adaptive.limits import can_research
                from .adaptive.priority import priority, permitted_choice

                capacity = min(self.options["max_steps"] - number, remaining_pages)
                try:
                    lead = await priority(self, inventory, number, capacity, prior)
                    await self.checkpoint(controller)
                finally:
                    self.pending_priority = None
                inventory_read = permitted_choice(self, inventory, lead)
                if inventory_read is None and capacity > 0 and can_research(self):
                    inventory_read = await order(self, inventory, number, capacity)
                    if not can_research(self):
                        inventory_read = None
                if inventory_read is None:
                    from .adaptive.delivery import propose
                    await database_call(propose, self, observation, step_id)
                    return
            requested_read = None
            if (self.factual_destination and self.mode == "autonomous" and not self.options["allow_form_input"]
                    and not self.memory.get("source_anchor", {}).get("identity") and len(self.memory["visited_urls"]) == 1):
                requested_read = requested_link(
                    observation, self.factual_destination, self.policy, self.discovery_exclusions(observation),
                )
                if requested_read and not source_scope.expect_link(self.memory, requested_read.url):
                    requested_read = None
            if research and not reused_observation:
                before_capture = len(self.memory["evidence"])
                await self.save_research_observation(observation, step_id, controller)
                if len(self.memory["evidence"]) > before_capture:
                    consecutive_failures = 0
            if (self.factual_destination and self.memory["evidence"] and not source_scope.supported(
                    self.memory["planning"]["specification"], self.memory, self.memory["evidence"])):
                raise RuntimeError("Earlier excerpts no longer establish the requested source's current answer")
            from ..cognition.strategy import decide_strategy, remember_strategy

            issue = (read_issue(self.memory, observation, number, self.options["max_steps"] - number + 1)
                     if self.factual_lookup else None)
            alternative_read = self.discovery_alternative(observation) if issue else None
            if not alternative_read and issue != "required_source_unavailable":
                issue = None
            strategy = decide_strategy(self.memory, observation, research=research, step=number,
                                       maximum=self.options["max_steps"], history_items=len(self.hints),
                                       read_failure=issue)
            if (research and self.informational_mode and self.mode == "autonomous" and not self.factual_destination
                    and not self.options["allow_form_input"] and not issue and strategy.remaining_steps > 1
                    and strategy.method in {"synthesize", "discover", "alternative_source"}
                    and strategy.stagnant < 4 and len(self.memory["evidence"]) < settings().agent_max_evidence_records):
                from .research_focus import focused_read

                alternative_read = focused_read(self.memory, observation, self.policy,
                                                 self.discovery_exclusions(observation))
                if alternative_read:
                    strategy = replace(strategy, method="alternative_source",
                                       reason="Inspect an observed source for missing or disputed support",
                                       alternatives=("synthesize", "partial"))
            remember_strategy(self.memory["planning"], strategy)
            if strategy.method == "stop":
                await self.checkpoint(controller)
                if issue:
                    raise RuntimeError(strategy.reason)
                raise RuntimeError("Research stopped after repeated actions without new evidence or objective progress")
            decision = inventory_read
            destination = None
            checked_destination = None
            decision_origin = "attributed_read" if adaptive else "deterministic"
            reviewed_mapping = None
            reviewed_refresh = None
            document_generation = getattr(getattr(controller, "observer", None), "generation", None)
            self.reviewed_field = None
            deterministic = adaptive
            opener_key = None
            reassessing_blocker = False
            scoped_search = False
            semantic_key = None
            prevented = False
            rejected_source = False
            before_observation = None
            len_before = len(self.memory["evidence"])
            try:
                with controller.engine.phase("decision"):
                    reads = ReadProposals(
                        objective=self.objective, policy=self.policy, title_lookup=self.title_lookup_mode,
                        read_search=read_search, auto_search=auto_search, approved_posts=approved_posts,
                        attempts=self.memory.get("search_attempts", ()), openers=self.memory.get("search_openers", ()),
                        restrictions=frozenset(self.memory.get("policy_restrictions", ())),
                        alternative=self.discovery_alternative,
                    )
                    terminal = None
                    if target_page and number > 1:
                        proposal = await database_call(landing.next_step, self, target_page, observation, step_id)
                        if proposal:
                            proof, decision = proposal
                            self.memory["evidence"].append(proof)
                            decision_origin = "landing_confirmation"
                    if report:
                        decision = reports.propose(self, report, observation, report_groups)
                        deterministic = True
                    if use_directory:
                        batch = observation.get("directory")
                        rejected_source = bool(
                            batch and batch.get("kind") not in {None, "results", "entries", "items"}
                            and collection_kinds(directory.entity) and not matching_collection(directory.entity, batch)
                        )
                        decision, terminal = directory.advance(observation, step_id, self.policy)
                        deterministic = decision is not None or terminal is not None
                        if directory.state["pages"]:
                            await self.checkpoint(controller)
                    if self.title_lookup_mode and not self.memory["evidence"]:
                        decision = title_navigation_candidate(observation, self.objective, self.policy,
                                                              self.discovery_exclusions(observation))
                    if requested_read:
                        decision = requested_read
                    if general_discovery and decision is None and not self.memory["evidence"]:
                        decision, opener_key = reads.general(
                            observation, self.memory.get("discovery_frontier", {}), lambda: self.discovery_exclusions(observation),
                        )
                    if research and decision is None:
                        decision_origin = "evidence_acquisition"
                        retry_navigation = self.memory.pop("recover_with_navigation", False)
                        if strategy.method == "observe_change":
                            # One bounded chance to refresh a sparse or stalled render.
                            self.memory["render_probe"] = True
                            decision = Decision(decision="OBSERVE", observation="Incomplete rendered evidence",
                                                reason=strategy.reason, confidence=1,
                                                expected_result="New rendered content or controls")
                            decision_origin = "render_probe"
                        elif strategy.method == "alternative_source" or (
                            retry_navigation and strategy.method != "finalize"
                        ):
                            decision = alternative_read or self.discovery_alternative(observation)
                        final = strategy.method == "finalize"
                        decision = decision or await self.research_decision(observation, final=final)
                        if decision is None and self.informational_mode:
                            decision = await self.informational_decision(observation, final=final)
                        if self.reviewed_field:
                            decision_origin = "reviewed_field_skill"
                        if decision is None:
                            decision, opener_key = reads.after_research(
                                observation, final=final, complex_plan=self.memory["planning"].get("complex_plan"),
                                has_evidence=bool(self.memory["evidence"]),
                            )
                    if enumeration:
                        decision = self.enumeration_decision(observation, controller.observer.structural_groups)
                        needs_discovery = (self.memory.pop("enumeration_recovery_pending", False)
                                           or observation.get("discovery", {}).get("mapping_rejections", {}).get("missing_subject_context"))
                        if needs_discovery and decision is None:
                            decision = self.discovery_alternative(observation)
                    if terminal is None and decision is None:
                        if use_directory:
                            # Retain bounded candidate excerpts from the read-only
                            # directory scan while obtaining full actionable controls.
                            candidate_batch = observation.get("directory")
                            observation = await controller.observe(**({"structure": True} if use_structure else {}))
                            if candidate_batch:
                                observation["directory_candidates"] = {
                                    "label": candidate_batch.get("label"), "kind": candidate_batch.get("kind"),
                                    "total": candidate_batch.get("total"),
                                    "rows": [{k: row.get(k) for k in ("name", "category", "href", "quote")}
                                             for row in candidate_batch.get("rows", [])[:6]],
                                    "note": "Unverified candidates; capture matching observed records before further navigation.",
                                }
                            self.remember_discovery(observation)
                            def update_observation():
                                with transaction() as session:
                                    owned_job(session, self.id, self.token)
                                    session.get(AgentStep, step_id).observation = observation
                            await database_call(update_observation)
                        if not self.options["allow_form_input"]:
                            decision = reads.after_structure(
                                observation, groups=self.available_groups(observation) if enumeration else (),
                                research_has_evidence=research and bool(self.memory["evidence"]),
                                track_scroll=research or enumeration or use_directory,
                                recent_actions=self.memory["recent_actions"],
                            )
                        plan = self.planning_context()
                        if (decision is None and enumeration and self.mode == "autonomous"
                                and self.options.get("memory_enabled") and cfg.memory_enabled
                                and number < self.options["max_steps"] and observation.get("record_groups")):
                            from ..cognition.skills.runtime import propose

                            reviewed_mapping = await database_call(
                                propose, self.id, self.token, self.objective, self.memory, observation,
                                controller.observer.structural_groups,
                            )
                            if reviewed_mapping:
                                decision, decision_origin = reviewed_mapping.decision, "reviewed_table_skill"
                        can_refresh = (decision is None and research and self.factual_lookup
                                       and strategy.method == "discover" and self.options.get("memory_enabled")
                                       and cfg.memory_enabled and number == 1 and number < self.options["max_steps"])
                        if can_refresh and not model_call_available(self.memory.get("adaptive_budget"), 0, "decide"):
                            from ..cognition.skills import recovery_runtime

                            reviewed_refresh = await database_call(recovery_runtime.propose, self, step_id, observation)
                        if decision is None and reviewed_refresh is None:
                            decision_origin = "model"
                            if self.options.get("memory_enabled") and settings().memory_enabled:
                                from ..cognition.memory.embeddings import recall
                                from ..cognition.memory.route_context import choices

                                observed_choices = None
                                if (number == 1 and self.factual_lookup and not self.factual_destination
                                        and not self.options["allow_form_input"] and self.mode == "autonomous"):
                                    observed_choices = choices(observation, self.memory, self.policy)
                                recalled = await recall(self.memory_owner, self.memory_namespace, self.objective,
                                                        self.id, cache=self.embedding_cache, lease_token=self.token,
                                                        observed_choices=observed_choices)
                                self.hints = recalled["items"]
                            elif self.options.get("memory_enabled") and self.hints:
                                # A workspace may have revoked or erased history since the previous turn.
                                self.hints = await database_call(self._legacy_hints)
                            try:
                                decision = await self.ask_model(
                                    "decide",
                                    {
                                        "objective": self.objective,
                                        "success_criteria": self.options["success_criteria"],
                                        "current_page": (self.research_model_page(observation)
                                                         if research or enumeration or use_directory or general_discovery else observation),
                                        "session_memory": self.context_memory(observation, plan),
                                        "execution_route": {"name": route.name, "guidance": route.guidance},
                                        "historical_hints": self.hints,
                                        "steps_remaining": self.options["max_steps"] - number,
                                        "form_input_enabled": self.options["allow_form_input"],
                                        "read_search_enabled": read_search,
                                        "approved_post_search": approved_posts,
                                        "task_plan": plan,
                                        **({"discovery": self.discovery_context(observation)}
                                           if research or enumeration or use_directory or general_discovery else {}),
                                        **({"rejected_collection_sources": self.memory.get("rejected_collection_sources", [])[-8:],
                                            "rejected_collection_scopes": self.memory.get("rejected_collection_scopes", [])[-8:],
                                            "verified_partial_record_count": len(self.memory.get("research_partial", {}).get("structured_records", []))}
                                           if enumeration else {}),
                                        **({"captured_record_count": len(self.memory["structured_capture"]["records"]),
                                            "expected_record_count": self.memory["structured_capture"]["expected_count"]}
                                           if "structured_capture" in self.memory else {}),
                                    },
                                    Decision,
                                    observation,
                                )
                            except ModelBudgetExceeded as denied:
                                if not can_refresh or type(denied) is not ModelBudgetExceeded:
                                    raise
                                from ..cognition.skills import recovery_runtime

                                reviewed_refresh = await database_call(
                                    recovery_runtime.propose, self, step_id, observation, denied.available_tokens)
                                if not reviewed_refresh:
                                    raise
                        if reviewed_refresh:
                            from ..cognition.skills import recovery

                            decision, decision_origin = reviewed_refresh.decision, recovery.ORIGIN
                            self.memory["render_probe"] = True
                            remember_strategy(self.memory["planning"], replace(
                                strategy, method="observe_change", reason=decision.reason, alternatives=("discover",)))
                if terminal is not None:
                    await self.finish_directory(directory, controller, observation, step_id, number, terminal)
                    return
                if decision.decision == "FAIL":
                    from .planning import replan

                    blocker = " ".join(controller.observer.safe_text(decision.reason).split())[:360]
                    alternative = None
                    if self.mode == "autonomous" and not self.options["allow_form_input"]:
                        alternative, opener_key = reads.blocked(observation)
                    if number < self.options["max_steps"] and len(self.memory["planning"]["replans"]) < 20:
                        if alternative is None and not self.memory.get("terminal_reassessment"):
                            self.memory["terminal_reassessment"] = True
                            reassessing_blocker = True
                            alternative = Decision(
                                decision="OBSERVE", observation="The model reported a blocker",
                                reason="Reassess the blocker against a fresh observation and the original requirements",
                                confidence=1, expected_result="Confirm the blocker or identify a viable next action",
                            )
                        if alternative is not None:
                            decision_origin = "recovery_policy"
                            replan(self.memory["planning"], alternative.reason, observation, action_only=True)
                            self.memory["terminal_failure_feedback"] = blocker
                            decision = alternative
                            await self.checkpoint(controller)
                    if decision.decision == "FAIL":
                        decision = decision.model_copy(update={
                            "text": blocker, "reason": blocker, "observation": "The task has an unresolved blocker",
                        })
                if decision.decision == "OBSERVE" and not decision.control_query and not reassessing_blocker and self.memory["recent_actions"]:
                    previous = self.memory["recent_actions"][-1]
                    if previous["action"] == "OBSERVE" and not previous.get("outcome", {}).get("page_changed", False):
                        raise ValueError(
                            "OBSERVE already returned unchanged content; navigate an observed link, interact with a relevant control, or report the blockage"
                        )
                if enumeration and self.mode == "autonomous" and not self.options["allow_form_input"]:
                    target_url = enumeration_destination(decision, observation)
                    if target_url:
                        # A policy-denied action is not silently substituted.
                        from .policy_memory import preflight
                        destination = target_url
                        allowed_url = await preflight(self.memory, target_url, self.permitted)
                        checked_destination = target_url
                        target_key = destination_key(allowed_url)
                        history = self.memory.get("research_destinations", {})
                        repeated = (target_key == destination_key(observation["url"])
                                    or target_key in self.memory.get("rejected_collection_sources", [])
                                    or history.get(target_key) == len(self.memory["evidence"]))
                        decision = reads.after_preflight(
                            observation, decision, repeated=repeated, captured=bool(self.memory.get("structured_capture")),
                        )
                # Keep task permissions and live search revalidation on the same path.
                if read_search and not self.options["allow_form_input"] and decision.decision == "TYPE":
                    target = next((e for e in observation["elements"] if e["element_id"] == decision.target.element_id), {})
                    if search_control(target, approved_posts) and search_query_allowed(self.objective, decision.text):
                        decision = decision.model_copy(update={"decision": "SEARCH", "subtask_id": None})
                decision_data = decision.model_dump()
                destination = decision.url if decision.decision in {"NAVIGATE", "OPEN_TAB"} else None
                if decision.decision == "CLICK" and decision.target:
                    destination = next((element.get("href") for element in observation.get("elements", [])
                                        if element.get("element_id") == decision.target.element_id), None)
                if self.factual_destination and decision is not requested_read and (
                        destination or decision.decision in {"SEARCH", "OPEN_TAB", "CAPTURE_RECORDS"}):
                    raise ValueError("A substitute cannot satisfy the requested source")
                if (self.factual_lookup and not usable_document(observation.get("http_status"))
                        and decision_origin == "model" and (destination or decision.decision == "SEARCH")):
                    raise ValueError("An unusable document cannot supply a new navigation target")
                if destination and destination != checked_destination:
                    from .policy_memory import preflight
                    await preflight(self.memory, destination, self.permitted)
                key = action_key(decision_data)
                if research and destination and decision.decision in {"NAVIGATE", "OPEN_TAB"}:
                    guard_navigation(self.memory.get("research_destinations", {}), destination,
                                     observation["url"], len(self.memory["evidence"]))
                if research or general_discovery:
                    from .progress import guard_strategy
                    guard_strategy(self.memory, decision, observation)
                if enumeration:
                    if decision.decision in {"NAVIGATE", "OPEN_TAB"} and decision.url in self.memory.get("rejected_collection_sources", []):
                        raise ValueError("The proposed source was already rejected. Choose another observed collection.")
                    link = decision.url if decision.decision in {"NAVIGATE", "OPEN_TAB"} else None
                    if decision.decision == "CLICK":
                        link = next((element.get("href") for element in observation["elements"]
                                     if element["element_id"] == decision.target.element_id), None)
                    if decision.decision == "GO_BACK":
                        history = controller.tabs[controller.active]["history"]
                        link = history[-2] if len(history) >= 2 else None
                    if link:
                        if destination_key(link) in self.memory.get("rejected_collection_sources", []):
                            raise ValueError("The proposed source was already rejected. Choose another observed collection.")
                        if decision.decision == "GO_BACK":
                            edge = [destination_key(observation["url"]), destination_key(link)]
                            if edge in self.memory.get("enumeration_return_edges", []):
                                raise ValueError("This discovery return route was already attempted.")
                        else:
                            guard_navigation(self.memory.get("research_destinations", {}), link, observation["url"],
                                             len(self.memory["evidence"]))
                    if decision.decision in {"SCROLL", "SCROLL_BACK"}:
                        from .structure import scroll_blocked

                        if scroll_blocked(decision.decision, decision.direction, observation, self.memory["recent_actions"]):
                            raise ValueError("Scrolling made no progress or reached the document boundary. "
                                             "Capture observed records or choose another authorized source.")
                if use_directory and not deterministic:
                    target = decision.url if decision.decision in {"NAVIGATE", "OPEN_TAB"} else None
                    if decision.decision == "CLICK":
                        target = next((e.get("href") for e in observation["elements"]
                                       if e["element_id"] == decision.target.element_id), None)
                    if decision.decision == "GO_BACK":
                        history = controller.tabs[controller.active]["history"]
                        target = history[-2] if len(history) >= 2 else None
                    if target:
                        guard_navigation(self.memory.get("research_destinations", {}), target, observation["url"],
                                         len(self.memory["evidence"]) + (len(directory.state["records"]) if use_directory else 0))
                if not deterministic and not reassessing_blocker:
                    semantic_key = semantic_action_key(decision_data, observation)
                    entries = self.memory.get("semantic_attempts", {})
                    if semantic_key is not None and entries.get(semantic_key, 0) >= 2:
                        prevented = True
                        self.memory["prevented_repetitions"] = self.memory.get("prevented_repetitions", 0) + 1
                        raise ValueError("Blocked a repeated action with no new evidence; choose a different observed route")
                from .planning import guard, interaction_options

                if (research or enumeration or use_directory or general_discovery or opener_key
                    or reassessing_blocker or decision.decision == "FAIL") and (
                    decision.decision in {"NAVIGATE", "GO_BACK", "OPEN_TAB", "OBSERVE", "SCROLL",
                                          "EXTRACT", "SUMMARIZE", "CAPTURE_RECORDS", "COMPLETE", "FAIL"}
                    or (read_search and decision.decision == "SEARCH")
                    or (decision.decision == "CLICK" and decision.target and any(
                        e.get("element_id") == decision.target.element_id and e.get("href") and not e.get("form")
                        for e in observation.get("elements", [])
                    ))
                ):
                    # The runtime owns phase transitions. An otherwise safe research
                    # action remains useful when a model echoes a completed phase.
                    decision.subtask_id = None
                if target_page and decision_origin != "landing_confirmation":
                    target_page.check(decision, observation)
                guard(self.memory["planning"], decision, observation)
                if opener_key is not None and decision.decision == "CLICK":
                    self.memory.setdefault("search_openers", []).append(opener_key)
                    await self.checkpoint(controller)
                if read_search and decision.decision == "SEARCH":
                    element = next((e for e in observation["elements"] if e["element_id"] == decision.target.element_id), {})
                    scoped_search = (search_control(element, approved_posts)
                                     and search_query_allowed(self.objective, decision.text))
                if scoped_search:
                    attempt = search_attempt_key(element, decision.text, observation["url"])
                    attempts = self.memory.setdefault("search_attempts", [])
                    if attempt in attempts:
                        raise ValueError("This search query was already attempted; use the observed results or a different search")
                    if len(attempts) >= MAX_SEARCH_ATTEMPTS:
                        raise ValueError("Read-only search attempt limit reached; inspect the observed sources")
                    attempts.append(attempt)
                    await self.checkpoint(controller)
                if not reassessing_blocker and not (research and decision.decision == "COMPLETE") and any(
                    f["action_key"] == key and f["fingerprint"] == observation["fingerprint"]
                    and f.get("phase") != "preflight_unavailable"
                    for f in self.memory["failures"]
                ):
                    raise ValueError("Repeated failed action on unchanged page; choose a different approach")
                def record_decision():
                    with transaction() as session:
                        owned_job(session, self.id, self.token)
                        step = session.get(AgentStep, step_id)
                        step.decision = decision.model_dump()
                        emit(
                            session,
                            self.id,
                            "agent_decision",
                            decision.reason,
                            step_id=step_id,
                            decision=decision.model_dump(),
                        )

                await database_call(record_decision)
                approved = await self.review(step_id, decision, controller, observation)
                await self.gate.wait()
                if adaptive and not approved:
                    from .adaptive.observe import same_read
                    if not same_read(observation, await controller.observe(structure="adaptive")):
                        raise ValueError("The proposed observation or destination changed")
                # Mark in-flight before any interaction, for ambiguity detection.
                def mark_executing():
                    with transaction() as session:
                        if adaptive:
                            from .adaptive.read_scope import before_dispatch
                            return before_dispatch(session, self, step_id, observation, decision)
                        if reviewed_mapping or self.reviewed_field or reviewed_refresh:
                            lock_controls(session)
                        job = owned_job(session, self.id, self.token,
                                        write=any((reviewed_mapping, self.reviewed_field, reviewed_refresh)))
                        if reviewed_refresh and not reviewed_refresh.recheck(session, job, self, decision, observation):
                            raise ValueError("The reviewed render recovery or its source changed")
                        if self.reviewed_field and not self.reviewed_field.recheck(
                                session, job, self, decision=decision, observation=observation):
                            raise ValueError("The reviewed field selection or its source changed")
                        if reviewed_mapping:
                            until = reviewed_mapping.recheck(session, job, self.objective, self.memory, observation,
                                                            controller.observer.structural_groups, decision)
                        session.get(AgentStep, step_id).status = "executing"
                        if reviewed_mapping:
                            commit_fence(session, until)

                ticket = await (checked_call(self, mark_executing) if adaptive else database_call(mark_executing))
                if adaptive:
                    self.read_ticket = ticket
                    if decision is not inventory_read or decision.decision != "NAVIGATE":
                        raise ValueError("An adaptive read requires an observed source")
                    inventory.issued(decision.url)
                    if self.options.get("adaptive_learning"):
                        from .adaptive.priority import start_read
                        start_read(inventory)
                controller.effect_step = step_id
                if decision.decision == "EXTRACT_DATASET":
                    if not self.snapshot.get("extraction"):
                        raise ValueError("Configure an owned extraction dataset before structured capture")
                    from ..extraction.service import extract_page

                    await extract_page(self, controller.page)
                    outcome = {"records": await database_call(self.dataset_count)}
                elif decision.decision == "EXPORT_DATASET":
                    outcome = await self.export_dataset()
                elif decision.decision == "FAIL":
                    raise RuntimeError("Task blocked before verified completion. " + decision.text)
                elif decision.decision == "COMPLETE":
                    if directory and (directory.state["pages"] or not self.memory.get("structured_capture")):
                        raise ValueError("Exhaustive completion requires verified coverage of the requested collection")
                    outcome = (await database_call(reports.complete, self, report, observation)
                               if report else await self.complete(decision, confirm_navigation=bool(target_page)))
                elif decision.decision == "CAPTURE_RECORDS":
                    if rejected_source:
                        raise ValueError("The observed source type conflicts with the requested collection")
                    if report:
                        source, rows = reports.capture(self, report, observation, decision.capture, report_groups, step_id)
                        from .outcomes import bind_capture
                        bind_capture(self.memory, source, rows)
                        outcome = reports.retain(report, self.memory)
                    else:
                        outcome = self.capture_records(decision, observation, controller, step_id)
                elif decision.decision == "EXTRACT":
                    outcome = await self.extract(decision, observation, step_id)
                elif (decision_origin == "render_probe" or reviewed_refresh) and decision.decision == "OBSERVE":
                    with controller.engine.phase("waiting", condition="sparse render", timeout_ms=300):
                        await asyncio.sleep(min(0.3, max(0, self.deadline - time.time())))
                        await self.gate.wait()
                    outcome = {}
                elif decision.decision == "SUMMARIZE":
                    available = {e["id"] for e in self.memory["evidence"]}
                    if not decision.claims or any(k not in available for c in decision.claims for k in c.evidence_ids):
                        raise ValueError("Summary requires claims citing collected evidence")
                    self.memory["summary"] = [c.model_dump() for c in decision.claims]
                    outcome = {"summary": self.memory["summary"]}
                else:
                    effective = interaction_options(self.memory["planning"]["specification"], self.options)
                    read_link = (research or enumeration) and self.mode == "autonomous" and not effective["allow_form_input"] and (
                        decision.decision == "CLICK" and decision.target and any(
                            element.get("element_id") == decision.target.element_id
                            and element.get("role") == "link" and element.get("href") and not element.get("form")
                            for element in observation.get("elements", [])
                        )
                    )
                    if target_page:
                        outcome = await controller.act(decision, effective, approved, read_only=True,
                                                       target_page=target_page)
                    elif scoped_search:
                        outcome = await controller.act(decision, {**effective, "allow_read_search": True,
                                                                  "approved_post_search": approved_posts},
                                                       approved, read_only=True)
                    elif read_link or (opener_key is not None and decision.decision == "CLICK"):
                        outcome = await controller.act(decision, effective, approved, read_only=True,
                                                       prefer_navigation=opener_key is None, open_search=opener_key is not None)
                    else:
                        outcome = (await controller.act(decision, effective, approved, read_only=True)
                                   if deterministic else await controller.act(decision, effective, approved))
                    if report and decision.decision == "NAVIGATE" and reports.pending_check(self.memory):
                        self.memory["report_recheck_step"] = step_id
                # COMPLETE has no browser side effect; the current observation
                # already grounds its evidence. Do not add a fallible browser read.
                no_browser_action = decision.decision in {"COMPLETE", "CAPTURE_RECORDS", "EXTRACT", "SUMMARIZE"}
                after = (observation if no_browser_action or deterministic else await controller.observe(
                    **observe_options, **(structure_options if research or enumeration else {}),
                ))
                if target_page and decision.decision == "CLICK" and controller.engine.dispatch_started:
                    outcome["activation"] = landing.activation(step_id, decision_data, observation, after)
                if controller.effect_key:
                    from .effect_policy import confirmation_digest
                    proof = confirmation_digest(controller.effect_operation, observation, after, objective=self.objective)
                    if not proof:
                        raise ValueError("External outcome not affirmatively confirmed by the new page state")
                    outcome["interaction"]["confirmation_digest"] = proof
                    outcome["interaction"]["confirmed_operation"] = controller.effect_operation
                if research and not no_browser_action:
                    # A new excerpt is only auditable together with the
                    # post-action observation in this step's receipt.
                    before_observation = json.dumps(self.memory)
                    self._pending_observation = True
                    self.rank_research(after)
                    if decision is requested_read:
                        redirect = (controller.source_redirect(decision.url, after)
                                    if after["url"] != decision.url else None)
                        if source_scope.bind_link(self.memory, observation, after, step_id, decision.url,
                                                  name=self.factual_destination, redirect=redirect):
                            outcome["source_redirect"] = redirect
                    await self.save_research_observation(after, step_id, controller, persist=False)
                    if self.factual_lookup and decision.decision == "NAVIGATE":
                        record_read(self.memory, number, decision.url, after, required=decision is requested_read)
                    next_observation = after
                elif (enumeration or general_discovery or decision.control_query) and not no_browser_action:
                    next_observation = after
                if (
                    self.snapshot.get("extraction")
                    and decision.decision != "EXTRACT_DATASET"
                    and after["fingerprint"] != observation["fingerprint"]
                ):
                    from ..extraction.service import extract_page

                    await extract_page(self, controller.page, required=False)
                from .planning import evaluate

                if decision.decision != "COMPLETE":
                    evaluate(
                        self.memory["planning"],
                        after,
                        self.memory["evidence"],
                        await database_call(self.dataset_count),
                        bool(self.memory.get("export_artifact")),
                        collection_complete=(self.memory.get("quantity_review", {}).get("ready", False) if report else
                                             False if adaptive or enumeration or (directory and not self.memory.get("structured_capture")) else None),
                        source_verified=False if enumeration else bool(directory.state.get("source_relevance")) if directory and not self.memory.get("structured_capture") else None,
                    )
                active_id = self.memory["planning"]["active_subtask"]
                self.memory["planning"]["last_observation"] = {
                    "url": after["url"],
                    "fingerprint": after["fingerprint"],
                    "step": number,
                    "active_subtask": active_id,
                }
                outcome["trace"] = controller.engine.trace.copy()
                outcome["decision_origin"] = ("search_discovery" if scoped_search or opener_key is not None else decision_origin)
                if decision is alternative_read:
                    outcome["read_recovery"] = issue
                if reviewed_mapping:
                    outcome["mapping_version"] = reviewed_mapping.version
                if self.reviewed_field:
                    outcome["lookup_version"] = self.reviewed_field.version
                if reviewed_refresh:
                    outcome["refresh_version"] = reviewed_refresh.version
                    outcome["refresh_trigger"] = reviewed_refresh.trigger
                if research and decision.decision == "OBSERVE":
                    outcome["same_document"] = (type(document_generation) is int
                                                and controller.observer.generation == document_generation)
                if research and after is not observation:
                    # A post-navigation excerpt belongs to the action's step,
                    # whose pre-action observation may have a different URL.
                    # Retain the exact post-action source boundary for audit.
                    outcome["evidence_observation"] = {k: after[k] for k in (
                        "url", "title", "http_status", "research_chunks", "relevance",
                    ) if k in after}
                outcome["traffic_kind"] = "automated"
                if enumeration:
                    outcome["record_groups_changed"] = after.get("record_groups") != observation.get("record_groups")
                    if decision.decision in {"SCROLL", "SCROLL_BACK"}:
                        outcome["scroll_before"] = observation.get("scroll", {})
                        outcome["scroll_after"] = after.get("scroll", {})
                        outcome["scroll_direction"] = "up" if decision.decision == "SCROLL_BACK" else decision.direction
                outcome["after_url"] = controller.page.url if deterministic else after["url"]
                if after["url"] == outcome["after_url"] and after is not observation:
                    outcome["live_observation"] = {
                        key: after[key] for key in ("url", "screenshot_path", "tab_id", "tabs", "elements", "observation_metrics")
                        if key in after
                    }
                outcome["url_changed"] = outcome["after_url"] != observation["url"]
                if enumeration and decision.decision == "GO_BACK" and outcome["url_changed"]:
                    edges = self.memory.setdefault("enumeration_return_edges", [])
                    edges.append([destination_key(observation["url"]), destination_key(outcome["after_url"])])
                    del edges[:-100]
                interaction = outcome.get("interaction") or {}
                outcome["content_changed"] = (interaction.get("content_changed") if deterministic else
                                              after["text"] != observation["text"])
                if research or enumeration or use_directory:
                    before_groups = set(self.memory.get("discovery_group_signatures", []))
                    self.remember_discovery(after)
                    new_groups = set(self.memory.get("discovery_group_signatures", [])) - before_groups
                    outcome["new_relevant_groups"] = len(new_groups)
                    outcome["information_progress"] = bool(len(self.memory["evidence"]) > len_before or new_groups)
                    outcome["discovery"] = self.discovery_context(observation)
                outcome["page_changed"] = bool(outcome["url_changed"] or outcome["content_changed"] or
                                               after["fingerprint"] != observation["fingerprint"])
                if isinstance(outcome.get("interaction"), dict):
                    for key, observed_page in (("focus_before", observation), ("focus_after", after)):
                        focused = next((e for e in observed_page.get("elements", []) if e.get("focused")), None)
                        if focused:
                            outcome["interaction"][key] = {
                                **outcome["interaction"].get(key, {}),
                                "name": focused["name"],
                                "role": focused["role"],
                                "element_id": focused["element_id"],
                            }
                outcome = controller.observer.sanitize(outcome)
                if decision.decision == "COMPLETE":
                    from .claim_review import completion_digest
                    self.memory["completion_digest"] = completion_digest(outcome)
                self.memory["recent_actions"].append(
                    {
                        "action": decision.decision,
                        "reason": decision.reason,
                        "outcome": ({k: v for k, v in outcome.items() if k != "live_observation"}
                                    if decision.decision != "COMPLETE" else "Verified result"),
                    }
                )
                if len(self.memory["evidence"]) > len_before:
                    self.memory.pop("semantic_attempts", None)
                elif semantic_key is not None:
                    self.record_semantic_attempt(semantic_key)
                snapshot = None
                if before_observation is not None:
                    snapshot = await self._checkpoint_data(controller)
                else:
                    await self.checkpoint(controller)

                def record_success():
                    with transaction() as session:
                        job = owned_job(session, self.id, self.token, write=True)
                        if snapshot is not None:
                            self._write_checkpoint(session, *snapshot)
                        step = session.get(AgentStep, step_id)
                        from .effects import reconcile
                        reconcile(job, step, controller.effect_key, outcome.get("interaction") or {})
                        if adaptive:
                            from .adaptive.read_scope import check_review
                            check_review(job, step, self.mode, dispatch=True)
                            outcome.update(step.outcome)
                        step.status, step.outcome = "succeeded", outcome
                        emit(
                            session,
                            self.id,
                            "agent_action_completed",
                            f"{decision.decision} observed",
                            interaction=outcome.get("interaction"),
                            trace=outcome["trace"],
                            traffic_kind="automated",
                            step_id=step_id,
                            url=outcome["after_url"],
                            screenshot_path=after["screenshot_path"],
                            page_changed=outcome["page_changed"],
                            url_changed=outcome["url_changed"],
                            content_changed=outcome["content_changed"],
                        )

                await database_call(record_success)
                self._pending_observation = False
            except (ModelContextExceeded, ModelDeadlineExceeded, ModelProvidersUnavailable,
                    ModelRefusal, ModelUnclearRejection):
                raise
            except (ValueError, PermissionError, ModelError, BrowserError, BrowserCrashed, NavigationFailed) as exc:
                if report and isinstance(exc, BrowserCrashed):
                    # Leave the in-flight read visible to the worker. A saved
                    # capture will be rechecked against the interrupted step.
                    raise
                if before_observation is not None:
                    # Keep the same dictionary shared with the controller.
                    # A fresh inspection can capture the destination again
                    # under a new step if recovery is still permitted.
                    self.memory.clear()
                    self.memory.update(json.loads(before_observation))
                    next_observation = None
                decision_data = locals().get("decision")
                key = (
                    action_key(decision_data.model_dump()) if isinstance(decision_data, Decision) else f"model:{number}"
                )
                from .policy_memory import PreflightUnavailable
                # A prerequisite outage consumes a step and a retry. No
                # dispatch occurred, so a fresh policy check is still useful.
                before_action = isinstance(exc, PreflightUnavailable) and not controller.engine.dispatch_started
                self.memory["failures"].append(
                    {
                        "action_key": key,
                        "fingerprint": observation["fingerprint"],
                        "error": controller.observer.safe_text(str(exc))[:500],
                        **({"phase": "preflight_unavailable"} if before_action else {}),
                    }
                )
                if semantic_key is not None and not prevented:
                    self.record_semantic_attempt(semantic_key)
                from .planning import classify_failure, replan

                # A scoped read-only SEARCH never receives a write grant.
                # Preserve uncertainty handling for ordinary inputs/submissions.
                ambiguous_write = bool(
                    controller.engine.dispatch_started
                    and not controller.write_blocked
                    and decision
                    and decision.decision in {"CLICK", "TYPE", "SEARCH", "PRESS_KEY", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}
                    and not scoped_search
                    and opener_key is None
                )
                original_error = controller.observer.safe_text(str(exc))[:500]
                if ambiguous_write:
                    exc = PermissionError(
                        "Input may have modified external state; inspect the failed action before starting another task"
                    )
                safe_error = controller.observer.safe_text(str(exc))
                safe_reason = (
                    PermissionError(safe_error) if isinstance(exc, PermissionError) else ValueError(safe_error)
                )
                # Persist ambiguity before any browser read or cookie checkpoint:
                # either can fail when the dispatch destroyed the page.
                # A rejected proposal consumes a retry, not another executed
                # research action. Do not let strategy changes reset that cap.
                self.memory["planning"]["last_failed_step"] = number
                if (self.factual_lookup and isinstance(exc, NavigationFailed)
                        and decision and decision.decision == "NAVIGATE"):
                    record_read(self.memory, number, decision.url, required=decision is requested_read)
                if ambiguous_write:
                    category = "uncertain_submission"
                elif controller.write_blocked:
                    category = replan(self.memory["planning"], PermissionError("Submission outside authorization"),
                                      observation, action_only=True)
                elif classify_failure(exc) in {"robots_restriction", "authorization_restriction", "policy_restriction"}:
                    category = replan(self.memory["planning"], exc, observation, action_only=True)
                    self.memory["planning"]["stagnant"] += 1
                    counts = self.memory["planning"]["action_counts"]
                    failed_key = "restricted:" + str(destination or observation["url"])
                    counts[failed_key] = counts.get(failed_key, 0) + 1
                elif adaptive or research or enumeration or use_directory:
                    # A one-step synthetic research checkpoint can deadlock a
                    # multi-hop source search. The current phase and job bounds
                    # already limit recovery.
                    category = replan(self.memory["planning"], exc, observation, action_only=True)
                else:
                    category = replan(self.memory["planning"], safe_reason, observation,
                                      action_only=general_discovery or safe_error == "Task does not authorize form input")
                def record_failure():
                    with transaction() as session:
                        job = owned_job(session, self.id, self.token, write=True)
                        step = session.get(AgentStep, step_id)
                        # The commit may have succeeded even when its
                        # acknowledgement did not reach the runner.
                        if (not step or step.job_id != self.id
                                or step.status not in {"observed", "waiting_user", "executing"}):
                            return False
                        if ambiguous_write:
                            job.execution_state = {**job.execution_state, "uncertain_effect": True}
                        task = session.get(AgentTask, self.id)
                        task.pending_step_id = None
                        if isinstance(decision_data, Decision) and not step.decision:
                            step.decision = controller.observer.sanitize(decision_data.model_dump())
                        step.status, step.outcome = (
                            "failed",
                            {
                                "error": safe_error[:500],
                                "cause": original_error,
                                "replanning": not ambiguous_write,
                                "failure_classification": category,
                                **({"discovery": controller.observer.sanitize(self.discovery_context(observation))}
                                   if enumeration or research or use_directory else {}),
                                "uncertain_submission": ambiguous_write,
                                "trace": controller.observer.sanitize(controller.engine.trace.copy()),
                                "traffic_kind": "automated",
                            },
                        )
                        emit(session, self.id, "agent_action_failed" if ambiguous_write else "agent_replanning",
                             safe_error[:500], step_id=step_id)
                        return True

                if not await database_call(record_failure):
                    raise
                if adaptive:
                    if getattr(self, "revision_requested", False):
                        raise RuntimeError("New instructions require a revised objective") from exc
                    if decision is inventory_read:
                        inventory.withhold(decision.url)
                self._pending_observation = False
                if ambiguous_write:
                    raise RuntimeError(str(exc)) from exc
                try:
                    if not (research or enumeration or use_directory):
                        with controller.engine.phase("recovery"):
                            if not adaptive:
                                await controller.observe()
                except (BrowserError, BrowserCrashed) as recovery_error:
                    raise BrowserCrashed("Agent browser unavailable during recovery") from recovery_error
                if research and decision and not controller.engine.dispatch_started and (
                    category in {"requires_authorization", "robots_restriction", "authorization_restriction", "policy_restriction"} or decision.decision == "EXTRACT"
                    or safe_error.startswith("Completion already failed")
                    or safe_error.startswith("Comparison evidence is missing")
                    or safe_error.startswith("Semantic navigation loop:")
                    or isinstance(exc, NavigationFailed)
                ):
                    self.memory["recover_with_navigation"] = True
                    if not isinstance(exc, NavigationFailed):
                        next_observation = observation
                await self.checkpoint(controller)
                if category == "terminal":
                    raise RuntimeError(str(exc)) from exc
                consecutive_failures += 1
                if consecutive_failures >= settings().agent_max_retries:
                    if enumeration:
                        raise RuntimeError("Insufficient qualifying source evidence after bounded discovery; inspect mapping diagnostics and failed actions") from exc
                    raise RuntimeError("Agent recovery budget exhausted; inspect failed steps") from exc
            else:
                # The action receipt and completion event have committed.
                # Errors updating progress now belong to the worker. They
                # cannot justify another dispatch or a failed action.
                consecutive_failures = 0
                if decision.decision == "COMPLETE":
                    self.verified_result = outcome
                    return
                if research:
                    # Browser movement alone is not research progress. Keep the
                    # counter in checkpointed task state, including deterministic
                    # actions, so scrolling and navigation cannot reset it.
                    from .progress import record_evidence_progress

                    stagnant_actions = record_evidence_progress(self.memory, len_before, len(self.memory["evidence"]))
                    if stagnant_actions == 6:
                        self.memory["recover_with_navigation"] = True
                    await self.checkpoint(controller)
                    if stagnant_actions >= 10:
                        raise RuntimeError("Research stopped after repeated actions without new evidence")
                    # Research has its own durable counter. The generic local
                    # five-action counter otherwise terminates before recovery.
                    continue
                if deterministic and not general_discovery:
                    continue
                from .planning import track_progress

                if not research:
                    track_progress(self.memory["planning"], decision, after, len(self.memory["evidence"]))
                progress = (
                    None if research else after["fingerprint"],
                    len(self.memory["evidence"]),
                    0 if research else len(self.memory.get("summary", [])),
                    len(self.memory["answers"]),
                )
                stagnant = stagnant + 1 if progress == last_fingerprint else 0
                last_fingerprint = progress
                if stagnant >= 5:
                    raise RuntimeError("Agent stopped after repeated actions without observable progress")
        raise RuntimeError("Agent step budget exhausted before verified completion")

    def rank_research(self, observation):
        planning = self.memory["planning"]
        entities = comparison_entities(self.objective, planning["plan"]["intent"].get("entities", []))
        criteria = [*self.verification_criteria(), *self.research_dimensions()]
        observation["research_chunks"] = ranked_chunks(
            observation.get("research_chunks", []), self.objective, observation.get("title", ""), entities, criteria,
            prefer_fields=getattr(self, "factual_lookup", False),
        )[:settings().agent_max_evidence_records]
        from .progress import assess_page
        observation["relevance"] = assess_page(observation, self.objective,
                                                self.memory.get("semantic_progress", {}).get("seen", []))

    def available_groups(self, observation):
        from .structure import rejected_group

        return [group for group in observation.get("record_groups", [])
                if not rejected_group(observation["url"], group, self.memory.get("rejected_collection_scopes", []))]

    def remember_discovery(self, observation):
        # An unusable response cannot introduce fresh recovery targets.
        if getattr(self, "factual_lookup", False) and not usable_document(observation.get("http_status")):
            return
        self.memory["discovery_frontier"] = update_frontier(
            self.memory.get("discovery_frontier", {}), observation, self.objective, self.policy,
            self.discovery_exclusions(observation)
        )
        previous = self.memory.get("discovery_group_signatures", [])
        self.memory["discovery_group_signatures"] = list(dict.fromkeys(
            [*previous, *sorted(relevant_group_signatures(observation, self.objective))]
        ))[-100:]

    def discovery_alternative(self, observation):
        # A generic frontier entry has lost the source match and ordinary-link
        # checks. Never substitute it for an explicitly requested destination.
        if getattr(self, "factual_destination", None):
            return None
        return frontier_candidate(observed_frontier(self.memory), observation, self.policy,
                                  self.discovery_exclusions(observation))

    def discovery_context(self, observation):
        return {
            **observation.get("discovery", {}),
            "unexplored_sources": list(self.memory.get("discovery_frontier", {}).values())[:5],
            "unexplored_count": len(self.memory.get("discovery_frontier", {})),
            "evidence_count": len(self.memory["evidence"]),
            "search_attempts": len(self.memory.get("search_attempts", [])),
            "reassessed_blocker": self.memory.get("terminal_failure_feedback"),
            "instruction": "Assess record groups first. If automatic mapping is uncertain, map observed fields "
                           "using CAPTURE_RECORDS or extract exact source text. If unsuitable, prefer site search "
                           "or an unexplored source. A new URL is not qualifying evidence.",
        }

    def discovery_exclusions(self, observation=None):
        from .policy_memory import query_restricted

        # Avoid reintroducing a form-derived link after the restored frontier
        # was pruned. Keep its parameters out of persisted policy state.
        pending = {destination_key(e["href"]) for e in (observation or {}).get("elements", [])
                   if e.get("href") and query_restricted(self.memory, e["href"])}
        retired = retired_sources(self.memory, observation or {}) if getattr(self, "factual_lookup", False) else set()
        return pending | retired | {destination_key(url) for url in self.memory.get("visited_urls", [])} | set(
            self.memory.get("rejected_collection_sources", [])
        ) | set(self.memory.get("policy_restrictions", {}))

    def enumeration_decision(self, observation, structural_groups=None):
        capture = self.memory.get("structured_capture")
        if capture and not capture.get("exhaustive"):
            evidence = next((row for row in reversed(self.memory["evidence"]) if row["id"].startswith("capture-")), None)
            if evidence and self.memory.get("enumeration_verified_capture") != evidence["id"]:
                self.memory["enumeration_verified_capture"] = evidence["id"]
                return Decision(observation="Candidate records are available for qualification", decision="COMPLETE",
                                reason="Classify the captured records and verify the listing", confidence=1,
                                expected_result="A list of qualifying records",
                                claims=[{"text": "Observed candidate records", "evidence_ids": [evidence["id"]]}])
        if capture:
            return None
        if structural_groups and not exhaustive_request(self.objective):
            diagnostics = observation.setdefault("discovery", {})
            candidate = automatic_capture(
                observation, structural_groups, self.objective,
                criteria=self.options.get("success_criteria", ()),
                rejected=self.memory.get("rejected_collection_scopes", []),
                diagnostics=diagnostics,
                max_rows=min(48, max(0, settings().agent_classification_max_calls -
                                      self.memory.get("enumeration_classification_calls", 0)) *
                             min(40, settings().agent_classification_batch_rows,
                                 max(1, (settings().ai_max_request_chars - 3500) // 3000))),
            )
            if candidate is not None:
                return candidate
        entity = "semantic:" + " ".join(words(self.objective))
        recognized = bool(collection_kinds(entity))
        destinations = set()
        direct = set()
        subject = {word[:6] for word in words(self.objective) if word not in {"list", "and", "for", "of", "the"}}
        if not any(dialog.get("visible") for dialog in observation.get("dialogs", [])):
            from .structure import rejected_group

            groups = [group for group in observation.get("record_groups", [])
                      if not rejected_group(observation["url"], group, self.memory.get("rejected_collection_scopes", []))]
            repeated = any(group["kind"] != "detail" and group.get("observed_count", 0) >= 2
                           for group in groups)
            for group in groups:
                if (group["kind"] == "detail" and not repeated
                        and len(subject & {word[:6] for word in words(group["label"])}) >= 2):
                    return Decision(
                        observation="A visible detail record has a relevant heading", decision="CAPTURE_RECORDS",
                        reason="Capture the record for category qualification", confidence=1,
                        expected_result="An observed title and its own description",
                        capture={"group": group["id"], "fields": [{"name": "Name", "position": 1},
                                                                 {"name": "Description", "position": 2}], "identity": 1},
                    )
        if structural_groups is not None and self.available_groups(observation):
            observation.setdefault("discovery", {})["strategy"] = "model_assisted"
            return None
        if structural_groups is not None and not self.options.get("allow_form_input"):
            if self.memory.get("planning", {}).get("specification", {}).get("permissions", {}).get("read_search"):
                return None
            catalog = navigation_candidate(
                observation, self.objective, self.policy, excluded=self.discovery_exclusions(observation),
                minimum=8, catalog_only=True,
            )
            if catalog is not None:
                return catalog
        for element in observation.get("elements", []):
            href = element.get("href")
            if not href or not element.get("actionable") or element.get("blocked_by_modal"):
                continue
            label = {word[:6] for word in words(element.get("name", ""))
                     if word not in {"open", "browse", "view", "explore", "the", "all"}}
            specific = len(label) >= 2 and label <= subject
            if not specific and not (recognized and directory_link(element, entity)):
                continue
            try:
                target = self.policy.check(href)
            except ValueError:
                continue
            if (destination_key(target) not in {destination_key(url) for url in self.memory.get("visited_urls", [])}
                    and destination_key(target) not in self.memory.get("rejected_collection_sources", [])):
                (direct if specific else destinations).add(target)
        destinations = direct or destinations
        if len(destinations) == 1:
            return Decision(observation="Observed link potentially relevant to the requested records", decision="NAVIGATE",
                            url=destinations.pop(), reason="Inspect the authorized destination and establish its purpose",
                            confidence=0.8, expected_result="Candidate records or further discovery links")
        return None

    def reject_enumeration_source(self, collection, *, reject_url=True):
        # Release active scope but retain independently verified partial results.
        if reject_url:
            rejected = self.memory.setdefault("rejected_collection_sources", [])
            url = destination_key(collection["source_url"])
            if url not in rejected:
                rejected.append(url)
            del rejected[:-100]
        groups = self.memory.setdefault("rejected_collection_scopes", [])
        for scope in collection.get("observed_scopes") or [[collection["source_url"], collection["scope"][2]]]:
            if scope not in groups:
                groups.append(scope)
        del groups[:-100]
        self.memory.pop("structured_capture", None)
        self.memory.pop("enumeration_verified_capture", None)
        self.memory["enumeration_recovery_pending"] = True
        retained = {row["id"] for row in self.memory.get("research_partial", {}).get("evidence", [])}
        self.memory["evidence"] = [row for row in self.memory["evidence"]
                                   if not row["id"].startswith("capture-") or row["id"] in retained]
        if "enumeration_review" in self.memory:
            qualification.refresh(self.objective, self.memory, settings())

    def enumeration_records(self, collection):
        previous = [] if collection.get("exhaustive") else self.memory.get("research_partial", {}).get("structured_records", [])
        records = qualification.merge_qualified_records(
            previous, collection["records"].values(), self.memory.get("enumeration_review", {}).get("withheld", ()),
        )
        if getattr(self, "enumeration_mode", False) or "enumeration_review" in self.memory:
            qualification.require_current(self.objective, self.memory)
            if not qualification.grounded(self.memory, records.values()):
                raise ValueError("The qualifying records no longer match their observed sources")
        cfg = settings()
        if len(records) > cfg.agent_collection_max_rows or len(json.dumps(records, ensure_ascii=False).encode()) > cfg.agent_collection_max_bytes:
            raise ValueError("Accumulated verified collection exceeds its resource budget")
        return records

    async def informational_decision(self, observation, *, final=False):
        if any(dialog.get("visible") for dialog in observation.get("dialogs", [])):
            return None
        if self.memory["planning"].get("complex_plan"):
            return None
        evidence = self.verification_evidence({row["id"]: row for row in self.memory["evidence"]})
        signature = [row["id"] for row in evidence]
        if evidence and signature != self.memory.get("informational_evidence"):
            # Field values often have units and identifiers that must not be
            # paraphrased. Select observations without authoring new values.
            # The usual independent verifier and local checks still run.
            excerpts = lookup_excerpts(evidence, self.objective) if getattr(self, "factual_lookup", False) else []
            selection = None
            if excerpts and getattr(self, "options", {}).get("memory_enabled"):
                from ..cognition.skills.field_runtime import propose

                self.reviewed_field = await database_call(propose, self, observation, excerpts)
                if self.reviewed_field:
                    selection = ExcerptSelection(numbers=[self.reviewed_field.index])
            if excerpts and selection is None:
                selection = await self.ask_model("synthesize", {
                    "objective": self.objective, "success_criteria": self.verification_criteria(),
                    "excerpts": [{"number": i, "url": row["url"], "source_title": row.get("source_title", ""),
                                  "heading": row.get("heading", ""), "quote": row["quote"]}
                                 for i, row in enumerate(excerpts, 1)],
                    "instructions": "Choose the fewest excerpts whose exact text answers ALL parts of the question. "
                                    "Check the subject and source. Prefer specific rows or labeled facts to descriptions. "
                                    "Return their numbers in answer order, or [] if facts are missing or inconsistent.",
                }, ExcerptSelection)
            if selection is not None:
                draft = selection.draft(excerpts)
            else:
                draft = await self.ask_model("synthesize", {
                    "objective": self.objective,
                    "success_criteria": self.verification_criteria(),
                    "evidence": evidence,
                    "instructions": "Answer the objective using only these excerpts. Write concise claims with exact evidence IDs. "
                                    "For recommendations, name concrete options and explain their task-specific strengths and limitations. "
                                    "For ranked sources, inspect distinct item descriptions rather than treating introductory category text as an answer. "
                                    "Return no claims if more discovery is needed to answer the objective.",
                }, AnswerDraft)
            self.memory["informational_evidence"] = signature
            if draft.claims:
                return Decision(decision="COMPLETE", observation="Relevant rendered source passages captured",
                                reason="Verify a concise answer from the collected source passages", confidence=1,
                                expected_result="Verified answer or identified evidence gaps", claims=draft.claims)
        if final or getattr(self, "factual_destination", None):
            return None
        if (getattr(self, "factual_lookup", False)
                and (not usable_document(observation.get("http_status")) or limited_recovery(self.memory))):
            return None
        if not evidence or signature == self.memory.get("informational_evidence"):
            return navigation_candidate(observation, self.objective, self.policy, excluded=self.discovery_exclusions(observation))
        return None

    async def research_decision(self, observation, *, final=False):
        if any(dialog.get("visible") for dialog in observation.get("dialogs", [])):
            return None
        evidence = self.memory["evidence"]
        if not final and self.recommendation_mode and (not evidence or
            len(evidence) == 1 and len(evidence[0].get("quote", "")) < 160 or any(
            not ids for ids in coverage(evidence, [], self.verification_criteria())["criteria"].values()
        )):
            candidate = navigation_candidate(observation, self.objective, self.policy, excluded=self.discovery_exclusions(observation))
            if candidate is not None:
                return candidate
        if not self.comparison_mode:
            if not getattr(self, "informational_mode", False) and evidence:
                return await self.informational_decision(observation, final=final)
            return None
        entities = comparison_entities(self.objective, self.memory["planning"]["plan"]["intent"].get("entities", []))
        if len(entities) < 2:
            return None
        dimensions = self.research_dimensions()
        by_entity = coverage(evidence, entities, [])["entities"]
        cells = comparison_coverage(evidence, entities, dimensions)
        self.memory["comparison_coverage"] = cells
        missing = {name for name, ids in by_entity.items() if not ids or any(not value for value in cells[name].values())}
        needs_depth = not dimensions and any(len(ids) < 2 for ids in by_entity.values())
        if final and missing:
            return None
        if not final and (missing or needs_depth):
            focus = missing or set(entities)
            ranked = []
            sources = self.memory.setdefault("comparison_links", {})
            for element in observation.get("elements", []):
                href = element.get("href")
                if (not href or element.get("role") != "link" or element.get("form") or not element.get("actionable")
                        or element.get("blocked_by_modal") or element.get("visible") is False):
                    continue
                try:
                    href = self.policy.check(href)
                except ValueError:
                    continue
                if not urlsplit(href).fragment:
                    sources[destination_key(href)] = element.get("name", "")[:200]
            while len(sources) > 100:
                sources.pop(next(iter(sources)))
            excluded = self.discovery_exclusions(observation)
            for href, name in sources.items():
                if href in excluded:
                    continue
                try:
                    href = self.policy.check(href)
                    guard_navigation(self.memory.get("research_destinations", {}), href, observation["url"], len(evidence))
                except ValueError:
                    continue
                label = terms(name)
                path = terms(urlsplit(href).path)
                matched = [name for name in focus if terms(name) <= label or terms(name) <= path]
                index = not evidence and label in ({"compare"}, {"comparison"}, {"comparisons"})
                if matched or index:
                    requested_fields = set().union(*(terms(field) for name in matched for field, ids in cells[name].items() if not ids))
                    ranked.append((10 * len(matched) + 2 * sum(terms(name) <= label for name in matched)
                                   + len(requested_fields & (label | path)), href))
            if ranked:
                return Decision(decision="NAVIGATE", url=max(ranked, key=lambda row: row[0])[1],
                                observation="An observed link is relevant to missing comparison evidence",
                                reason="Inspect an authorized comparison source or dedicated subject page", confidence=1,
                                expected_result="Observed facts for the requested subjects and dimensions")
            if missing:
                return None
        offered = self.verification_evidence({row["id"]: row for row in evidence})
        offered = [row for row in offered if any(row["id"] in ids for ids in by_entity.values())]
        fingerprint = [row["id"] for row in offered]
        if not offered or fingerprint == self.memory.get("research_verified_candidates"):
            return None
        draft = await self.ask_model("synthesize", {
            "objective": self.objective,
            "success_criteria": self.research_criteria(),
            "subjects": entities,
            "dimensions": dimensions,
            "evidence": offered,
            "instructions": "Compare only the requested subjects. Synthesize relative differences and trade-offs in your own words. "
                            "Cite each subject's actual source passages for every compared dimension. Exclude unrelated entities "
                            "even when sources mention them. Return an empty claims list if comparable facts are missing.",
        }, AnswerDraft)
        self.memory["research_verified_candidates"] = fingerprint
        if draft.claims:
            return Decision(decision="COMPLETE", claims=draft.claims, observation="Comparable source passages are available",
                            reason="Verify the synthesized comparison", confidence=1,
                            expected_result="A verified comparison or precise evidence gaps")
        return None

    def research_dimensions(self):
        return comparison_dimensions(self.objective, self.verification_criteria())

    def research_model_page(self, observation):
        history = self.memory.get("research_destinations", {})
        count = len(self.memory["evidence"])
        def available_control(element):
            if not element.get("href"):
                return True
            try:
                key = destination_key(element["href"])
            except ValueError:
                return False
            return (history.get(key) != count and key not in self.memory.get("rejected_collection_sources", []))

        from .policy_memory import available_elements
        available = [element for element in available_elements(self.memory, observation["elements"]) if available_control(element)]
        groups = observation.get("record_groups", [])
        if getattr(self, "enumeration_mode", False):
            from .structure import rejected_group

            groups = [group for group in groups
                      if not rejected_group(observation["url"], group, self.memory.get("rejected_collection_scopes", []))]
        if self.options["allow_form_input"]:
            return {**observation, "elements": available, "record_groups": groups}
        return compact_page(observation, self.objective, elements=available, groups=groups,
                            actions=self.memory.get("recent_actions", []), form_input=False,
                            read_search=bool(self.memory.get("planning", {}).get("specification", {}).get("permissions", {}).get("read_search")),
                            approved_posts=self.options.get("approved_post_search", []))

    def research_criteria(self):
        entities = comparison_entities(self.objective, self.memory["planning"]["plan"]["intent"].get("entities", []))
        criteria = [*self.verification_criteria(), *(f"Compare the requested subjects on {field}"
                    for field in self.research_dimensions())]
        # Assess each requested subject even if the original comparison is incomplete.
        return list(dict.fromkeys([*criteria, *(f"Source evidence relevant to the objective for {entity}" for entity in entities)]))

    def verification_evidence(self, evidence, claims=()):
        cited = {identifier for claim in claims for identifier in claim.evidence_ids}
        selected = [row for identifier, row in evidence.items() if identifier in cited]
        dimensions = self.memory.get("research_coverage", {})
        prioritized = list(dict.fromkeys(
            identifier for matrix in dimensions.values() for ids in matrix.values() for identifier in ids[:2]
        ))
        cell_ids = [ids[0] for cells in self.memory.get("comparison_coverage", {}).values() for ids in cells.values() if ids]
        for identifier in dict.fromkeys(cell_ids):
            if identifier in evidence and evidence[identifier] not in selected:
                selected.append(evidence[identifier])
        from .context import retrieve_evidence

        ranked = retrieve_evidence(list(evidence.values()), self.objective, {}, limit=12, exact=True)
        from .research_focus import disputed_ids
        for identifier in [*disputed_ids(self.memory), *prioritized, *[row["id"] for row in ranked], *evidence]:
            if len(selected) >= 12:
                break
            if identifier in evidence and evidence[identifier] not in selected:
                selected.append(evidence[identifier])
        return selected

    async def verify_research(self, payload, claim_checks, *, proposals=None):
        """Split oversized requests by criterion without dropping claim citations."""
        criteria = payload["success_criteria"]
        split = proposals is not None
        if not split and getattr(self, "factual_lookup", False):
            # The verifier needs the actual passages, including alternatives
            # and their provenance. Keep our ranking guesses and ledger local.
            internal = {"criteria_hints", "task_relevance", "content_fingerprint", "verification_status"}
            payload = {**payload, "evidence": [
                {k: v for k, v in row.items() if k not in internal} for row in payload["evidence"]
            ]}
        try:
            verification = await self.ask_model("verify", payload, Verification)
        except ModelContextExceeded:
            pass
        except ModelProvidersUnavailable as exc:
            if not exc.failures or any(failure.get("failure_category") != "context" for failure in exc.failures):
                raise
        except ModelBudgetExceeded:
            if not split:
                raise
            return Verification(complete=False, explanation="Verification budget exhausted during batching.",
                                checks=[{"criterion": criterion, "met": False} for criterion in criteria])
        else:
            offered = {row["id"] for row in payload["evidence"]}
            for check in verification.checks:
                if not set(check.evidence_ids) <= offered:
                    check.met = False
                    verification.complete = False
            if not split and verification.complete and len(claim_checks) > 1:
                from .isolated_review import recheck_grouped

                return await recheck_grouped(self, payload, claim_checks, verification)
            return verification
        if len(criteria) == 1:
            return Verification(complete=False, explanation="This verification check exceeds provider context.",
                                checks=[{"criterion": criteria[0], "met": False}])
        # Preserve the original labels through recursive splits. A reduced
        # batch no longer has the indices of the complete proposal list.
        if proposals is None:
            proposals = {f"Claim {i}: {claim['text']}": claim for i, claim in enumerate(payload["claims"], 1)}
        midpoint = len(criteria) // 2
        results = []
        for batch in (criteria[:midpoint], criteria[midpoint:]):
            batch_payload = {**payload, "success_criteria": batch}
            if all(check in claim_checks for check in batch):
                ids = set().union(*(claim_checks[check] for check in batch))
                batch_payload["claims"] = [proposals[check] for check in batch]
                batch_payload["evidence"] = [row for row in payload["evidence"] if row["id"] in ids]
            results.append(await self.verify_research(batch_payload, claim_checks, proposals=proposals))
        return Verification(complete=all(result.complete for result in results),
                            explanation="Verification combined across bounded criterion batches.",
                            checks=[check for result in results for check in result.checks])

    def keep_research_partial(self, verification, criteria, offered, claim_checks=None):
        from .partial_review import retain_progress
        retain_progress(self.memory, verification, criteria, offered, claim_checks, self.research_check_supported)

    def research_check_supported(self, check, offered):
        cited = set(check.evidence_ids)
        if not check.met or not cited or not cited <= offered:
            return False
        entities = comparison_entities(self.objective, self.memory["planning"]["plan"]["intent"].get("entities", []))
        evidence = self.memory["evidence"]
        from .answer_scope import requirement_supported
        if not requirement_supported(self.memory["planning"].get("specification", {}), check.criterion, cited,
                                     evidence, memory=self.memory):
            return False
        for dimension in self.research_dimensions():
            if check.criterion == f"Compare the requested subjects on {dimension}":
                matrix = comparison_coverage(evidence, entities, [dimension])
                return bool(entities) and all(cited.intersection(cells[dimension]) for cells in matrix.values())
        by_entity = coverage(evidence, entities, [])["entities"]
        relevant_entities = (
            entities if check.criterion in {f"Compare the requested subjects on {field}"
                                            for field in self.research_dimensions()}
            else [entity for entity in entities if check.criterion == f"Source evidence relevant to the objective for {entity}"]
        )
        return all(cited.intersection(by_entity[entity]) for entity in relevant_entities)

    async def verify_research_partial(self):
        evidence = self.verification_evidence({row["id"]: row for row in self.memory["evidence"]})
        if not source_scope.supported(self.memory.get("planning", {}).get("specification", {}), self.memory, evidence):
            return
        criteria = self.research_criteria()
        try:
            verification = await self.ask_model("verify", {
                "objective": self.objective, "success_criteria": criteria, "evidence": evidence, "claims": [],
                "instructions": "Verify each criterion independently. Withhold conclusions where sources disagree. "
                                "Retain supported source excerpts even when other criteria are incomplete.",
            }, Verification, wait_for_provider=False)
        except (ModelError, ModelBudgetExceeded):
            return
        self.keep_research_partial(verification, criteria, {row["id"] for row in evidence})
        await self.checkpoint(self.controller)

    async def save_research_observation(self, observation, step_id, controller, *, persist=True):
        self.memory["current_stage"] = "extracting_evidence"
        entities = comparison_entities(self.objective, self.memory["planning"]["plan"]["intent"].get("entities", []))
        criteria = [*self.verification_criteria(), *self.research_dimensions()]
        store = self.memory["evidence"]
        title_supported = not self.title_lookup_mode or any(
            concepts(self.objective) <= concepts(title)
            for title in [observation.get("title", ""), *observation.get("headings", [])[:1]]
        )
        discovery = list(dict.fromkeys((self.objective, *criteria)))
        allowed = source_scope.observe(self.memory, getattr(self, "factual_destination", None), observation)
        if allowed and title_supported and capture_evidence(observation, store, step_id, entities, discovery,
                            max_records=settings().agent_max_evidence_records):
            from .answer_scope import observed_coverage
            self.memory["research_coverage"] = observed_coverage(
                self.memory["planning"].get("specification", {}), store, entities, criteria
            )
            self.memory.setdefault("first_evidence_at", time.time())
        self.memory["page_relevance"] = observation.get("relevance", {})
        metrics = self.memory.setdefault("observation_telemetry", {"observations": 0, "cache_hits": 0, "raw_chars": 0, "compact_chars": 0})
        metrics["observations"] += 1
        metrics["cache_hits"] += bool(observation.get("observation_metrics", {}).get("evidence_cache_hit"))
        metrics["raw_chars"] += len(json.dumps(observation, ensure_ascii=False))
        metrics["compact_chars"] += len(json.dumps(self.research_model_page(observation), ensure_ascii=False))
        history = self.memory.setdefault("research_destinations", {})
        history[destination_key(observation["url"])] = len(store)
        if len(history) > 100:
            history.pop(next(iter(history)))
        if persist:
            await self.checkpoint(controller)

    def record_semantic_attempt(self, key):
        entries = self.memory.setdefault("semantic_attempts", {})
        entries[key] = entries.get(key, 0) + 1
        if len(entries) > 64:
            entries.pop(next(iter(entries)))

    def context_memory(self, observation, plan):
        from .context import retrieve_evidence

        phase = next((step["description"] for step in plan.get("subtasks", [])
                      if step["id"] == plan.get("active_subtask")), "")
        return {
            "policy_restriction_count": len(self.memory.get("policy_restrictions", {})),
            "visited_urls": self.memory["visited_urls"][-30:],
            "evidence": retrieve_evidence(self.memory["evidence"], self.objective, observation, phase=phase,
                                          exact=getattr(self, "research_mode", False)),
            "failures": self.memory["failures"][-6:],
            "answers": self.memory["answers"][-3:],
            "recent_actions": self.memory["recent_actions"][-6:],
            "summary": self.memory.get("summary", []),
            **({"verification_feedback": self.memory["verification_feedback"]}
               if "verification_feedback" in self.memory else {}),
            **({"research_coverage": self.memory["research_coverage"]} if "research_coverage" in self.memory else {}),
        }

    def verification_criteria(self):
        spec = self.memory.get("planning", {}).get("specification", {})
        return list(dict.fromkeys(self.options["success_criteria"] + spec.get("constraints", [])))

    def planning_context(self):
        from .planning import context

        return context(self.memory["planning"])

    def artifact_verification_context(self):
        state = self.memory.get("planning", {})
        if state.get("specification", {}).get("output_format") not in {"csv", "json"}:
            return None
        from ..db import DatasetExport, ExtractedRecord

        # Verify the entire exported record scope, never a sample presented as all
        # records. Oversized semantic verification fails rather than omitting rows.
        self.dataset_count()
        with transaction() as session:
            job = owned_job(session, self.id, self.token)
            artifact = session.get(DatasetExport, self.id)
            source_scope = job.execution_state.get("agent_record_scope", {})
            scope = artifact.options.get("selected_record_hashes", source_scope) if artifact else source_scope
            from ..extraction.exporter import checked_snapshot
            if (
                not artifact
                or not artifact.filename
                or artifact.format != state["specification"]["output_format"]
                or artifact.expires_at <= time.time()
                or not checked_snapshot(job, artifact, allow_legacy=True)
                or not scope
                or artifact.rows != len(scope)
                or artifact.options.get("source_record_hashes") != source_scope
                or not (settings().artifact_dir / "exports" / artifact.filename).is_file()
            ):
                raise ValueError("Requested export has not been produced with the verified task record scope")
            records, size = [], 0
            ids = artifact.options.get("selected_record_ids", list(scope))
            if len(ids) != len(scope) or set(ids) != set(scope) or any(
                source_scope.get(key) != value for key, value in scope.items()
            ):
                raise ValueError("Export selection differs from the verified task record scope")
            for start in range(0, len(ids), 500):
                found = {row.id: row for row in session.scalars(
                    select(ExtractedRecord)
                    .where(ExtractedRecord.dataset_id == artifact.dataset_id,
                           ExtractedRecord.id.in_(ids[start : start + 500]))
                    .order_by(ExtractedRecord.id)
                )}
                if any(key not in found for key in ids[start : start + 500]):
                    raise ValueError("Export records disappeared before semantic verification")
                for key in ids[start : start + 500]:
                    row = found[key]
                    if row.content_hash != scope[row.id]:
                        raise ValueError("Export records changed before semantic verification")
                    size += len(json.dumps(row.data, ensure_ascii=False))
                    if size > settings().ai_max_request_chars // 2:
                        raise ValueError(
                            "Complete artifact exceeds the semantic verification context budget; use a smaller task or export through the dataset interface"
                        )
                    records.append(row.data)
            if len(records) != artifact.rows:
                raise ValueError("Export records disappeared before semantic verification")
            return {
                "format": artifact.format,
                "rows": artifact.rows,
                "records": records,
                "instructions": "These are ALL exported task records. Verify requested filtering, exclusions, quantity and output requirements against these records as well as cited page evidence. Do not claim unverified artifact semantics.",
            }

    def dataset_count(self):
        if not self.snapshot.get("extraction"):
            return 0
        return self.dataset_review().count

    def dataset_review(self, final=False):
        from .dataset_review import inspect_dataset
        from .deliverables import requested_outputs

        request = requested_outputs(self.objective, self.options.get("success_criteria", ()))
        spec = self.memory.get("planning", {}).get("specification", {})
        with transaction() as session:
            job = owned_job(session, self.id, self.token)
            return inspect_dataset(session, job, request, final=final, output=self.memory.get("export_artifact"),
                                   requested_format=spec.get("output_format"), requested_query=self.options.get("dataset_query"))

    async def prepare_plan(self, observation, *, deterministic=False):
        from .planning import specification, initial_plan, needs_model_plan, accept_model_plan, evaluate, TaskPlan
        from .policy_memory import restrict_search_destinations

        expected = specification(
            self.objective, self.options["success_criteria"], self.options, self.snapshot["allowed_domains"]
        )
        restrict_search_destinations(self.memory, expected, observation)
        state = self.memory.get("planning")
        restoring = state is not None and not getattr(self, "_plan_checked", False)
        if state is None:
            state = initial_plan(expected, self.options["max_steps"], bool(self.snapshot.get("extraction")))
            self.memory["planning"] = state
        elif restoring:
            from .planning import restore_contract
            restore_contract(state, expected, self.options["max_steps"])
        self._plan_checked = True
        state["specification"] = expected
        route = self.memory.get("execution_route")
        if route:
            state["route"] = "structured_discovery" if self.memory.get("structured_capture") else route["name"]
            if route["name"] == "general":
                state["research_evidence_required"] = True
            if route.get("entity"):
                state["plan"]["intent"]["entities"] = [route["entity"].removeprefix("semantic:")]
        if getattr(self, "research_mode", False):
            state["research_evidence_required"] = True
            state["research_requirements"] = {
                "entities": comparison_entities(self.objective, state["plan"]["intent"].get("entities", [])),
                "criteria": list(dict.fromkeys([*self.verification_criteria(), *self.research_dimensions()])),
            }
        state["complex_plan"] = (len(self.evaluator.atoms) > 1 if expected.get("adaptive") else needs_model_plan(expected))
        if not state.get("initialized"):
            proposed = False
            if not deterministic and state["complex_plan"]:
                try:
                    draft = await self.ask_model(
                        "plan",
                        {
                            "objective": self.objective,
                            "task_specification": expected,
                            "execution_route": self.memory.get("execution_route"),
                            "current_page": {
                                "url": observation["url"],
                                "title": observation["title"],
                                "headings": observation["headings"],
                            },
                            "instructions": "Copy the primary objective exactly. Retain every explicit constraint. Propose pending subtasks with valid dependencies; never grant additional permissions or claim completed work.",
                            "seed_plan": state["plan"],
                            "semantic_controls": [
                                {k: e.get(k) for k in ("role", "name", "actionable", "context")}
                                for e in observation.get("elements", [])[:12]
                            ],
                            "active_dialogs": observation.get("dialogs", []),
                        },
                        TaskPlan,
                    )
                    accept_model_plan(state, draft, self.options["max_steps"])
                    proposed = True
                except (ModelDeadlineExceeded, ModelProvidersUnavailable):
                    raise
                except (ValueError, ModelError):
                    state["warnings"].append(
                        "Model decomposition unavailable or invalid; using disclosed conservative phases, not inferred task facts"
                    )
            if not proposed and getattr(self, "research_mode", False):
                from .planning import decompose_collection
                decompose_collection(state)
            state["initialized"] = True
        inventory = deterministic and not getattr(self, "research_mode", False)
        count = await database_call(self.dataset_count)
        if restoring:
            from .planning import reconcile_observations

            intact = False
            if self.memory.get("export_artifact") and self.snapshot.get("extraction") and count:
                try:
                    intact = bool(await database_call(self.artifact_verification_context))
                except ValueError:
                    # Discard stale progress. The writer independently checks
                    # the original receipt before any replay or new write.
                    intact = False
            if not intact:
                self.memory.pop("export_artifact", None)
            reconcile_observations(state, self.memory["evidence"], dataset_count=count, artifact=intact)
            if getattr(self, "research_mode", False):
                from .answer_scope import observed_coverage
                self.memory["research_coverage"] = observed_coverage(
                    expected, self.memory["evidence"], **state["research_requirements"]
                )
        evaluate(
            state, observation, self.memory["evidence"], count,
            bool(self.memory.get("export_artifact")),
            collection_complete=False if inventory else None,
            source_verified=bool(self.memory.get("directory", {}).get("source_relevance")) if inventory else None,
        )
        def persist():
            with transaction() as session:
                self._persist_memory(session, json.loads(json.dumps(self.memory)))

        await database_call(persist)

    async def export_dataset(self):
        from .planning import ready

        state = self.memory["planning"]
        if not any(n["kind"] == "export" for n in ready(state)):
            raise ValueError("Export dependencies are incomplete")
        snap = self.snapshot.get("extraction")
        if not snap or await database_call(self.dataset_count) < 1:
            raise ValueError("Extract valid structured records before export")
        if state["specification"]["output_format"] not in {"csv", "json"}:
            raise ValueError("Select an explicit JSON or CSV output format")
        from ..db import DatasetExport, ExtractionRun
        from ..extraction.exporter import bind_intent, export
        from ..concurrency import IOExecutor
        import threading

        def persist():
            with transaction() as session:
                job = owned_job(session, self.id, self.token, write=True)
                if job.snapshot.get("extraction") != snap:
                    raise ValueError("The authorized dataset changed before export")
                run = session.get(ExtractionRun, self.id)
                if run and (run.truncated or run.invalid_count):
                    raise ValueError(
                        "Structured capture is partial or invalid; resolve dataset diagnostics before claiming a complete export"
                    )
                artifact = session.get(DatasetExport, self.id)
                options = {
                    "columns": [], "include_revisions": False,
                    "source_record_hashes": job.execution_state.get("agent_record_scope", {}),
                    "query": self.options.get("dataset_query"),
                }
                if artifact is None:
                    artifact = DatasetExport(
                        job_id=self.id,
                        dataset_id=snap["dataset_id"],
                        format=state["specification"]["output_format"],
                        options=options,
                        expires_at=time.time() + settings().extraction_export_ttl_seconds,
                    )
                    bind_intent(job, artifact)
                    session.add(artifact)
                elif (artifact.format != state["specification"]["output_format"]
                      or artifact.dataset_id != snap["dataset_id"]
                      or any(artifact.options.get(k) != v for k, v in options.items())):
                    raise ValueError("Prior task export has a different selection")

        await database_call(persist)
        stop = threading.Event()
        async with IOExecutor(1) as executor:
            try:
                await executor.run(export, self.id, self.token, stop)
            finally:
                stop.set()
        self.memory["export_artifact"] = {
            "job_id": self.id,
            "format": state["specification"]["output_format"],
            "download_url": f"/api/extraction/exports/{self.id}/download",
        }
        return self.memory["export_artifact"]
