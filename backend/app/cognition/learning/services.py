"""Internal owner-scoped learning services.

Caller must establish authenticated owner, distinct reviewer identity and reviewer
authorization using the native API/operator boundary. Not a public API.
"""
from dataclasses import asdict
import time

from sqlalchemy import select, delete

from ...db import Job
from .registry import _append_record, _lock, consent, observations, records
from .review import CandidateDraft, ModelReview, PromptVersion, VerifiedFeedback

def store_feedback(session, feedback, *, owner, reviewer):
    if not isinstance(feedback, VerifiedFeedback):
        raise TypeError("Expected reviewed feedback")
    if feedback.owner != owner or feedback.reviewed_by != reviewer:
        raise PermissionError("Feedback identity mismatch")
    _lock(session, owner)
    grant = session.execute(select(consent.c.granted_at).where(
        consent.c.owner == owner)).scalar_one_or_none()
    if grant is None:
        raise PermissionError("Learning participation required")
    job = session.scalar(select(Job).where(Job.id == feedback.task_id, Job.owner == owner))
    if (job is None or job.status not in {"completed", "failed", "cancelled"}
            or job.completed_at is None or job.started_at is None or job.started_at < grant):
        raise LookupError("Eligible task not found")
    _append_record(session, owner, "feedback", feedback.record_id, asdict(feedback))
    return feedback.record_id


def read_record(session, owner, kind, record_id):
    return session.execute(select(records.c.payload).where(
        records.c.owner == owner, records.c.kind == kind,
        records.c.record_id == record_id)).scalar_one_or_none()


def store_prompt(session, owner, prompt, *, author):
    if not isinstance(prompt, PromptVersion) or prompt.author != author:
        raise PermissionError("Prompt author mismatch")
    _lock(session, owner)
    if prompt.parent_digest != "0" * 64:
        parent = read_record(session, owner, "prompt", prompt.parent_digest)
        if parent is None or parent["prompt_id"] != prompt.prompt_id or parent["area"] != prompt.area:
            raise LookupError("Compatible parent prompt not found")
    _append_record(session, owner, "prompt", prompt.digest, asdict(prompt))
    return prompt.digest


def store_candidate(session, owner, draft, *, proposer):
    if not isinstance(draft, CandidateDraft) or draft.proposer != proposer:
        raise PermissionError("Candidate proposer mismatch")
    _lock(session, owner)
    if read_record(session, owner, "prompt", draft.prompt_digest) is None:
        raise LookupError("Prompt version not found")
    feedback = read_record(session, owner, "feedback", draft.feedback_digest)
    if feedback is None or feedback.get("accepted") is not True:
        raise LookupError("Accepted feedback not found")
    from .registry import datasets
    dataset = session.execute(select(datasets.c.manifest).where(
        datasets.c.owner == owner, datasets.c.checksum == draft.dataset_checksum)).scalars().first()
    if dataset is None or dataset["partition"] not in {"development", "validation"}:
        raise PermissionError("Candidate cannot use restricted evaluation partitions")
    _append_record(session, owner, "candidate", draft.digest, asdict(draft))
    return draft.digest


def store_model_review(session, owner, model, *, reviewer):
    if not isinstance(model, ModelReview) or model.reviewer != reviewer:
        raise PermissionError("Model reviewer mismatch")
    _lock(session, owner)
    if read_record(session, owner, "evaluation", model.report_digest) is None:
        raise LookupError("Verified evaluation report not found")
    from .review import _hash
    key = _hash(asdict(model))
    _append_record(session, owner, "model", key, asdict(model))
    return key


def history(session, owner, *, retention_days, limit=1000):
    if type(limit) is not int or not 1 <= limit <= 10000:
        raise ValueError("Invalid history limit")
    if type(retention_days) is not int or retention_days < 1:
        raise ValueError("Invalid retention")
    cutoff = time.time() - retention_days * 86400
    return tuple(session.execute(select(observations.c.created_at, observations.c.metrics).where(
        observations.c.owner == owner, observations.c.created_at >= cutoff
    ).order_by(observations.c.created_at.desc()).limit(limit)).mappings().all())


def purge_expired(session, owner, *, retention_days):
    if type(retention_days) is not int or retention_days < 1:
        raise ValueError("Invalid retention")
    _lock(session, owner)
    cutoff = time.time() - retention_days * 86400
    session.execute(delete(observations).where(observations.c.owner == owner,
                    observations.c.created_at < cutoff))
    # Conservatively delete candidate drafts when their feedback retention expires.
    expired = session.execute(select(records.c.record_id).where(records.c.owner == owner,
        records.c.kind == "feedback", records.c.created_at < cutoff).limit(1)).first()
    if expired:
        session.execute(delete(records).where(records.c.owner == owner, records.c.kind == "candidate"))
    session.execute(delete(records).where(records.c.owner == owner,
                    records.c.kind.in_(("feedback", "candidate")), records.c.created_at < cutoff))
