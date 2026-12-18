"""Derive a non-executable field format from a confirmed autonomous trace."""
from dataclasses import asdict, dataclass, replace
import json
import time
from urllib.parse import urlsplit

from sqlalchemy import select

from ...agent.claim_review import publishable
from ...agent.review_protocol import digest
from ...db import AgentStep, Website
from ...security import Policy
from . import field_lookup as lookup, field_validation as validation
from .contracts import SkillCandidate, SkillOperation, SkillValidation, eligible_for_review


OPERATIONS = (SkillOperation.PROPOSE_FIELD_CITATION,)


@dataclass(frozen=True, slots=True)
class Source:
    reading: lookup.Reading
    origin: str
    trace: str


def scope(session, job, task, url, *, observations=1):
    """A matching site ID cannot expand the host, URL policy or task authority."""
    site = session.get(Website, job.website_id)
    if (not site or site.owner != job.owner or task.job_id != job.id or task.mode != "autonomous"
            or task.pending_step_id is not None or job.cancel_requested or job.pause_requested
            or type(job.execution_state.get("observed_steps")) is not int
            or job.execution_state["observed_steps"] != observations
            or job.execution_state.get("effect_ledger")
            or task.memory.get("visited_urls") != [url] or not lookup.eligible(task.objective, task.options, task.memory)):
        raise ValueError("Field selection requires an eligible autonomous read")
    Policy(job.snapshot["allowed_domains"], job.snapshot["configuration"]).check(url)
    Policy(site.allowed_domains, site.configuration).check(url)
    parsed = urlsplit(url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("Field selection requires an approved source origin")
    return digest([parsed.scheme, parsed.hostname, parsed.port])


def source(session, job, task):
    """Forbid learning a recipe from its own output, a partial result or a model assertion alone."""
    if (job.status != "completed" or "objective_outcome" not in job.execution_state
            or "lookup_proposed" in job.execution_state or task.model_calls != 2
            or not task.memory.get("review_stamp") or not publishable(task.result, task.memory, require_receipt=True)
            or [r.get("purpose") for r in task.memory.get("model_requests", [])] != ["synthesize", "verify"]):
        raise ValueError("A worker-confirmed, independently checked selection is required")
    steps = session.scalars(select(AgentStep).where(AgentStep.job_id == job.id).limit(2)).all()
    if (len(steps) != 1 or steps[0].number != 1 or steps[0].status != "succeeded"
            or steps[0].decision.get("decision") != "COMPLETE"
            or steps[0].outcome.get("decision_origin") != "evidence_acquisition"):
        raise ValueError("A source must have one independently verified lookup")
    step = steps[0]
    origin = scope(session, job, task, step.observation["url"])
    reading = verified_reading(task, step, step.id)
    trace = digest([reading.fingerprint, task.memory["completion_digest"], job.execution_state["objective_outcome"],
                    task.options, job.snapshot, task.objective, task.mode, step.id])
    return Source(reading, origin, trace)


def verified_reading(task, step, observation_step_id):
    """The field can first appear in the observation following a passive step."""
    reading = lookup.read(task.objective, step.observation, task.memory["evidence"], observation_step_id)
    if reading is None or reading.context is None:
        raise ValueError("No compatible literal field")
    row = next(e for e in task.memory["evidence"] if e["id"] == reading.reference)
    refs = [reading.reference]
    claims = [{"text": row["quote"], "evidence_ids": refs}]
    criteria = {task.objective, "Claim 1: " + row["quote"]}
    checks = task.result["verification"]["checks"]
    if (row.get("verification_status") != "verified" or len(checks) != 2
            or {c["criterion"] for c in checks} != criteria
            or any(c.get("met") is not True or c.get("evidence_ids") != refs for c in checks)
            or any(obj.get("claims") != claims for obj in (task.result, step.decision, step.outcome))
            or task.result.get("verification") != step.outcome.get("verification")
            or row not in task.result.get("evidence", ()) or row not in step.outcome.get("evidence", ())):
        raise ValueError("The observed field, claim and verification disagree")
    return reading


def stream(site, label):
    return digest([site, lookup.CAPABILITY, label])


def plan(job, episode, material, version):
    """Rebuild the exact pre-validation plan, including its source trace."""
    if episode.properties.get("worker_receipt") != "confirmed" or episode.properties.get("outcome") != "verified":
        raise ValueError("A confirmed episode is required")
    recipe = material.reading
    manifest = {"fields": [recipe.label], "engine": lookup.ENGINE, "permission": lookup.PERMISSION,
                "capability": lookup.CAPABILITY, "budget": lookup.BUDGET, "operations": [op.value for op in OPERATIONS],
                "episode": episode.id, "site": job.website_id, "source_digest": material.trace,
                "origin_digest": material.origin, "lookup": asdict(recipe.shape)}
    suggestion = SkillCandidate(stream(job.website_id, recipe.label), version, job.owner,
                                json.dumps(manifest, sort_keys=True), job.id, (recipe.reference,), OPERATIONS)
    return suggestion, manifest


def candidate(job, episode, material, version, *, existing):
    """The approved digest includes the replayable evaluation and excludes source values."""
    if existing is not None and not compatible_manifest(existing):
        raise ValueError("A compatible skill version is required")
    suggestion, manifest = plan(job, episode, material, version)
    recipe = material.reading
    panel_id = existing["validation"]["panel_id"] if existing is not None else None
    checks = validation.evaluate(suggestion.content_digest(), recipe.label, recipe.shape, panel_id)
    suggestion = replace(suggestion, objective=json.dumps({**manifest, "validation": checks}, sort_keys=True))
    validation_record = SkillValidation(suggestion.skill_id, version, checks["challenges"],
                                        checks["challenges"] - checks["passed"], True,
                                        suggestion.workspace_id, suggestion.content_digest())
    now = time.time()
    if (not eligible_for_review(suggestion, validation_record) or not episode.valid_from <= now < episode.expires_at
            or episode.valid_until is not None and now >= episode.valid_until):
        raise ValueError("Field validation failed or its source expired")
    return suggestion, {**manifest, "validation": checks, "fixture_count": validation_record.fixture_count,
                        "failed_fixtures": validation_record.failed_fixtures, "evidence_ids": [recipe.reference]}


def compatible_manifest(m):
    return (m.get("engine") == lookup.ENGINE and m.get("capability") == lookup.CAPABILITY
            and m.get("operations") == [op.value for op in OPERATIONS] and m.get("permission") == lookup.PERMISSION
            and m.get("budget") == lookup.BUDGET and validation.compatible(m.get("validation"))
            and m.get("fixture_count") == validation.SIZE and m.get("failed_fixtures") == 0
            and isinstance(m.get("fields"), list) and len(m["fields"]) == 1
            and isinstance(m.get("lookup"), dict) and "mapping" not in m)


def compatible(row):
    m = row.manifest
    if not compatible_manifest(m):
        return False
    try:
        shape = lookup.Format(**m["lookup"])
        if shape.kind not in {"measurement", "identifier", "date", "decimal"} or asdict(shape) != m["lookup"]:
            return False
        bound = {key: value for key, value in m.items()
                 if key not in {"evidence_ids", "fixture_count", "failed_fixtures"}}
        suggestion = SkillCandidate(row.skill_id, row.version, row.owner, json.dumps(bound, sort_keys=True),
                                    row.source_job_id, tuple(m["evidence_ids"]), OPERATIONS)
        return (suggestion.content_digest() == row.digest and row.website_id == m["site"]
                and row.episode_id == m["episode"] and row.skill_id == stream(row.website_id, m["fields"][0]))
    except (KeyError, ValueError, TypeError):
        return False
