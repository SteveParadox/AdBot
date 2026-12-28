"""Task-local ordering of already eligible reads. Never approve or write.

Training is disposable. Only selection and verification receipts survive.
On a new worker the authoritative inputs are freshly replayed SQL observations.
"""

from __future__ import annotations

from dataclasses import asdict, astuple, dataclass
from statistics import median
import time

from ...config import settings
from . import learning, samples
from .limits import can_research
from .logic import fingerprint
from .reasoning import REVISION as READING

LIMIT = 64
MODES = ("direct", "sampling", "ranking", "demoted")
REASONS = (
    "no_amortization",
    "small",
    "capacity",
    "full_review",
    "investigate",
    "ineligible_structure",
    "insufficient_labels",
    "missing_membership",
    "no_expected_gain",
    "uncertain",
    "adverse_ordering",
    "stale_scope",
    "changed_evidence",
    "budget",
    "operator_disabled",
    "pilot",
    "expected_gain",
    "unavailable",
)


def _seal(scope, data):
    return fingerprint([astuple(scope), data])


def _context(job, goal):
    return learning.Cohort(
        job.owner,
        job.website_id,
        job.id,
        goal,
        fingerprint([job.snapshot, job.payload_hash, READING, samples.VERIFIER]),
    )


def _status(state):
    receipts = state.get("observations", [])
    train = [it for it in receipts if it["type"] == "sample" and it["value"] in ("match", "nonmatch")]
    extra = {}
    if "experience" in state:
        from .experience import progress
        extra["experience"] = progress(state["experience"])
    return dict(
        **extra,
        mode=state["mode"],
        reason=state["reason"],
        support=len(train),
        positive=sum(y["value"] == "match" for y in train),
        negative=sum(y["value"] == "nonmatch" for y in train),
        read_checks=len(receipts),
        ranked=sum(y["type"] == "rank" for y in receipts),
        controls=sum(y["type"] == "spot" for y in receipts),
        supported_reads=sum(y["value"] == "match" for y in receipts),
        elapsed_us=state["elapsed_us"],
    )


def presentation(job, task):
    """An operator may see work counts. Neither training examples nor selection scores are exposed."""
    if task.options.get("adaptive_learning") is not True:
        return {}
    try:
        scope = _context(job, job.snapshot["evaluator_digest"])
        raw = job.execution_state["reading_experiment"]
        state = {k: v for k, v in raw.items() if k != "seal"}
        if (
            raw["seal"] != _seal(scope, state)
            or state["mode"] not in MODES
            or state["reason"] not in REASONS
            or type(state["elapsed_us"]) is not int
            or state["elapsed_us"] < 0
        ):
            return {}
        status = _status(state)
        if task.options.get("adaptive_experience") == "record" and job.status == "completed":
            saved = job.execution_state.get("comparison_record")
            status["recorded"] = saved if saved in ("episode", "proposed") else "skipped"
        return {"learning": status}
    except (TypeError, KeyError, ValueError, AttributeError):
        return {}


def _retire(state, reason):
    """Old conclusions retain their own evidence. Requeue using the current direct policy."""
    state.update(mode="demoted", reason=reason)
    state["affected"] = [c["card"] for c in state["selections"] if c["type"] == "rank"]
    return None


def _refresh(scope, book, state, filters, cards, now):
    pairs = []
    observations = []
    names = {c.digest: name for name, c in cards.items()}
    cache = getattr(book, "_training_checks", {})
    checked = {}
    for position, selection in enumerate(state["selections"]):
        digest = selection["card"]
        if digest not in names:
            return None
        name = names[digest]
        c = cards[name]
        parts = book.items[name]
        if len(parts) != 2:
            return None
        record = book.state["records"][name]
        if now - c.at > learning.MAX_AGE or now < c.at:
            return None
        # The SQL comparison precedes every invocation. Keep at most LIMIT
        # proven observations in this worker, never on the task checkpoint.
        key = fingerprint(
            [
                astuple(scope),
                samples.VERIFIER,
                now // 86400,
                digest,
                [(s.step, s.at, s.url, s.read["render"], r["binding"]) for s, r in parts],
                record.get("classification"),
                record.get("limitation"),
                record.get("decision"),
            ]
        )
        proof = cache[key] if key in cache else samples.observation(scope, book.spec, filters, c, parts, record, now)
        checked[key] = proof
        if proof:
            if proof.subtask != "observed_fields":
                return None
            proof.validate(scope, c, now)
            if selection["type"] == "sample":
                pairs.append((c, proof))
        evidence = dict(
            type=selection["type"],
            card=digest,
            value=proof.value if proof else "unknown",
            verifier=samples.VERIFIER,
            basis=proof.basis if proof else "unresolved",
            subtask="observed_fields",
            at=parts[-1][0].at,
            uncertain=not proof,
            evaluator=scope.evaluator,
            references=list(proof.references) if proof else [],
            detail=parts[-1][0].step,
            evidence=fingerprint([row["binding"] for _, row in parts]),
        )
        if position < len(state["observations"]) and evidence != state["observations"][position]:
            return None
        observations.append(evidence)
    state["observations"] = observations
    book._training_checks = checked
    return pairs


def _scarcity(book, state, cards, filters):
    """Explain repeated evidence gaps without converting them to examples."""
    from .logic import Status

    names = {c.digest: name for name, c in cards.items()}
    targets = [n for n in book.spec.atoms if book.spec.nodes[n].kind == "target"]
    receipts = [r for r in state["observations"] if r["type"] == "sample"]
    gaps = 0
    for receipt in receipts:
        if not receipt["uncertain"]:
            continue
        name = names[receipt["card"]]
        decision = book.state["records"][name].get("decision") or {}
        findings = {f["node"]: f["status"] for f in decision.get("findings", ())}
        if (
            targets and all(findings.get(i) == Status.UNKNOWN for i in targets)
            and all(findings.get(i) in (Status.SUPPORTED, Status.CONTRADICTED) for i, _, _ in filters)
            and samples.measure(filters, book.items[name][-1][1])
        ):
            gaps += 1
    if gaps >= 2 and gaps * 2 > len(receipts):
        return "missing_membership"
    return "insufficient_labels"


def _pair_advantage(p, auc):
    return 2 * p * (1 - p) * max(0.0, (auc or 0) - 0.5)


def _forecast(pairs, remaining, pilot, *, elapsed_us, direct_us):
    """Estimate incremental work in microseconds using the actually observed pilot.

    Compare leave-one-out prototype rankings with chance on the pilot.
    This biased cost forecast cannot validate a model or skip a read.
    """
    positive = sum(y.positive for _, y in pairs)
    if min(positive, len(pairs) - positive) < 2 or len(pairs) < max(4, pilot * 3 // 4):
        return None
    # Leave out the candidate itself. No promotion based on these correlated rows.
    votes = []
    for i, (sample, proof) in enumerate(pairs):
        rest = pairs[:i] + pairs[i + 1 :]
        yes, no = (learning._centroid(c for c, y in rest if y.positive == flag) for flag in (True, False))
        votes.append((learning._dot(sample.vector, yes) - learning._dot(sample.vector, no), proof.positive))
    auc = learning.concordance([v for v, _ in votes], [y for _, y in votes])
    # Forecast only useful results within a scarce prefix. On a pair of
    # unseen candidates, the chance they differ is 2p(1-p). When they
    # differ the expected incremental hits are AUC - 1/2. Convert to
    # equivalent direct reads at the observed rate p. Each prioritized
    # read can choose from a fresh pair, as the pool has at least 200 rows.
    # Controls consume resources, with no forecast benefit assigned.
    m = min(max(0, remaining), LIMIT - pilot)
    observations = m // 4
    incremental = elapsed_us * (1 + (m + observations) / pilot)
    p = positive / len(pairs)
    hits = max(0, m - observations) * _pair_advantage(p, auc)
    saved = hits * direct_us / p
    return dict(
        pilot_auc=round(auc, 6),
        observed_rate=round(p, 6),
        expected_additional_hits=round(hits, 6),
        direct_us=direct_us,
        checks=observations,
        extra_us=round(incremental),
        potential_us=round(saved),
        favorable=saved > incremental,
    )


def _warning(state):
    """Prequential loss on later detail reads. A signal can only stop reuse."""
    recent = [r for r in state["observations"] if r["type"] != "sample"][-12:]
    if len(recent) >= 4 and sum(r["uncertain"] for r in recent) * 2 >= len(recent):
        return "uncertain"
    top = [r["value"] == "match" for r in recent if r["type"] == "rank" and not r["uncertain"]]
    control = [r["value"] == "match" for r in recent if r["type"] == "spot" and not r["uncertain"]]
    if len(top) >= 3 and (not any(top[-3:]) or control and sum(control) / len(control) > sum(top) / len(top) + 0.05):
        return "adverse_ordering"
    return None


def _direct_cost(book):
    # The runtime measures admitted read duration independently of a
    # supervisor holding an approval or a lease being lost.
    samples = getattr(book, "_active_read_us", ())
    if len(samples) >= 3:
        return round(median(samples))
    navigation = getattr(book, "_read_times_us", ())
    # A restart or a held review can make elapsed wall time a poor
    # estimate. If no actual durations survive, do not infer savings.
    return round(median(navigation)) if navigation else 0


def advise(scope, book, state, leads, *, step, capacity, now):
    """Compute the next index in a bounded inventory from scratch."""
    spec = book.spec
    candidates = len(book.items)
    filters = samples.requirements(spec)
    if "estimate" not in state:
        estimate = learning.estimate(candidates, capacity, exhaustive=spec.exhaustive)
        state.update(estimate=asdict(estimate), reason=estimate.reason)
        if estimate.reason != "investigate":
            return None
        if not filters or len(leads) != candidates or not all(lead.subject for lead in leads):
            state.update(reason="ineligible_structure")
            return None
        state.update(mode="sampling", reason="pilot")
    if state["mode"] not in {"ranking", "sampling"}:
        return None
    if not filters or candidates > learning.MAX_ROWS or not all(lead.subject for lead in leads):
        return _retire(state, "changed_evidence")
    cards = {name: samples.summary(name, pieces) for name, pieces in book.items.items()}
    if any(c is None for c in cards.values()):
        return _retire(state, "ineligible_structure")
    source = fingerprint(
        [(c.digest, pieces[0][1]["binding"]) for c, pieces in zip(cards.values(), book.items.values())]
    )
    if state.setdefault("input", source) != source:
        return _retire(state, "changed_evidence")
    choices = state["selections"]
    pairs = _refresh(scope, book, state, filters, cards, now)
    if pairs is None:
        return _retire(state, "changed_evidence")
    if warning := _warning(state):
        return _retire(state, warning)
    # A window of data may share a page or presentation. Such observations
    # can stop this pilot. They can never count toward a promotion.
    if not leads or capacity <= 0:
        return None
    if len(choices) >= LIMIT:
        return _retire(state, "budget")
    highest = max(map(book.priority, leads))
    pool = [lead for lead in leads if book.priority(lead) == highest]
    if len(pool) < 2:
        return _retire(state, "no_amortization")
    local = [cards[lead.subject] for lead in pool]
    if len({c.digest for c in local}) != len(local):
        return _retire(state, "changed_evidence")
    pilot = state["estimate"]["acquisition"]
    n = len(choices)
    revision = None
    seed = int(fingerprint([scope.evaluator, scope.model, candidates])[:16], 16)
    if not n:
        # Preserve direct first choice.
        index, mechanism, role = 0, "direct", "sample"
    elif n < pilot:
        if n >= 4 and len(pairs) * 2 < n:
            return _retire(state, _scarcity(book, state, cards, filters))
        pick = learning.choose(scope, spec.instruction, local, pairs, policy="mixed", seed=seed, now=now)
        index, mechanism, role = pick.index, pick.mechanism, "sample"
    else:
        if "forecast" not in state:
            direct_us = _direct_cost(book)
            forecast = _forecast(pairs, capacity, pilot, elapsed_us=state["elapsed_us"], direct_us=direct_us)
            if not forecast:
                return _retire(state, _scarcity(book, state, cards, filters))
            state["forecast"] = forecast
            if not forecast["favorable"]:
                return _retire(state, "no_expected_gain")
            state.update(mode="ranking", reason="expected_gain")
        learner = learning.fit(scope, spec.instruction, pairs, method="prototype", now=now)
        revision = learner.revision
        if state.setdefault("revision", revision) != revision or learner.method == "direct":
            return _retire(state, "changed_evidence")
        order = learner.order(scope, spec.instruction, local, now=now)
        if (n - pilot) % 4 == 3:
            # Random exploration alternates the lower half and the full pool.
            band = order[len(order) // 2 :] if (n - pilot) % 8 == 3 else order
            draw = int(fingerprint([seed, n]), 16) % len(band)
            index, mechanism, role = band[draw], "random", "spot"
        else:
            index, mechanism, role = order[0], learner.method, "rank"
    choices.append(dict(type=role, step=step, mechanism=mechanism, revision=revision, card=local[index].digest))
    return pool[index]


@dataclass(frozen=True, slots=True)
class Previous:
    scope: learning.Cohort
    ledger: dict | None


def previous(job, runner):
    """Capture the prior receipts under the existing observation lease."""
    if not runner.options.get("adaptive_learning"):
        return None
    if (job.owner, job.website_id) != (runner.memory_owner, runner.memory_namespace):
        raise InterruptedError("Sampling scope changed")
    return Previous(_context(job, runner.evaluator.identity), job.execution_state.get("reading_experiment"))


def checkpoint(db, job, runner, pending):
    """Validate any sampled inputs against durable steps before use.

    The caller holds the normal checkpoint lock. No model or inference
    runs under it. The next read still goes through the live dispatch gate.
    """
    previous, book, state = pending
    if (
        _context(job, book.digest) != previous.scope
        or previous.ledger != job.execution_state.get("reading_experiment")
        or (job.owner, job.website_id) != (runner.memory_owner, runner.memory_namespace)
        or not runner.options.get("adaptive_learning")
    ):
        raise InterruptedError("Study changed during the read")
    if state["mode"] in {"sampling", "ranking"}:
        start = time.perf_counter_ns()
        if not samples.confirm(db, job, book, time.time()):
            raise InterruptedError("Sampling evidence no longer matches the stored observation")
        state["elapsed_us"] += (time.perf_counter_ns() - start) // 1000
        if not settings().adaptive_learning or not can_research(runner):
            raise InterruptedError("Learning is no longer authorized")
    if runner.options.get("adaptive_experience") == "consult":
        from . import experience

        start = time.perf_counter_ns()
        experience.checkpoint(db, job, runner, state, book)
        state["elapsed_us"] += (time.perf_counter_ns() - start) // 1000
    record = dict(state, seal=_seal(previous.scope, state))
    job.execution_state = {**job.execution_state, "reading_experiment": record}


def _candidate(runner, book, step, capacity, previous):
    start = time.perf_counter_ns()
    scope, saved = previous.scope, previous.ledger
    record = dict(mode="direct", reason="unavailable", observations=[], selections=[], elapsed_us=0)
    chosen = None
    if saved is not None:
        from copy import deepcopy

        candidate = deepcopy(saved) if isinstance(saved, dict) else {}
        if candidate.pop("seal", None) == _seal(scope, candidate):
            record = candidate
        else:
            _retire(record, "stale_scope")
    consult = runner.options.get("adaptive_experience") == "consult"
    if consult:
        if (
            type(step) is not int or step < 1 or (step > 1 and not saved)
            or record["reason"] == "stale_scope"
            or record.get("consulted_steps", []) != list(range(1, step))
        ):
            raise InterruptedError("Consultation history is missing or has changed")
        record.setdefault("consulted_steps", []).append(step)
    if not settings().adaptive_learning or runner.options.get("learning_revision") != learning.REVISION:
        _retire(record, "operator_disabled")
    elif record["mode"] != "demoted":
        leads = book.available(runner.memory)
        if not consult and not saved and any(not lead.subject for lead in leads):
            return None, None
        if book.propose(runner.memory) is None:
            capacity = 0
        try:
            chosen = advise(scope, book, record, leads, step=step, capacity=capacity, now=int(time.time()))
            if chosen is None and runner.options.get("adaptive_experience") == "consult":
                from . import experience

                chosen = experience.advise(runner, book, scope, record, step, capacity, _direct_cost(book))
        except (ValueError, KeyError, TypeError, IndexError, ArithmeticError):
            _retire(record, "unavailable")
    record["elapsed_us"] += (time.perf_counter_ns() - start) // 1000
    return chosen, (previous, book, record)


def start_read(book):
    # Begin only after approval and any pre-dispatch pause. A restored
    # worker starts new measurements, never importing the original clock.
    book._active_read_started = time.monotonic_ns()


async def priority(runner, book, step, capacity, previous):
    import asyncio

    if previous is None or not can_research(runner):
        return None
    started = getattr(book, "_active_read_started", None)
    if started is not None:
        book._active_read_started = None
        elapsed = (time.monotonic_ns() - started) // 1000
        history = getattr(book, "_active_read_us", ())
        # Document handling, direct assessment and persistence are also
        # paid by the control. Exclude implausible stalls from break-even.
        if 0 < elapsed <= runner.cfg["navigation_timeout_ms"] * 1000:
            book._active_read_us = (*history[-23:], elapsed)
    lead, pending = await asyncio.to_thread(_candidate, runner, book, step, capacity, previous)
    runner.pending_priority = pending
    return lead


def permitted_choice(runner, book, lead):
    if lead and settings().adaptive_learning and can_research(runner) and lead in book.available(runner.memory):
        return lead.action()
    return None
