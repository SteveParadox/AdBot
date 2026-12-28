"""Tie-breaking on a live inventory using a reviewed investigation method.

Only the structural method can cross tasks. Rebind every example, decision
and destination from the current worker's own inventory.
"""

from __future__ import annotations

import time

from sqlalchemy.exc import SQLAlchemyError

from ...cognition.skills import ordering
from ...db import AgentTask, Job, Session
from . import samples, transfer
from .logic import fingerprint

REASONS = {
    "collecting", "incompatible", "changed", "no_review", "no_contrast", "unchanged",
    "selected", "confirmed", "adverse", "cost", "uncertain", "limit", "unavailable",
}


def progress(data):
    reason = data["reason"]
    trials = data["trials"]
    version = data.get("version")
    if (
        reason not in REASONS or len(trials) > ordering.MAX_SUGGESTIONS
        or version is not None and (type(version) is not int or version < 1)
    ):
        raise ValueError("Malformed ordering history")
    return dict(
        reason=reason, version=version, suggested=len(trials),
        positive=sum(t.get("outcome") == "match" for t in trials),
        negative=sum(t.get("outcome") == "nonmatch" for t in trials),
    )


def _pin(row):
    # Keep neither the skill payload nor a foreign episode in task state.
    return fingerprint([row.skill_id, row.digest, row.version, row.revision, row.reviewed_at])


def _lookup(runner, shape):
    with Session() as db:
        job = db.get(Job, runner.id)
        task = db.get(AgentTask, runner.id)
        if (
            not job or not task or job.lease_token != runner.token or job.lease_until <= time.time()
            or (job.owner, job.website_id) != (runner.memory_owner, runner.memory_namespace)
            or job.snapshot != runner.snapshot
        ):
            return None
        row = ordering.active(db, job, task, shape)
        return (_pin(row), row.version) if row else None


def _inspect(book, scope, filters, subject, card, now):
    row = book.state["records"][subject]
    return samples.observation(scope, book.spec, filters, card, book.items[subject], row, now)


def _evaluate(runner, book, scope, history, step, capacity, started, direct_us):
    spec = book.spec
    filters = samples.requirements(spec)
    n = len(book.items)

    def stop(reason):
        history.update(reason=reason, stopped=True)
        return None

    if (
        not filters or not spec.minimum or spec.exhaustive or spec.roles()["optional"]
        or not ordering.MIN_RECORDS <= n <= ordering.MAX_RECORDS
        or runner.options.get("adaptive_advice") or book.state["issues"]
        or len(book.state["pages"]) != 1
    ):
        return stop("incompatible")
    k = n // 3
    linked = sorted((p[-1][0].step, name) for name, p in book.items.items() if len(p) == 2)
    if len(linked) < k:
        return None
    cards = {name: samples.summary(name, parts) for name, parts in book.items.items()}
    if not all(cards.values()):
        return stop("uncertain")
    source = fingerprint([(c.digest, book.items[name][0][1]["binding"]) for name, c in cards.items()])
    if history.setdefault("source", source) != source:
        return stop("changed")
    now = int(time.time())
    trials = history["trials"]
    if trials and "outcome" not in trials[-1]:
        recent = trials[-1]
        _, name = linked[-1]
        if cards[name].digest != recent["card"]:
            return stop("changed")
        result = _inspect(book, scope, filters, name, cards[name], now)
        recent["outcome"] = result.value if result else "unknown"
        if not result or not result.positive:
            return stop("adverse" if result else "uncertain")
        history["reason"] = "confirmed"
    if capacity <= 0 or book.propose(runner.memory) is None:
        return None
    if len(trials) >= ordering.MAX_SUGGESTIONS:
        return stop("limit")
    leads = book.available(runner.memory)
    if len(leads) < 2 or not all(v.subject for v in leads):
        return None
    score = max(book.priority(v) for v in leads)
    pool = [v for v in leads if book.priority(v) == score]
    if len(pool) < 2:
        return None
    anchors = []
    for _, name in linked[:k]:
        c = cards[name]
        proof = _inspect(book, scope, filters, name, c, now)
        if not proof:
            return stop("uncertain")
        anchors.append((c, proof))
    reference = fingerprint([(c.digest, y.references, y.value, y.at) for c, y in anchors])
    if history.setdefault("current", reference) != reference:
        return stop("changed")
    shape = transfer.structure(spec)
    reviewed = _lookup(runner, shape)
    if not reviewed:
        return stop("no_review")
    pin, version = reviewed
    if history.setdefault("pin", pin) != pin:
        return stop("changed")
    history["version"] = version
    local = [cards[v.subject] for v in pool]
    order = transfer.rank(scope, spec, shape, anchors, local, now=now)
    if not order:
        return stop("no_contrast")
    index = order[0]
    if not direct_us or (time.perf_counter_ns() - started) // 1000 >= direct_us:
        return stop("cost")
    if index == 0:
        history["reason"] = "unchanged"
        return None
    selected = pool[index]
    history["reason"] = "selected"
    trials.append(dict(step=step, card=local[index].digest, target=fingerprint(selected.url)))
    return selected


def advise(runner, book, scope, state, step, capacity, direct_us):
    history = state.setdefault("experience", {"reason": "collecting", "trials": []})
    if history.get("stopped"):
        return None
    if state["mode"] != "direct" or state["reason"] != "small":
        history.update(reason="incompatible", stopped=True)
        return None
    started = time.perf_counter_ns()
    try:
        # Include all previous attempts, handoffs and revalidations. A
        # confirmation can still be recorded when no new probe is justified.
        allowance = direct_us - state["elapsed_us"] if direct_us else 0
        if (direct_us or history.get("version")) and allowance <= 0 and not (history["trials"] and "outcome" not in history["trials"][-1]):
            history.update(reason="cost", stopped=True)
            return None
        return _evaluate(runner, book, scope, history, step, capacity, started, allowance)
    except (*ordering.BROKEN, SQLAlchemyError):
        history.update(reason="unavailable", stopped=True)
        return None


def _check(db, job, runner, history):
    task = db.get(AgentTask, job.id)
    row = ordering.active(db, job, task, transfer.structure(runner.evaluator), lock=True)
    if not row or _pin(row) != history["pin"]:
        raise InterruptedError("Reviewed reading strategy is no longer available")
    return row


def _observations(db, job, runner, end):
    """Cover the current anchors through the selected step, including under recovery."""
    from sqlalchemy import select
    from ...db import AgentStep, PageVisit
    from .inventory import Sheet, check_visit
    from .learning import MAX_AGE
    from .read_scope import check_review

    try:
        if not 1 <= end <= ordering.MAX_RECORDS + 1:
            raise ValueError("Observation limit")
        steps = db.scalars(select(AgentStep).where(
            AgentStep.job_id == job.id, AgentStep.number <= end,
        ).order_by(AgentStep.number).limit(end + 1)).all()
        ids = {s.observation["visit_id"] for s in steps}
        visits = {v.id: v for v in db.scalars(select(PageVisit).where(
            PageVisit.job_id == job.id, PageVisit.id.in_(ids)
        ))}
        if len(steps) != end or len(ids) != end:
            raise ValueError("Changed sequence")
        now = time.time()
        receipts = []
        for number, s in enumerate(steps, 1):
            check_visit(s, visits[s.observation["visit_id"]], now)
            sheet = Sheet.from_step(s.id, s.observation, runner.evaluator.identity)
            if s.number != number or not sheet.usable or not 0 <= int(now) - sheet.at <= MAX_AGE:
                raise ValueError("Expired reading")
            row = [s.id, s.number, s.created_at, s.observation["observation_seal"]]
            if number < end:
                if s.status != "succeeded" or (s.decision or {}).get("decision") != "NAVIGATE":
                    raise ValueError("Incomplete prior read")
                check_review(job, s, runner.mode)
                row.extend([s.decision, s.outcome, s.approved, s.user_answer])
            receipts.append(row)
        return fingerprint(receipts)
    except ordering.BROKEN as exc:
        raise InterruptedError("A current observation is missing or changed") from exc


def checkpoint(db, job, runner, state, book):
    history = state.get("experience")
    runner.ordering_pending = None
    if not history or history.get("reason") != "selected":
        return
    pending = history["trials"][-1]
    if pending["step"] != job.execution_state["observed_steps"] or not samples.confirm(db, job, book, time.time()):
        raise InterruptedError("The proposed order lacks current observation receipts")
    pending["binding"] = _observations(db, job, runner, pending["step"])
    row = _check(db, job, runner, history)
    row.uses += 1
    runner.ordering_pending = fingerprint([history["pin"], pending])


def dispatch(db, job, runner, step):
    """An approved order never substitutes for the normal observation and read ticket."""
    from .priority import _context, _seal

    if runner.options.get("adaptive_experience") != "consult":
        return
    start = time.perf_counter_ns()
    raw = job.execution_state.get("reading_experiment")
    if not isinstance(raw, dict):
        raise InterruptedError("Missing reading history")
    scope = _context(job, runner.evaluator.identity)
    state = {k: v for k, v in raw.items() if k != "seal"}
    if raw.get("seal") != _seal(scope, state) or step.number not in state.get("consulted_steps", []):
        raise InterruptedError("Invalid reading history")
    history = state.get("experience") or {}
    trials = history.get("trials") or []
    pending = next((t for t in trials if t["step"] == step.number), None)
    tag = getattr(runner, "ordering_pending", None)
    if pending is None and tag is None:
        return
    if (
        not pending or pending["target"] != fingerprint(step.decision["url"])
        or pending.get("binding") != _observations(db, job, runner, step.number)
        or (step.status != "succeeded" and tag != fingerprint([history["pin"], pending]))
    ):
        raise InterruptedError("Reading strategy changed after selection")
    _check(db, job, runner, history)
    state["elapsed_us"] += (time.perf_counter_ns() - start) // 1000
    job.execution_state = {**job.execution_state, "reading_experiment": dict(state, seal=_seal(scope, state))}
