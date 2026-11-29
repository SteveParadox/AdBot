"""Native collaboration over existing authorized agent jobs.

The normal job queue, worker leases, policy and AgentTask records remain the
only execution and persistence authority. No second database or dispatcher.
"""
import time
from urllib.parse import urlsplit

from sqlalchemy import func, select

from ...db import AgentStep, AgentTask, Job, emit
from .contracts import AgentRole, CollaborationPlan, WorkItem, dependency_order

KEY = "research_collaboration"
TERMINAL = {"completed", "failed", "cancelled"}


def _positive(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Budget must be a positive integer")
    return value


def _member(session, owner, job_id, *, lock=False):
    query = select(Job).where(Job.id == job_id, Job.owner == owner, Job.job_type == "agent")
    job = session.scalar(query.with_for_update() if lock else query)
    task = session.get(AgentTask, job_id) if job else None
    if not job or not task:
        raise LookupError("Collaboration member not found")
    return job, task


def _allocation(job, task):
    cfg = job.snapshot["configuration"]
    return {
        "tokens": _positive(task.options["max_tokens"]),
        "steps": _positive(task.options["max_steps"]),
        "pages": _positive(cfg["max_pages"]),
        "seconds": _positive(cfg["max_duration_seconds"]),
    }


def _read_only_profile(job, task):
    # The existing supervised runner and destination checks remain authoritative.
    # Do not turn on any new browser capability or inherit authenticated sessions.
    options = task.options
    return (
        task.mode == "supervised"
        and not job.snapshot.get("extraction")
        and not any(options.get(k) for k in (
            "allow_form_input", "allow_downloads", "session_persistence",
            "allow_search_input", "approved_post_search", "memory_enabled",
        ))
        and options.get("output_format") in (None, "answer")
    )


def register(session, owner, objective, members, budget):
    """Atomically associate existing queued jobs with an explicitly approved DAG.

    The caller owns the transaction. Lock the same policy row as claim() before
    reading jobs, so membership cannot be changed while the queue claims them.
    """
    from ...automation import get_policy
    from ...config import settings

    get_policy(session, lock=True)
    if not isinstance(members, list) or not 2 <= len(members) <= 20:
        raise ValueError("Collaboration requires 2–20 existing jobs")
    if set(budget) != {"tokens", "steps", "pages", "seconds"}:
        raise ValueError("All aggregate budget dimensions are required")
    for value in budget.values():
        _positive(value)
    cfg = settings()
    if budget["tokens"] > cfg.agent_max_tokens or budget["steps"] > cfg.agent_max_steps:
        raise ValueError("Collaboration exceeds operator token or step ceiling")
    items = tuple(WorkItem(m["job_id"], AgentRole(m["role"]), m["objective"],
                           tuple(m["dependencies"])) for m in members)
    plan = CollaborationPlan(owner, objective, items)
    records = {}
    total = dict.fromkeys(budget, 0)
    for item_id in sorted(dependency_order(items)):
        job, task = _member(session, owner, item_id, lock=True)
        item = next(i for i in items if i.item_id == item_id)
        if (job.status != "queued" or job.cancel_requested or job.started_at is not None
                or job.depends_on or KEY in job.snapshot):
            raise ValueError("Members must be unstarted, unassigned queued agent jobs")
        if task.objective != item.objective or not _read_only_profile(job, task):
            raise ValueError("Member must match the objective and restricted research profile")
        allocation = _allocation(job, task)
        for key, value in allocation.items():
            total[key] += value
        records[item_id] = (job, task, allocation)
    first = records[items[0].item_id][0]
    for job, _, _ in records.values():
        if (job.website_id != first.website_id
                or job.snapshot["base_url"] != first.snapshot["base_url"]
                or job.snapshot["allowed_domains"] != first.snapshot["allowed_domains"]):
            raise ValueError("Members must share an existing authorized site scope")
    if any(total[k] > budget[k] for k in total):
        raise ValueError("Aggregate allocations exceed collaboration budget")
    # Page/time limits are inherited from the existing site configuration, not
    # enlarged for individual members. The caller explicitly approves the sum.
    plan_id = items[0].item_id
    manifest = {
        "id": plan_id, "objective": plan.objective, "budget": dict(budget),
        "members": [
            {"job_id": i.item_id, "role": i.role.value, "dependencies": list(i.dependencies),
             "allocation": records[i.item_id][2]}
            for i in items
        ],
    }
    for item in items:
        job = records[item.item_id][0]
        job.snapshot = {**job.snapshot, KEY: manifest}
        emit(session, job.id, "collaboration_registered", "Authorized research group registered",
             collaboration_id=plan_id, role=item.role.value)
    return manifest


def runtime_allocation(job, task):
    """Validate immutable partitions of the aggregate budget before execution.

    Disjoint per-agent reservations avoid a shared hot lock and cannot be
    borrowed by another member. Native lease-locked counters enforce each
    partition; the sum of partitions is bounded by the manifest ceiling.
    """
    manifest = job.snapshot.get(KEY)
    if manifest is None:
        return None
    if not isinstance(manifest, dict) or not isinstance(manifest.get("members"), list):
        raise ValueError("Invalid collaboration budget manifest")
    budget = manifest["budget"]
    if set(budget) != {"tokens", "steps", "pages", "seconds"}:
        raise ValueError("Invalid collaboration budget dimensions")
    total = dict.fromkeys(budget, 0)
    found = None
    seen = set()
    for member in manifest["members"]:
        identifier = member["job_id"]
        if identifier in seen or set(member["allocation"]) != set(budget):
            raise ValueError("Invalid collaboration allocation")
        seen.add(identifier)
        for key, value in member["allocation"].items():
            total[key] += _positive(value)
        if identifier == job.id:
            found = member["allocation"]
    if found is None or any(total[k] > _positive(budget[k]) for k in budget):
        raise ValueError("Collaboration allocation exceeds aggregate budget")
    if found != _allocation(job, task):
        raise ValueError("Native task limits differ from reserved collaboration allocation")
    return found


def dependency_state(session, job):
    """Called by the existing queue before acquiring worker/domain leases."""
    manifest = job.snapshot.get(KEY)
    if manifest is None:
        return "ready"
    from ...config import settings

    if not settings().agent_collaboration_enabled:
        return "waiting"
    if not isinstance(manifest, dict) or not isinstance(manifest.get("members"), list):
        return "blocked"
    members = manifest["members"]
    current = next((m for m in members if isinstance(m, dict) and m.get("job_id") == job.id), None)
    if current is None or not isinstance(current.get("dependencies"), list):
        return "blocked"
    try:
        task = session.get(AgentTask, job.id)
        if task is None:
            return "blocked"
        allocation = runtime_allocation(job, task)
        if (task.prompt_tokens + task.completion_tokens >= allocation["tokens"]
                or (job.started_at is not None and time.time() - job.started_at >= allocation["seconds"])):
            return "blocked"
    except (KeyError, TypeError, ValueError):
        return "blocked"
    waiting = False
    for identifier in current["dependencies"]:
        parent = session.get(Job, identifier)
        if (not parent or parent.owner != job.owner or parent.website_id != job.website_id
                or parent.snapshot.get(KEY) != manifest or parent.cancel_requested
                or parent.status in {"failed", "cancelled"}):
            return "blocked"
        if parent.status != "completed":
            waiting = True
        else:
            task = session.get(AgentTask, identifier)
            if not task or not _verified_claims(task.result)[0]:
                return "blocked"
    return "waiting" if waiting else "ready"


def _source_group(url):
    # A conservative hostname heuristic, not proof of publisher independence.
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
            return ""
    except (TypeError, ValueError):
        return ""
    return host.lower().rstrip(".").removeprefix("www.")


def _verified_claims(result):
    """Fail closed on malformed, incomplete, or uncited native results."""
    if not isinstance(result, dict) or result.get("partial"):
        return False, [], []
    verification = result.get("verification")
    if not isinstance(verification, dict):
        return False, [], []
    raw_checks = verification.get("checks")
    checks = [c for c in raw_checks if isinstance(c, dict)
              and isinstance(c.get("criterion"), str) and type(c.get("met")) is bool] if isinstance(raw_checks, list) else []
    raw_evidence = result.get("evidence")
    raw_claims = result.get("claims")
    if not isinstance(raw_evidence, list) or not isinstance(raw_claims, list) or not raw_claims:
        return False, [], checks
    evidence = {}
    duplicates = set()
    for entry in raw_evidence:
        if (isinstance(entry, dict) and isinstance(entry.get("id"), str)
                and isinstance(entry.get("quote"), str) and entry["quote"].strip()
                and isinstance(entry.get("url"), str) and _source_group(entry["url"])):
            if entry["id"] in evidence:
                duplicates.add(entry["id"])
            evidence[entry["id"]] = entry
    for identifier in duplicates:
        evidence.pop(identifier, None)
    findings = []
    for claim in raw_claims:
        if not isinstance(claim, dict) or not isinstance(claim.get("text"), str) or not claim["text"].strip():
            continue
        refs = claim.get("evidence_ids")
        if (not isinstance(refs, list) or not refs
                or any(not isinstance(ref, str) or ref not in evidence for ref in refs)):
            continue
        findings.append((claim["text"], [dict(evidence[ref]) for ref in dict.fromkeys(refs)]))
    complete = (
        verification.get("complete") is True and bool(checks)
        and len(checks) == len(raw_checks) and all(c["met"] for c in checks)
        and all(isinstance(c.get("evidence_ids"), list) and c["evidence_ids"]
                and all(isinstance(ref, str) and ref in evidence for ref in c["evidence_ids"])
                for c in checks)
        and len(findings) == len(raw_claims)
    )
    return complete, findings, checks


def assemble_report(manifest, records, *, step_counts=None):
    """Render native verified claims, preserving uncertainty and provenance."""
    claims = {}
    checks = {}
    coverage = []
    spent = dict.fromkeys(manifest["budget"], 0)
    now = time.time()
    assessments = []
    writer_ids = {m["job_id"] for m in manifest["members"] if m["role"] == AgentRole.WRITER.value}
    for member in manifest["members"]:
        job, task = records[member["job_id"]]
        complete, findings, native_checks = _verified_claims(task.result)
        verified = job.status == "completed" and complete and not job.cancel_requested
        coverage.append({"job_id": job.id, "role": member["role"], "status": job.status,
                         "verified": verified, "retry_count": job.retry_count})
        spent["tokens"] += task.prompt_tokens + task.completion_tokens
        spent["pages"] += job.pages_visited
        spent["steps"] += (step_counts.get(job.id, 0) if step_counts is not None else job.action_index)
        if job.started_at is not None:
            spent["seconds"] += max(0, int((job.completed_at or now) - job.started_at))
        if job.status in TERMINAL:
            for check in native_checks:
                checks.setdefault(check["criterion"], []).append(
                    {"job_id": job.id, "met": check["met"]}
                )
        if not verified:
            continue
        analysis = task.result.get("collaboration_analysis")
        if member["role"] == AgentRole.WRITER.value and isinstance(analysis, dict):
            assessments.append({"job_id": job.id, **analysis})
        for text, evidence in findings:
            key = " ".join(text.casefold().split())
            entries = claims.setdefault(key, {"text": text, "findings": []})["findings"]
            entries.append({"job_id": job.id, "role": member["role"], "evidence": evidence})
    for claim in claims.values():
        entries = claim["findings"]
        candidate = any(
            a["role"] == AgentRole.VERIFIER.value and b["role"] in {
                AgentRole.RESEARCHER.value, AgentRole.EXTRACTOR.value
            } and a["job_id"] != b["job_id"]
            and any(
                x and y and x != y and not x.endswith("." + y) and not y.endswith("." + x)
                for x in {_source_group(e.get("url")) for e in a["evidence"]}
                for y in {_source_group(e.get("url")) for e in b["evidence"]}
            ) for a in entries for b in entries
        )
        claim["status"] = "cross_source_candidate" if candidate else "single_agent_verified"
    disagreements = [
        {"criterion": criterion, "checks": findings}
        for criterion, findings in checks.items()
        if len({f["met"] for f in findings}) > 1
    ]
    over_budget = [key for key, amount in spent.items() if amount > manifest["budget"][key]]
    review_complete = (bool(writer_ids) and {a["job_id"] for a in assessments} == writer_ids
                       and all(a.get("comparison_complete") and a.get("narrative_verified") for a in assessments))
    return {
        "id": manifest["id"], "objective": manifest["objective"], "tasks": coverage,
        "claims": list(claims.values()), "criterion_disagreements": disagreements,
        "budget": manifest["budget"], "usage": spent,
        "over_budget": over_budget,
        "analyses": assessments,
        "collaboration_review_complete": review_complete,
        "semantic_conflicts": sum(c.get("relation") == "contradiction"
                                  for a in assessments for c in a.get("comparisons", [])),
        "complete": bool(claims) and all(t["verified"] for t in coverage) and not disagreements and not over_budget
                    and not any(c.get("relation") == "contradiction" for a in assessments
                                for c in a.get("comparisons", []))
                    and (not writer_ids or review_complete),
        "terminal": all(t["status"] in TERMINAL for t in coverage),
    }


def report(session, owner, plan_id):
    anchor, _ = _member(session, owner, plan_id)
    manifest = anchor.snapshot.get(KEY)
    if not manifest or manifest["id"] != plan_id:
        raise LookupError("Research collaboration not found")
    records = {}
    for member in manifest["members"]:
        job, task = _member(session, owner, member["job_id"])
        if job.snapshot.get(KEY) != manifest:
            raise ValueError("Collaboration membership inconsistent")
        records[job.id] = (job, task)
    step_counts = dict(session.execute(select(AgentStep.job_id, func.max(AgentStep.number))
                                       .where(AgentStep.job_id.in_(records))
                                       .group_by(AgentStep.job_id)).all())
    return assemble_report(manifest, records, step_counts=step_counts)
