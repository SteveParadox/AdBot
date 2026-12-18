"""Safe, actionable job failure summaries; retry advice never authorizes a write."""
from typing import Literal

from sqlalchemy import select
from .db import AgentStep, PageVisit


def diagnose(session, job, message, exception=None, *,
             lease_failure: Literal["uncertain_submission", "recovery_limit"] | None = None):
    from .agent.model import ModelContextExceeded

    last = session.scalar(select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number.desc()).limit(1))
    successful = session.scalar(select(AgentStep).where(AgentStep.job_id == job.id, AgentStep.status == "succeeded").order_by(AgentStep.number.desc()).limit(1))
    action = (last.decision or {}).get("decision") if last else None
    outcome = (last.outcome or {}) if last else {}
    # Match error text only. Trace timing fields are present for successful actions too.
    text = (message + " " + str(outcome.get("error") or "")).lower()
    timed_out = "duration" in text or "deadline" in text or "time budget" in text
    # A durable unresolved receipt can predate the last observed step.
    uncertain = lease_failure == "uncertain_submission" or bool(
        last and action in {"CLICK", "TYPE", "SEARCH", "PRESS_KEY", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}
        and (last.status == "executing" or "uncertain" in text or outcome.get("uncertain_submission"))
    )
    category, stage, recovery = "execution", "execution", "Inspect the job events and correct the failed operation before retrying."
    if uncertain:
        category, stage, recovery = "uncertain_submission", "interaction", "Check the destination for the action result before starting another task; do not replay automatically."
    elif lease_failure == "recovery_limit":
        stage = "worker_recovery"
        recovery = "Automatic recovery retries are exhausted. Check worker health and lease renewals before another attempt."
    elif "model-call budget" in text or "provider attempt budget" in text:
        category, stage, recovery = "model_call_budget", "model_request", "Inference admission limit reached; inspect provider failures and available partial evidence."
    elif "robots.txt unavailable" in text:
        category, stage, recovery = "navigation", "action_preflight", "Retry once the destination's robots.txt is reachable."
    elif "robots" in text or "allowlist" in text or "deterministic policy restriction" in text:
        category, stage, recovery = "policy_restriction", "action_preflight", "Choose another authorized source; do not retry the prohibited destination under unchanged policy."
    elif "token budget exhausted" in text:
        category, stage, recovery = "model_token_budget", "model_request", "Inspect estimated input, reserved output and the remaining task token budget."
    elif isinstance(exception, ModelContextExceeded) or "context window too small" in text:
        category, stage, recovery = "model_context_limit", "model_request", "Use a compatible provider context window or narrow the task context."
    elif "quota" in text or "429" in text or "throttl" in text:
        category, stage, recovery = "provider_throttling", "model_request", "Wait for the provider cooldown, then retry within the configured shared quota."
    elif exception is not None and type(exception).__module__ == "app.agent.model":
        category, stage, recovery = "provider_error", "model_request", "Check provider availability, credentials and model configuration before retrying."
    elif "could not be classified" in text:
        category, stage, recovery = "classification", "verification", "Review the unresolved listings and provider events before starting another run."
    elif (job.job_type == "export" or "export" in text) and not timed_out:
        category, stage, recovery = "export", "dataset_export", "Review export options and dataset changes; retry against a consistent dataset."
    elif "extract" in text or "dataset" in text or action == "EXTRACT_DATASET":
        category, stage, recovery = "extraction", "structured_capture", "Review extraction issues, required fields and selectors before retrying."
    elif "navigation" in text or "net::" in text or "goto" in text:
        category, stage, recovery = "navigation", "navigation", "Check the target URL, domain policy and proxy connectivity before retrying."
    elif timed_out:
        category, stage, recovery = "timeout", "execution", "Review slow operations and task limits before starting a new run."
    elif "browser" in text:
        category, stage, recovery = "browser", "browser_runtime", "Check installed browser binaries and available resources before retrying."
    elif "initialization" in text:
        category, stage, recovery = "configuration", "initialization", "Check job configuration and the encrypted session key."
    workflow_steps = job.snapshot.get("workflow", {}).get("steps", [])
    if job.job_type == "workflow" and 0 < job.action_index <= len(workflow_steps):
        last_success = {"action": workflow_steps[job.action_index - 1]["action"], "step": job.action_index}
    elif successful:
        last_success = {"action": (successful.decision or {}).get("decision"), "step": successful.number}
    else:
        visit = session.scalar(select(PageVisit).where(PageVisit.job_id == job.id, PageVisit.error.is_(None)).order_by(PageVisit.id.desc()).limit(1))
        last_success = {"action": "NAVIGATE", "step": None} if visit and job.job_type != "agent" else None
    diagnostics = ({"request_component_bytes": exception.components}
                   if category == "model_context_limit" and isinstance(exception, ModelContextExceeded)
                   and exception.components else {})
    return {"category": category, "stage": stage, "last_successful_action": last_success,
            "retry_eligible": lease_failure is None and not uncertain and job.job_type in {"crawl", "export"},
            "suggested_recovery": recovery, "automatic_retry_scheduled": False, **diagnostics}
