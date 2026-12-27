"""Read-only delivery. A saved verdict cannot stand in for source or coverage checks."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.orm import object_session

from ...config import settings
from ...db import AgentStep, PageVisit, emit, transaction
from .read_scope import check_review, live_target
from ...jobs import owned_job
from ...security import Policy
from ..claim_review import completion_digest
from ..effects import uncertain
from ..planning import evaluate, initial_plan
from .contract import validate_scope
from .inventory import AttributedDirectory, check_visit
from .logic import Evaluator, Status, fingerprint
from .evidence import conclusion


def _admissible(spec, record):
    """Validate the full path, including negative decisions. Rechecked against SQL below."""
    decision = record.get("decision")
    if not decision:
        return False
    states = {f["node"]: Status(f["status"]) for f in decision["findings"]}
    required = {"match": Status.SUPPORTED, "excluded": Status.CONTRADICTED}.get(record["classification"])
    if (
        required is None
        or decision["status"] != required
        or decision["entity"] != record["name"]
        or decision["evaluator_digest"] != spec.identity
        or decision["revision"] != spec.revision
        or not set(spec.atoms) <= set(states)
        or len(states) != len(decision["findings"])
        or conclusion(spec, states)[0] != required
        or decision["gaps"]
        or not decision["citations"]
    ):
        return False
    spans = {s["reference"]: s for w in record["witnesses"] for s in w["spans"]}
    if set(decision["observations"]) != spans.keys() or not set(decision["citations"]) <= spans.keys():
        return False
    for f in decision["findings"]:
        if f["condition"] != spec.nodes[f["node"]].identifier:
            return False
        used = set()
        for edge in f["references"]:
            witness = spans[edge["reference"]]
            if not 0 <= edge["start"] < edge["end"] <= witness["end"] - witness["start"]:
                return False
            used.add(edge["relation"])
        if (f["status"] == Status.SUPPORTED and "support" not in used) or (
            f["status"] == Status.CONTRADICTED and "opposition" not in used
        ):
            return False
    return True


def _proof(name, entry, evidence):
    refs = []
    needed = set(entry["decision"]["citations"])
    cells = set(entry["field_sources"].values())
    for pos, source in enumerate(entry["witnesses"]):
        # The first observation identifies the candidate even when a detail
        # supplies the only decisive property.
        spans = {s["reference"] for s in source["spans"]}
        if pos and needed.isdisjoint(spans) and source["step_id"] not in cells:
            continue
        key = fingerprint([source["step_id"], name, source["binding"]])
        refs.append(key)
        evidence.append(
            dict(
                id=key,
                record_subject=name,
                source_url=source["url"],
                verification_status="verified",
                **{k: source[k] for k in ("step_id", "url", "quote", "observed_at", "binding")},
            )
        )
        needed.difference_update(spans)
        cells.discard(source["step_id"])
    if not refs or cells or needed:
        raise ValueError("Missing evidence for a field or condition")
    return refs


def _public_review(row):
    decision = row.get("dispute") or row.get("decision") or {}
    summary = row.get("review", {})
    # An exclusion has its own citations. Keep every underlying
    # observation for replay, including unsuccessful follow-up reads.
    evidence = set(decision.get("citations", ()))
    witnesses = row["witnesses"]
    steps = {s["reference"]: w["step_id"] for w in witnesses for s in w["spans"]}
    sources = []
    if row["classification"] != "match":
        for i, w in enumerate(witnesses):
            if i and evidence.isdisjoint(s["reference"] for s in w["spans"]):
                continue
            sources.append(
                dict(record_subject=row["name"], **{k: w[k] for k in ("url", "step_id", "quote", "observed_at")})
            )
    return dict(
        name=row["name"],
        findings=[
            dict(
                node=f["node"],
                status=f["status"],
                steps=sorted(
                    {
                        steps[r["reference"]]
                        for r in f["references"]
                        if r["relation"] in {"support", "opposition"} and r["reference"] in steps
                    }
                ),
            )
            for f in decision.get("findings", ())
        ],
        sources=sources,
        status=row["classification"],
        level=summary.get("level"),
        route_reason=summary.get("reason"),
        primary=summary.get("primary", "insufficient"),
        initial=summary.get("initial", "insufficient"),
        checks=summary.get("checks", 0),
        pivotal=summary.get("pivotal", []),
        objections=len(summary.get("objections", ())),
        missing=row["missing"] if row["classification"] == "match" else [],
        limitation=row.get("limitation"),
        unresolved=decision.get("gaps", []),
        steps=list(dict.fromkeys(w["step_id"] for w in row["witnesses"])),
    )


def assemble(spec: Evaluator, state: dict):
    """Produce exactly the requested fields. Keep unfilled obligations separate."""
    if spec.clarification or spec.identity != state["evaluator_digest"]:
        raise ValueError("Unresolved or changed task")
    fields = set(spec.roles()["fields"])
    complete_rows = []
    evidence = []
    unknown = excluded = missing = disputed = supported_subjects = 0
    matched = 0
    for name, entry in state["records"].items():
        if name != entry["name"]:
            raise ValueError("Observation does not identify a unique subject")
        findings = entry.get("decision", {}).get("findings", ())
        if entry.get("dispute") or entry.get("decision", {}).get("status") == Status.CONFLICT:
            disputed += 1
        if not _admissible(spec, entry):
            unknown += 1
            continue
        supported_subjects += int(
            any(f["status"] == Status.SUPPORTED and spec.nodes[f["node"]].kind == "target" for f in findings)
        )
        if entry["classification"] == "excluded":
            excluded += 1
            continue
        matched += 1
        if (
            entry["missing"]
            or fields != entry["fields"].keys()
            or fields != entry["field_sources"].keys()
            or any(not v.strip() for v in entry["fields"].values())
        ):
            missing += 1
            continue
        if spec.maximum and len(complete_rows) >= spec.maximum:
            continue
        refs = _proof(name, entry, evidence)
        complete_rows.append(
            dict(name=name, fields=entry["fields"], evidence_ids=refs, decision=entry["decision"]["method"])
        )
    count = len(complete_rows)
    # A request for N substantiated instances can be met even if unrelated
    # candidates are unknown. An inventory has to account for every omission.
    enumerate_all = spec.exhaustive or not spec.minimum
    unresolved = set(state["issues"])
    coverage_only = {"count_mismatch", "incomplete_count", "incomplete_pages", "unresolved_navigation"}
    goals = {
        "source_relevance": supported_subjects > 0,
        "directory_coverage": (state["terminal"] and not state["issues"] and not state["outstanding"])
        or (not enumerate_all and not (unresolved - coverage_only)),
        "qualification": not unknown or not enumerate_all,
        "extraction_complete": not missing or not enumerate_all,
        "quantity": count >= (spec.minimum or 1) and (not spec.exhaustive or matched == count),
        "identity": not set(state["issues"]).intersection(
            {"identity_collision", "ambiguous_link", "ambiguous_subject"}
        ),
        "consistency": not disputed or not enumerate_all,
    }
    gaps = [k for k, v in goals.items() if not v]
    complete = not gaps
    explanation = (
        "Verified requested records, fields and coverage against the recorded observations."
        if complete
        else "Unverified obligations include " + ", ".join(k.replace("_", " ") for k in gaps) + "."
    )
    return dict(
        strategy="adaptive",
        evaluator_digest=spec.identity,
        revision=spec.revision,
        partial=not complete,
        claims=[],
        evidence=evidence,
        directory=dict(
            records=complete_rows,
            reviews=[_public_review(row) for row in state["records"].values()],
            unique_records=len(state["records"]),
            unknown=unknown,
            excluded=excluded,
            missing_fields=missing,
            matched=matched,
            disputed=disputed,
            outstanding=state["outstanding"],
            collection_url=state["collection_url"],
            pages=state["pages"],
            issues=state["issues"],
        ),
        verification=dict(
            complete=complete,
            explanation=explanation,
            dimensions=goals,
            missing=gaps,
            checks=[dict(criterion="Delivered records", met=bool(evidence), evidence_ids=[e["id"] for e in evidence])],
            observation_digest=fingerprint(state),
            scope="observed_collection",
        ),
    )


def _step():
    return {
        "decision": "VERIFY_COLLECTION",
        "reason": "Recheck all mandatory criteria, counterevidence, fields and source coverage",
        "expected_result": "Reconstruct the delivered set from recorded visits",
    }


def propose(runner, observation, step_id):
    """Persist the final proposal with the plan. Only the publishing worker verifies it."""
    result = assemble(runner.evaluator, runner.memory["directory"])
    verdict = result["verification"]
    plan = runner.memory["planning"]
    evaluate(
        plan,
        observation,
        result["evidence"],
        verified=verdict["complete"],
        source_verified=verdict["dimensions"]["source_relevance"],
        collection_complete=verdict["complete"],
    )
    if not verdict["complete"]:
        plan["active_subtask"] = None
        for node in plan["plan"]["subtasks"]:
            if node["kind"] == "verify":
                node.update(status="blocked", outcome=verdict["explanation"])
    runner.memory["completion_digest"] = completion_digest(result)
    with transaction() as db:
        job = owned_job(db, runner.id, runner.token, write=True)
        step = db.get(AgentStep, step_id, with_for_update=True)
        if (
            step.job_id != job.id
            or step.status != "observed"
            or step.decision
            or fingerprint(step.observation) != fingerprint(observation)
        ):
            raise ValueError("The final observation changed before verification")
        runner._persist_memory(db, runner.memory)
        # This outcome acknowledges only creation of a proposal. The client
        # must see the worker's independently verified receipt to show success.
        step.decision = _step()
        step.status = "succeeded"
        step.outcome = {"proposal_digest": fingerprint(result)}
        emit(db, job.id, "agent_verification", "Requested inventory review", step_id=step_id)
    if result["partial"]:
        runner.inventory_partial = result
        raise RuntimeError(verdict["explanation"])
    runner.verified_result = result


def _plan_complete(task, result):
    """No removed or unverified required branch can be hidden in a complete plan."""
    from ..planning import _checked_sources

    stored = task.memory["planning"]
    original = initial_plan(stored["specification"])["plan"]["subtasks"]
    actual = stored["plan"]["subtasks"]
    for left, right in zip(original, actual, strict=True):
        if any(left[key] != right[key] for key in ("id", "kind", "criteria", "dependencies", "expected_result")):
            return False
        if not result["partial"] and right["status"] != "completed":
            return False
    if not result["partial"]:
        retained = [e["id"] for e in result["evidence"][:40]]
        if not retained or any(node["evidence_ids"] != retained for node in actual):
            return False
    keys = {k for node in actual if node["status"] == "completed" for k in node["evidence_ids"]}
    checked = _checked_sources(stored, result["evidence"])
    return keys == set(stored["observation_receipts"]) and all(checked.get(k) for k in keys)


def check_proof_steps(steps, draft):
    """An interrupted action can stay in the history, but cannot supply a delivery citation."""
    issued = {s.id for s in steps if s.status == "succeeded"}
    sources = [*draft["evidence"], *(s for r in draft["directory"]["reviews"] for s in r["sources"])]
    if any(type(s["step_id"]) is not int or s["step_id"] not in issued for s in sources):
        raise ValueError("Citation from a missing or unfinished step")


def _history(db, job, task, spec, draft, *, projection=False):
    """Read observations through the current transaction. Never use a URL from a checkpoint."""
    live_target(db, job)
    cfg = settings()
    snapshot = job.snapshot
    conf = snapshot["configuration"]
    from .limits import recorded
    from .advice import permit

    try:
        budget = recorded(job, task, live=not projection)
        advice = permit(job, task)
    except (InterruptedError, PermissionError):
        raise ValueError("Cannot verify reading budgets or local ranking history") from None
    maximum = budget["max_steps"]
    policy = Policy(snapshot["allowed_domains"], conf)
    book = AttributedDirectory(
        spec,
        snapshot["base_url"],
        policy,
        max_rows=cfg.agent_collection_max_rows,
        max_bytes=cfg.agent_collection_max_bytes,
    )
    steps = db.scalars(
        select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number).limit(maximum + 1)
    ).all()
    seen = {s.observation["visit_id"] for s in steps}
    if (
        not steps
        or len(steps) > maximum
        or job.execution_state["observed_steps"] != len(steps)
        or not len(seen) <= job.pages_visited <= conf["max_pages"]
        or job.job_type != "agent"
        or task.pending_step_id is not None
    ):
        raise ValueError("Missing or unauthorized observation history")
    check_proof_steps(steps, draft)
    visits = {v.id: v for v in db.scalars(select(PageVisit).where(PageVisit.job_id == job.id, PageVisit.id.in_(seen)))}
    now = time.time()
    binding = []
    for number, s in enumerate(steps, 1):
        visit = visits[s.observation["visit_id"]]
        check_visit(s, visit, now)
        check_review(job, s, task.mode)
        if projection:
            from .inventory import Sheet

            Sheet.from_step(s.id, s.observation, spec.identity)
        if (
            number != s.number
            or not visit.content_hash
            or len(visit.content_hash) != 64
            or not s.outcome
            and s.status == "succeeded"
            or job.started_at > s.created_at
            or s.created_at > budget["deadline"]
            or policy.check(visit.requested_url) != policy.check(visit.final_url)
            or s.status in {"executing", "waiting_user"}
            or (s.outcome or {}).get("uncertain_submission")
        ):
            raise ValueError("Inconsistent observed step")
        binding.append(
            [
                s.id,
                s.number,
                s.status,
                s.created_at,
                s.approved,
                s.user_answer,
                s.observation["observation_seal"],
                s.decision,
                s.outcome,
                visit.id,
                visit.visited_at,
                visit.content_hash,
                visit.requested_url,
            ]
        )
    last = steps[-1]
    if (
        last.status != "succeeded"
        or last.decision != _step()
        or last.outcome != {"proposal_digest": fingerprint(draft)}
    ):
        raise ValueError("Missing final proposal")
    changed_day = int(now) // 86400 != last.observation["captured_at"] // 86400
    refreshed = None
    original = fingerprint(task.memory["directory"])
    if not projection or changed_day:
        # Always replay before issuing a receipt. Never seed this pass from
        # the proposal, retained rows, previous statuses or citations.
        book.replay(steps)
        if "reasoning" in task.memory and fingerprint(task.memory["reasoning"]) != fingerprint(book.work.summary()):
            raise ValueError("Assessment history changed during publication")
        if original != fingerprint(book.state) or fingerprint(draft) != fingerprint(assemble(spec, book.state)):
            raise ValueError("Reconstructed evidence differs from the proposed delivery")
        if changed_day:
            book.refresh(int(now))
            if original != fingerprint(book.state):
                if not projection:
                    raise ValueError("Time-sensitive evidence expired before publication")
                refreshed = book.state
    binding = fingerprint(
        [
            job.id,
            job.owner,
            job.website_id,
            job.started_at,
            snapshot,
            task.options,
            job.pages_visited,
            job.execution_state["adaptive_limits"],
            job.execution_state.get("ranking_skipped"),
            advice,
            [task.model_calls, task.prompt_tokens, task.completion_tokens],
            task.memory.get("model_requests"),
            task.memory.get("model_usage"),
            task.memory.get("provider_failures"),
            binding,
            task.memory["planning"],
            task.memory.get("policy_restrictions"),
            task.memory.get("execution_route"),
            task.memory.get("reasoning"),
            original,
            fingerprint(draft),
        ]
    )
    return binding, refreshed


def receipt(job, task, result, *, publishable):
    """Issue or reconstruct the sole verified projection. A caller flag cannot grant it."""
    spec = validate_scope(task.memory, job, task)
    state = job.execution_state
    base = dict(
        version=1, unit="records", required_count=spec.minimum, evaluator_digest=spec.identity, revision=spec.revision
    )
    if uncertain(state):
        return dict(base, outcome="external_outcome_unknown", verified_count=0, missing=["receipt"])
    if state.get("effect_ledger") or "export_receipt" in state or "export_request" in state:
        return dict(base, outcome="blocked_by_authorization", verified_count=0, missing=["read_scope"])
    if not result:
        return dict(base, outcome="insufficient_evidence", verified_count=0, missing=["verification"])
    binding, _ = _checked(job, task, result, spec, publishable, projection=False)
    return _outcome(base, result, binding, publishable)


def _checked(job, task, result, spec, publishable, *, projection):
    db = object_session(task)
    if (
        db is None
        or db is not object_session(job)
        or not _plan_complete(task, result)
        or result["partial"] is not (job.status == "failed")
        or job.status not in {"failed", "completed"}
        or publishable is not (job.status == "completed")
        or completion_digest(result) != task.memory.get("completion_digest")
    ):
        raise ValueError("No verified deliverable")
    return _history(db, job, task, spec, result, projection=projection)


def _outcome(base, result, binding, publishable):
    delivery = result["directory"]
    count = len(delivery["records"])
    if publishable:
        outcome = "verified_complete"
    elif delivery["disputed"]:
        outcome = "unresolved_conflict"
    elif count:
        outcome = "verified_partial"
    else:
        outcome = "insufficient_evidence"
    return dict(
        base, outcome=outcome, verified_count=count, missing=result["verification"]["missing"], delivery_digest=binding
    )


def project(job, task, issued):
    """Authenticate a worker publication and downgrade time-sensitive records in the view.

    This projection is never used by the worker to authorize publication.
    Every observation, visit, approval, plan and result still has to match
    the independently replayed SQL receipt.
    """
    state = job.execution_state
    if uncertain(state) or state.get("effect_ledger") or "export_receipt" in state or "export_request" in state:
        raise ValueError("This publication requires an unchanged read scope")
    spec = validate_scope(task.memory, job, task)
    complete = job.status == "completed"
    binding, fresh = _checked(job, task, task.result, spec, complete, projection=True)
    base = dict(
        version=1, unit="records", required_count=spec.minimum, evaluator_digest=spec.identity, revision=spec.revision
    )
    if fingerprint(issued) != fingerprint(_outcome(base, task.result, binding, complete)):
        raise ValueError("Delivery history changed")
    if fresh is None:
        return task.result, task.memory, issued
    # Verification can shrink with age. A read cannot add an undelivered
    # record or infer that a previously rejected item has qualified.
    published = {r["name"] for r in task.result["directory"]["records"]}
    for name, record in fresh["records"].items():
        saved = task.memory["directory"]["records"].get(name)
        if fingerprint(saved) != fingerprint(record) or (record["classification"] == "match" and name not in published):
            record.update(classification="unknown", limitation="time_recheck")
    fresh["terminal"] = False
    fresh["issues"] = sorted(set(fresh["issues"]) | {"expired_evidence"})
    current = assemble(spec, fresh)
    if not current["partial"]:
        raise ValueError("Expired evidence cannot improve a publication")
    progress = dict(task.memory, directory=fresh)
    progress.pop("completion_digest", None)
    view = _outcome(base, current, binding, False)
    view.pop("delivery_digest")
    return current, progress, view
