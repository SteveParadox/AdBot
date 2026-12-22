"""Job-owned receipts for external browser actions.

Only the request boundary may reserve an effect. Confirmation belongs to
the transaction that records a successful step. An unresolved reservation
survives interruption and blocks *all* further writes within this objective.
No body, URL, credential or form value is persisted here.
"""
from hashlib import sha256
import json
import re
import time
from urllib.parse import parse_qsl, urlsplit

from sqlalchemy import select

from ..automation import get_policy
from ..db import AgentStep, AgentTask, transaction
from ..jobs import admission_deadline, owned_job
from ..security import PolicyError, normalize
from .effect_policy import control_operation, requested_changes
from .publication import commit_fence, lock_controls
from .submission_subject import verify_subject


_MAX_RECEIPTS = 128
_MAX_BODY = 256 * 1024
_MUTATIONS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_ACTIVATIONS = frozenset({"CLICK", "PRESS_KEY"})
_UNCERTAIN_ACTIONS = _ACTIVATIONS | {"TYPE", "SEARCH", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}


def _write_scope(task, step, method, target, field_key, content_type, body):
    directives = requested_changes(task)
    if not directives:
        return False
    if method == "DELETE" and "delete" not in directives:
        return False
    decision = step.decision or {}
    if (decision.get("decision") not in _ACTIVATIONS
            or (decision.get("decision") == "PRESS_KEY" and decision.get("key") not in {"Enter", "Space"})):
        return False
    element_id = (decision.get("target") or {}).get("element_id")
    controls = [item for item in step.observation.get("elements", []) if item.get("element_id") == element_id]
    if not element_id or len(controls) != 1:
        return False
    control = controls[0]
    if control.get("sensitive") or control.get("actionable") is not True or control.get("disabled"):
        return False
    form = control.get("form") or {}
    if form and form.get("method") != "GET":
        if form.get("method") != method or not form.get("action"):
            return False
        expected = urlsplit(normalize(form["action"]))
        if expected[:3] != target[:3] or sorted(parse_qsl(expected.query, keep_blank_values=True)) != sorted(
            parse_qsl(target.query, keep_blank_values=True, max_num_fields=64)
        ):
            return False
    else:
        # A script-driven click with no explicit form target has no grant
        # to mutate a second origin merely because it can be read.
        if urlsplit(normalize(step.observation["url"]))[:2] != target[:2]:
            return False
    operation = control_operation(control, directives)
    if operation:
        verify_subject(task.objective, step.observation["elements"], form, field_key, content_type, body)
    return operation


def _body_fingerprint(body, content_type):
    if not isinstance(body, bytes) or len(body) > _MAX_BODY:
        raise PolicyError("Unbounded browser submission")
    media = content_type.partition(";")[0].strip().lower()
    if media == "application/x-www-form-urlencoded":
        data = sorted(parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=256, errors="strict"))
    elif media == "application/json" or media.endswith("+json"):
        data = json.loads(body.decode())
    elif media in {"", "text/plain"}:
        return sha256(body).hexdigest()
    else:
        # File and arbitrary binary submissions have no supported contract.
        raise PolicyError("Unsupported submission format")
    return sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _ledger(state):
    ledger = state.get("effect_ledger", {})
    if not isinstance(ledger, dict) or len(ledger) > _MAX_RECEIPTS:
        raise ValueError("Invalid external action checkpoint")
    for key, receipt in ledger.items():
        if (not isinstance(receipt, dict) or not re.fullmatch(r"[a-f0-9]{64}", key)
                or receipt.get("status") not in ("reserved", "in_flight", "confirmed")
                or not _digest(receipt.get("grant"))
                or type(receipt.get("step_id")) is not int or not isinstance(receipt.get("operation"), str)
                or receipt["status"] == "confirmed" and (
                    not _accepted(receipt.get("response")) or not _digest(receipt.get("confirmation_digest")))):
            raise ValueError("Damaged external action receipt")
    return ledger


def summary(state):
    try:
        ledger = _ledger(state)
        confirmed = sum(e["status"] == "confirmed" for e in ledger.values())
        pending = len(ledger) - confirmed
        blocked = state.get("blocked_duplicate_effects", 0)
        if type(blocked) is not int or blocked < 0:
            raise ValueError("Invalid duplicate effect count")
        pending = max(pending, int(bool(state.get("uncertain_effect"))))
    except (AttributeError, ValueError, TypeError):
        confirmed, pending, blocked = 0, 1, 0
    return {"confirmed": confirmed, "uncertain": pending,
            "blocked_duplicates": blocked}


def uncertain(state):
    return bool(summary(state)["uncertain"])


def interrupted(state, last):
    return uncertain(state) or bool(
        last and (last.status == "executing" or (last.outcome or {}).get("uncertain_submission"))
        and (last.decision or {}).get("decision") in _UNCERTAIN_ACTIONS
    )


def covers_operations(ledger, task):
    """Each requested operation needs a distinct ledger entry and step."""
    expected = requested_changes(task)
    return (len(ledger) == len(expected) == len({entry["step_id"] for entry in ledger.values()})
            and {entry["operation"] for entry in ledger.values()} == expected)


def check_receipts(session, job, task):
    """Compare durable, job-owned step outcomes with the single-use ledger."""
    if uncertain(job.execution_state):
        return False
    ledger = _ledger(job.execution_state)
    if not covers_operations(ledger, task):
        return False
    if not ledger:
        return True
    ids = [row["step_id"] for row in ledger.values()]
    steps = {s.id: s for s in session.scalars(select(AgentStep).where(
        AgentStep.job_id == job.id, AgentStep.id.in_(ids),
    ))}
    if len(steps) != len(ledger):
        return False
    for entry in ledger.values():
        step = steps[entry["step_id"]]
        interaction = (step.outcome or {}).get("interaction") or {}
        if (step.status != "succeeded" or entry["status"] != "confirmed"
                or step.approved is False or entry["grant"] != _grant(task, step)
                or interaction.get("verified") is not True
                or interaction.get("write_response_status") != entry.get("response")
                or interaction.get("confirmed_operation") != entry["operation"]
                or interaction.get("confirmation_digest") != entry.get("confirmation_digest")
                or (step.decision or {}).get("decision") not in _ACTIVATIONS):
            return False
    return True


def _active(session, job_id, token, step_id):
    lock_controls(session)
    job = owned_job(session, job_id, token, write=True)
    deadline = admission_deadline(session, job)
    policy = get_policy(session)
    task = session.get(AgentTask, job_id)
    latest = session.scalar(select(AgentStep).where(AgentStep.job_id == job_id)
                            .order_by(AgentStep.number.desc()).limit(1))
    if (not task or job.job_type != "agent" or job.status != "running" or job.pause_requested
            or job.cancel_requested or not policy.enabled or policy.paused or policy.emergency_stop or "agent" in policy.disabled
            or job.website_id in policy.disabled_websites or task.pending_step_id is not None
            or not latest or latest.id != step_id or latest.status != "executing" or latest.approved is False
            or latest.decision.get("decision") == "PRESS_KEY" and task.mode == "assisted" and not latest.approved):
        raise PolicyError("No current external action authorization")
    deadline = min(deadline, task.memory.get("adaptive_budget", {}).get("deadline", float("inf")))
    if deadline <= time.time():
        raise PolicyError("External action deadline reached")
    return job, task, latest, deadline


def _grant(task, step):
    # The reserved control, decision and original contract are immutable.
    proof = [task.objective, task.options, task.mode, step.decision, step.observation.get("url"),
             step.observation.get("elements"), step.approved]
    return sha256(json.dumps(proof, sort_keys=True, allow_nan=False).encode()).hexdigest()


def handoff(job_id, token, step_id, key):
    """Single-use dispatch point. Recheck revocation after reserving the receipt.

    A revocation committed before this transaction wins. Once handed over,
    a network request cannot reliably be recalled. Keep that outcome unknown
    until both its response and the observed UI result are committed.
    """
    with transaction() as session:
        job, task, latest, deadline = _active(session, job_id, token, step_id)
        state = job.execution_state
        ledger = _ledger(state)
        entry = ledger.get(key, {})
        if (entry.get("status") != "reserved" or entry["step_id"] != latest.id
                or entry.get("grant") != _grant(task, latest) or state.get("uncertain_effect")
                or any(row["status"] != "confirmed" for ident, row in ledger.items() if ident != key)):
            raise PolicyError("External action no longer matches the authorized step")
        entry = {**entry, "status": "in_flight", "dispatched_at": time.time()}
        job.execution_state = {**state, "effect_ledger": {**ledger, key: entry}}
        commit_fence(session, deadline)
        return entry["operation"]


def reserve(job_id, token, step_id, method, url, content_type, body, field_key=None):
    """Commit before handoff. Race losers have no grant, even in another worker."""
    if method not in _MUTATIONS or type(step_id) is not int:
        raise PolicyError("No active browser submission")
    target = urlsplit(normalize(url))
    payload = _body_fingerprint(body, content_type)
    # An endpoint with reordered form parameters, URL parameters or an
    # object with reordered keys identifies the same operation.
    scope = [job_id, method, *target[:3], sorted(parse_qsl(target.query, keep_blank_values=True, max_num_fields=64)), payload]
    key = sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    with transaction() as session:
        job, task, latest, deadline = _active(session, job_id, token, step_id)
        operation = _write_scope(task, latest, method, target, field_key, content_type, body)
        if not operation:
            raise PolicyError("No current external action authorization")
        state = job.execution_state
        ledger = _ledger(state)
        # A changed payload during an unresolved request still fails the
        # reconciliation gate. Count it as a duplicate only after confirmation.
        if key in ledger or any(row["step_id"] == step_id or (
                row["status"] == "confirmed" and row["operation"] == operation
        ) for row in ledger.values()):
            job.execution_state = {**state, "blocked_duplicate_effects": min(
                10000, state.get("blocked_duplicate_effects", 0) + 1)}
        else:
            if uncertain(state) or len(ledger) >= _MAX_RECEIPTS:
                raise PolicyError("External action needs reconciliation")
            receipt = {"step_id": step_id, "operation": operation, "status": "reserved",
                       "grant": _grant(task, latest), "started_at": time.time()}
            job.execution_state = {**state, "effect_ledger": {**ledger, key: receipt}}
            commit_fence(session, deadline)
            return key
    raise PolicyError("Repeated external action prevented")


def _accepted(code):
    return type(code) is int and 200 <= code < 300 and code != 202


def _digest(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value))


def reconcile(job, step, key, interaction):
    """Run under the same lease lock and SQL commit as the successful step."""
    state = job.execution_state
    if not key:
        if uncertain(state):
            raise ValueError("A prior external action is unresolved")
        return
    ledger = _ledger(state)
    entry = ledger.get(key) or {}
    status = interaction.get("write_response_status")
    proof = interaction.get("confirmation_digest")
    if (step.job_id != job.id or step.id != entry.get("step_id") or step.status != "executing"
            or entry.get("status") != "in_flight" or not _accepted(status) or not _digest(proof)
            or interaction.get("confirmed_operation") != entry["operation"] or interaction.get("verified") is not True):
        raise ValueError("External outcome not verified")
    complete = {**entry, "status": "confirmed", "response": status, "confirmed_at": time.time(), "confirmation_digest": proof}
    job.execution_state = {**state, "effect_ledger": {**ledger, key: complete}}
