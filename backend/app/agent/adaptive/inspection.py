"""Read an already delivered record in its original context, without dispatch."""

from __future__ import annotations

import time

from sqlalchemy import select

from ...db import AgentStep
from .adjudication import review, verify_review
from .contract import require_enabled
from .delivery import project
from .inventory import Sheet, _witnesses, passages
from .logic import fingerprint
from .requirements import compile_request


def question(text):
    plan = compile_request(text)
    # Other instructions, ambiguous parses and compound requests need a
    # separate task. A diagnostic question never updates the original.
    if (
        plan.inquiry is None
        or plan.clarification
        or len(plan.nodes) != 2
        or plan.target != text.strip().removesuffix("?").removesuffix(".").rstrip()
    ):
        raise ValueError("Not one scoped question")
    return plan


def _source_rows(db, job, digest, record):
    refs = record["witnesses"]
    if not 1 <= len(refs) <= 32:
        raise ValueError("No bounded record history")
    ids = {w["step_id"] for w in refs}
    committed = db.scalars(
        select(AgentStep).where(AgentStep.job_id == job.id, AgentStep.id.in_(ids), AgentStep.status == "succeeded")
    )
    sheets = {s.id: Sheet.from_step(s.id, s.observation, digest) for s in committed}
    items = []
    for ref in refs:
        sheet = sheets[ref["step_id"]]
        (row,) = (r for r in sheet.read["rows"] if r["binding"] == ref["binding"])
        if row["name"] != record["name"] or not sheet.usable:
            raise ValueError("Changed source identity")
        items.append((sheet, row))
    facts = passages(items)
    if not facts or fingerprint(_witnesses(items, facts)) != fingerprint(refs):
        raise ValueError("Original context is unavailable")
    return facts


def inspect_record(db, job, task, data, plan):
    require_enabled(task.options)
    if not task.options.get("adaptive"):
        raise ValueError("Missing scope")
    result, progress, receipt = project(job, task, job.execution_state["objective_outcome"])
    if (
        result["evaluator_digest"] != data.evaluator_digest
        or receipt["outcome"] not in {"verified_complete", "verified_partial"}
        or data.subject not in {r["name"] for r in result["directory"]["records"]}
    ):
        raise ValueError("No such item in the current delivery")
    record = progress["directory"]["records"][data.subject]
    if record["name"] != data.subject or record["classification"] != "match" or record.get("limitation"):
        raise ValueError("No attributable source")
    facts = _source_rows(db, job, data.evaluator_digest, record)
    now = int(time.time())
    answer = review(plan, data.subject, facts, now=now)
    if not verify_review(plan, data.subject, facts, answer, now=now):
        raise ValueError("Evidence changed")
    decision = answer.decision
    return dict(
        scope="recorded_evidence",
        evaluator_digest=data.evaluator_digest,
        question_digest=plan.identity,
        status=decision.status.value,
        steps=sorted({p.step for p in facts if p.reference in decision.citations}),
        reasons=sorted(set(decision.reasons)),
        as_of=max(p.observed_at for p in facts),
    )
