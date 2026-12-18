"""Read-only projections of the worker's published table reports.

Jobs, task details, activity history and realtime must agree. None of these
views publishes results, mutates a receipt or repairs damaged history.
"""

from sqlalchemy import and_, or_
from sqlalchemy.orm import load_only

from ..api_support import output
from ..db import AgentTask, Job
from ..jobs import TERMINAL
from .effects import uncertain
from .report_contract import compile_report
from .report_review import digest, source


def _table_task(task):
    memory = task.memory
    return ("report_capture" in memory or (memory.get("planning") or {}).get("route") == "report"
            or (memory.get("execution_route") or {}).get("name") == "report"
            or isinstance(task.result, dict) and "report" in task.result)


def _matches(job, task, receipt):
    """Check both halves of the published checkpoint, including partial deliveries."""
    from .claim_review import completion_digest
    from .outcomes import backed_by_capture, receipt_for
    from .reports import partial_matches

    result, memory = task.result, task.memory
    report, records = result["report"], result["structured_records"]
    required, checked, captures = report["requested"], memory["quantity_review"], memory["report_capture"]
    complete, partial = job.status == "completed", job.status == "failed"
    if (job.status not in {"failed", "completed"} or task.job_id != job.id or job.job_type != "agent"
            or result["partial"] is not partial or result["verification"]["complete"] is not complete
            or type(required) is not int or not isinstance(records, list) or not 1 <= required <= 250
            or len(records) > required or len(report["drafts"]) > len(records)
            or not isinstance(captures, list) or not 1 <= len(captures) <= 40
            # Honor the deployment ceiling, even for historical configurations.
            or sum(len(c["rows"]) + len(c["unresolved"]) for c in captures) > 10_000
            or not isinstance(result["evidence"], list) or len(result["evidence"]) > len(captures)
            or report["version"] != 1 or report["capture_digest"] != digest(captures)
            or [source(capture) for capture in captures] != memory["evidence"]):
        return False
    spec = memory["planning"]["specification"]
    if (spec["objective"] != task.objective
            or spec["success_criteria"] != list(task.options.get("success_criteria", ()))):
        return False
    if not complete:
        contract = compile_report(task.objective, task.options)
        if not contract or digest(result) != digest(memory["research_partial"]) or not partial_matches(contract, memory):
            return False
        # A fully disputed inventory can legitimately contain zero verified
        # rows. Keep that outcome distinct from a damaged publication.
        expected = receipt_for(task, job, result, publishable=False)
        return (expected["outcome"] == ("verified_partial" if records else "insufficient_evidence")
                and expected["verified_count"] == len(records) and digest(receipt) == digest(expected))
    expected = {"outcome": "verified_complete", "verified_count": required, "required_count": required, "missing": []}
    if (len(records) != required or memory.get("research_partial")
            or memory.get("completion_digest") != completion_digest(result)
            or digest(checked) != digest({**expected, "ready": True})
            or digest(receipt) != digest({**expected, "version": 1, "unit": "records"})):
        return False
    proofs = {entry["step_id"]: entry for entry in result["evidence"]}
    return all(backed_by_capture(row, proofs[row["step_id"]], memory["capture_receipts"]) for row in records)


def read(job, task):
    """Return visible result, progress and outcome. Treat a missing witness as unresolved."""
    receipt = (job.execution_state or {}).get("objective_outcome")
    if not task:
        return {}, {}, receipt
    if not _table_task(task):
        return task.result or {}, task.memory, receipt
    pending_effect = uncertain(job.execution_state or {})
    try:
        if not pending_effect and not (job.execution_state or {}).get("effect_ledger") and task.result and _matches(
                job, task, receipt):
            return task.result, task.memory, receipt
    except (KeyError, AttributeError, IndexError, TypeError, ValueError, OverflowError, RecursionError):
        pass
    if (task.result or job.status == "completed" or pending_effect
            or receipt is not None and (not isinstance(receipt, dict) or receipt.get("verified_count") != 0
                                         or receipt.get("outcome") in ("verified_complete", "verified_partial"))):
        receipt = {
            "version": 1, "outcome": "external_outcome_unknown" if pending_effect else "unresolved",
            "verified_count": 0, "required_count": None, "unit": "records",
            "missing": ["receipt" if pending_effect else "publication"],
        }
    progress = dict(task.memory)
    terminal = job.status in TERMINAL
    # Keep provisional progress and the durable audit trail separate. A
    # captured draft or quote is not a published result until adjudication.
    for key in ("completion_digest", "evidence", "research_partial"):
        progress.pop(key, None)
    if terminal:
        progress.pop("quantity_review", None)
    elif isinstance(review := progress.get("quantity_review"), dict):
        gaps = review.get("missing") if isinstance(review.get("missing"), list) else []
        progress["quantity_review"] = {**review, "outcome": "unresolved",
                                       "ready": False, "missing": [*gaps, "publication"]}
    if isinstance(actions := progress.get("recent_actions"), list):
        message = "Report withheld" if terminal else "Report pending publication"
        progress["recent_actions"] = [
            {**item, "outcome": message} if item.get("action") == "COMPLETE" else item
            for item in actions if isinstance(item, dict)
        ]
    return {}, progress, receipt


def step_output(job, task, row, *, result):
    """Expose the matching completion proposal only after publication."""
    from .claim_review import completion_digest

    decision = row.get("decision") if isinstance(row.get("decision"), dict) else {}
    outcome = row.get("outcome") if isinstance(row.get("outcome"), dict) else {}
    if "report" not in outcome and not (decision.get("decision") == "COMPLETE" and _table_task(task)):
        return row
    try:
        if (decision.get("decision") == "COMPLETE" and result.get("report") and result.get("partial") is False
                and job.status == "completed" and row["status"] == "succeeded" and row["job_id"] == task.job_id == job.id
                and completion_digest(outcome) == task.memory.get("completion_digest")):
            return row
    except (AttributeError, TypeError, ValueError, RecursionError):
        pass
    trace = {key: outcome[key] for key in ("trace", "traffic_kind", "decision_origin", "page_changed",
                                           "content_changed", "url_changed") if key in outcome}
    state = "withheld" if job.status in TERMINAL else "pending"
    return {**row, "decision": {**decision, "claims": []},
            "outcome": {**trace, "publication": state, "verification": {"complete": False}}}


def job_output(job, receipt):
    data = output(job)
    if receipt is not None:
        data["execution_state"] = {**data["execution_state"], "objective_outcome": receipt}
    return data


def jobs_with_reports(query):
    """Preserve pagination and SQL count. Ordinary jobs load no additional task payload."""
    table = or_(AgentTask.memory["execution_route"]["name"].as_string() == "report",
                AgentTask.memory["planning"]["route"].as_string() == "report",
                AgentTask.memory["report_capture"][0]["step_id"].as_string().is_not(None),
                AgentTask.result["report"]["version"].as_string().is_not(None))
    columns = load_only(AgentTask.job_id, AgentTask.memory, AgentTask.result, AgentTask.objective, AgentTask.options)
    return query.add_columns(AgentTask).outerjoin(
        AgentTask, and_(Job.job_type == "agent", AgentTask.job_id == Job.id, table),
    ).options(columns).execution_options(yield_per=2)


def job_summary(job, task):
    return job_output(job, read(job, task)[2])
