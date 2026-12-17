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
from ..jobs import owned_job
from ..security import PolicyError, normalize
from .discovery import form_forbidden


_MAX_RECEIPTS = 128
_MAX_BODY = 256 * 1024
_MUTATIONS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_ACTIVATIONS = frozenset({"CLICK", "PRESS_KEY"})
_UNCERTAIN_ACTIONS = _ACTIVATIONS | {"TYPE", "SEARCH", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}
# Only a directive in the user's submitted contract can authorize a write.
# A matching verb in a quotation, page, model rationale or memory cannot.
_DIRECTIVE = re.compile(
    r"(?:^|[.!?;,]\s+|\b(?:then|and|afterwards|finally)\s+)"
    r"(?:(?:please|kindly)\s+)?(?:(?:can|would|could)\s+you\s+)?"
    r"(?:(?:click|press|choose|select)\s+(?:the\s+)?)?"
    r"(submit|send|register|sign up|purchase|order|buy|pay|book|reserve|publish|post|upload|"
    r"cancel|remove|delete|approve|apply|enroll|subscribe|unsubscribe|"
    r"(?:create|update|edit|change|save|confirm|add)(?=\s+(?:[\w-]+\s+){0,3}"
    r"(?:account|subscription|profile|reservation|registration|transaction|purchase|booking|settings|order|cart|form)\b)|"
    r"complete(?=\s+(?:[\w-]+\s+){0,3}(?:registration|transaction|purchase|booking|order|enrollment|submission|form)\b))\b",
    re.I,
)
_DENIAL = re.compile(
    r"\b(?:read[- ]only|(?:do not|don't|must not|never|without|avoid|no|before|unless)\s+"
    r"(?:(?:ever|actually|explicitly|automatically|final|any|the)\s+){0,3}"
    r"(?:submi\w*|writ\w*|modif\w*|send\w*|sent|purchas\w*|sav\w*|confirm\w*|chang\w*|"
    r"delet\w*|post\w*|publish\w*|register\w*|book\w*|buy\w*|pay\w*|click\w*|contact\w*|approv\w*)|"
    r"drafts? only|(?:ask|check with) me (?:first|before)|requires? (?:my )?(?:consent|approval)|"
    r"(?:only )?(?:after|with|upon|pending|until|unless) (?:my |user |prior |explicit |further )*"
    r"(?:consent|confirmation|permission|approval|authorization|I (?:say|agree|approve|confirm)))\b", re.I,
)
_QUOTED = re.compile(r'''"[^"]*"|(?<!\w)'[^']*'(?!\w)|“[^”]*”|‘[^’]*’|\x60[^\x60]*\x60''')
_LOCAL = re.compile(
    r"\b(?:local|offline|drafts?|summar(?:y|ies)|reports?|rows?|columns?|spreadsheets?|"
    r"duplicates?|json|csv|export|results?|listings?|alphabetically|by date)\b", re.I,
)
_RISK = {
    "delete": {"remove", "delete", "erase"},
    "payment": {"buy", "pay", "purchase", "order", "checkout"},
    "send": {"send", "publish", "post", "upload"},
    "cancel": {"cancel", "unsubscribe"},
}


def requested_changes(task):
    """Conservative, single-use operations from the original user contract.

    Output instructions and quotes confer no access. Multiple occurrences
    of one operation are not independently addressable authorizations.
    """
    options = task.options
    criteria = options.get("success_criteria", [])
    objective = task.objective.casefold().replace("’", "'")
    if (form_forbidden(objective, criteria)
            or any(_DENIAL.search(text.replace("’", "'")) for text in (objective, *criteria))):
        return set()
    text = _QUOTED.sub(" ", objective)
    directives = set()
    for matched in _DIRECTIVE.finditer(text):
        verb = matched[1]
        clause = re.split(r"[.!?;,]|\b(?:then|and|afterwards|finally)\b", text[matched.end():], maxsplit=1)[0]
        if verb in {"send", "post", "publish", "upload"}:
            if verb == "send" and re.match(r"\s+me\b", clause):
                continue
        elif _LOCAL.search(clause) or "draft" in text:
            continue
        if verb == "order" and re.search(r"\bby\b", clause):
            continue
        directives.add(verb)
    return directives


def _write_scope(task, step, method, target):
    directives = requested_changes(task)
    if not directives:
        return False
    if method == "DELETE" and directives.isdisjoint(_RISK["delete"]):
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
    words = set(re.findall(r"[a-z]+", (control.get("name") or "").casefold()))
    if any(words & risk and not directives & risk for risk in _RISK.values()):
        return False
    if len(directives) > 1:
        choices = directives & words
        if len(choices) != 1:
            return False
        return next(iter(choices))
    return next(iter(directives))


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
                or receipt.get("status") not in ("in_flight", "confirmed")
                or type(receipt.get("step_id")) is not int or not isinstance(receipt.get("operation"), str)
                or receipt["status"] == "confirmed" and not _accepted(receipt.get("response"))):
            raise ValueError("Damaged external action receipt")
    return ledger


def summary(state):
    try:
        ledger = _ledger(state)
        confirmed = sum(e["status"] == "confirmed" for e in ledger.values())
        pending = len(ledger) - confirmed
        blocked = int(state.get("blocked_duplicate_effects", 0))
    except (AttributeError, ValueError, TypeError):
        confirmed, pending, blocked = 0, 1, 0
    return {"confirmed": confirmed, "uncertain": max(pending, int(bool((state or {}).get("uncertain_effect")))),
            "blocked_duplicates": blocked}


def uncertain(state):
    return bool(summary(state)["uncertain"])


def interrupted(state, last):
    return uncertain(state) or bool(
        last and (last.status == "executing" or (last.outcome or {}).get("uncertain_submission"))
        and (last.decision or {}).get("decision") in _UNCERTAIN_ACTIONS
    )


def check_receipts(session, job, task):
    """Compare durable, job-owned step outcomes with the single-use ledger."""
    if uncertain(job.execution_state):
        return False
    ledger = _ledger(job.execution_state)
    expected = requested_changes(task)
    if {row["operation"] for row in ledger.values()} != expected or len(ledger) != len(expected):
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
                or interaction.get("verified") is not True
                or interaction.get("write_response_status") != entry.get("response")
                or (step.decision or {}).get("decision") not in _ACTIVATIONS):
            return False
    return True


def reserve(job_id, token, step_id, method, url, content_type, body):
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
        job = owned_job(session, job_id, token, write=True)
        policy = get_policy(session)
        task = session.get(AgentTask, job_id)
        latest = session.scalar(select(AgentStep).where(AgentStep.job_id == job_id)
                                .order_by(AgentStep.number.desc()).limit(1))
        if (not task or job.job_type != "agent" or job.status != "running" or job.pause_requested
                or job.cancel_requested or not policy.enabled or policy.paused or policy.emergency_stop or "agent" in policy.disabled
                or job.website_id in policy.disabled_websites or task.pending_step_id is not None
                or not latest or latest.id != step_id or latest.status != "executing" or latest.approved is False
                or latest.decision.get("decision") == "PRESS_KEY" and task.mode == "assisted" and not latest.approved
                or not (operation := _write_scope(task, latest, method, target))):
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
            if job.lease_until <= time.time() or task.memory.get("adaptive_budget", {}).get("deadline", float("inf")) <= time.time():
                raise PolicyError("External action deadline reached")
            receipt = {"step_id": step_id, "operation": operation, "status": "in_flight", "started_at": time.time()}
            job.execution_state = {**state, "effect_ledger": {**ledger, key: receipt}}
            return key
    raise PolicyError("Repeated external action prevented")


def _accepted(code):
    return type(code) is int and 200 <= code < 300 and code != 202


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
    if (step.job_id != job.id or step.id != entry.get("step_id") or step.status != "executing"
            or entry.get("status") != "in_flight" or not _accepted(status) or interaction.get("verified") is not True):
        raise ValueError("External outcome not verified")
    complete = {**entry, "status": "confirmed", "response": status, "confirmed_at": time.time()}
    job.execution_state = {**state, "effect_ledger": {**ledger, key: complete}}
