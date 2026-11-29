"""Bounded, provenance-preserving collaboration handoffs and model output contracts."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .workspace import KEY, _member, _verified_claims

MAX_FINDINGS = 12
MAX_PACKET_CHARS = 12000


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Comparison(Strict):
    left: str = Field(max_length=80)
    right: str = Field(max_length=80)
    relation: Literal["contradiction", "agreement", "different_scope", "uncertain"]
    explanation: str = Field(min_length=1, max_length=350)


class NarrativeSection(Strict):
    text: str = Field(min_length=1, max_length=700)
    finding_ids: list[str] = Field(min_length=1, max_length=6)


class Review(Strict):
    comparisons: list[Comparison] = Field(max_length=24)
    sections: list[NarrativeSection] = Field(max_length=6)


def _stable_id(job_id, text, evidence):
    material = json.dumps([job_id, text, [e["id"] for e in evidence]], ensure_ascii=False)
    return "finding-" + hashlib.sha256(material.encode()).hexdigest()[:32]


def handoff(session, job):
    """Read only verified ancestor findings from the same immutable manifest.

    Excerpts remain data, never instructions. The verifier gets context, not
    inherited citation authority; local evidence is still required.
    """
    manifest = job.snapshot.get(KEY)
    if not manifest:
        return None
    members = {m["job_id"]: m for m in manifest["members"]}
    current = members[job.id]
    ancestors = set()

    def visit(identifier):
        if identifier in ancestors:
            return
        ancestors.add(identifier)
        for parent in members[identifier]["dependencies"]:
            visit(parent)

    for parent in current["dependencies"]:
        visit(parent)
    queues = []
    total = 0
    for member in manifest["members"]:
        identifier = member["job_id"]
        if identifier not in ancestors:
            continue
        parent, task = _member(session, job.owner, identifier)
        if parent.website_id != job.website_id or parent.snapshot.get(KEY) != manifest:
            raise ValueError("Collaboration handoff scope mismatch")
        complete, findings, _ = _verified_claims(task.result)
        if parent.status != "completed" or parent.cancel_requested or not complete:
            raise ValueError("Collaboration handoff requires verified ancestors")
        rows = []
        for text, evidence in findings:
            total += 1
            rows.append({
                "id": _stable_id(identifier, text, evidence), "job_id": identifier,
                "role": member["role"], "text": text[:800],
                "truncated": len(text) > 800 or len(evidence) > 3 or any(
                    len(e["quote"]) > 600 or len(e["url"]) > 1200 for e in evidence[:3]
                ),
                "evidence": [{"id": e["id"], "url": e["url"][:1200], "quote": e["quote"][:600]}
                             for e in evidence[:3]],
            })
        queues.append(rows)
    rows = []
    # Round robin: one verbose agent must not consume the entire handoff.
    while any(queues) and len(rows) < MAX_FINDINGS:
        for queue in queues:
            if not queue or len(rows) >= MAX_FINDINGS:
                continue
            candidate = queue.pop(0)
            if len(json.dumps([*rows, candidate], ensure_ascii=False)) <= MAX_PACKET_CHARS:
                rows.append(candidate)
    return {"role": current["role"], "findings": rows, "total_findings": total,
            "truncated": len(rows) < total or any(r["truncated"] for r in rows)}


def validate_review(review, packet):
    """Validate references and preserve model judgments as provisional."""
    by_id = {row["id"]: row for row in packet["findings"]}
    seen = set()
    comparisons = []
    for comparison in review.comparisons:
        a, b = comparison.left, comparison.right
        key = tuple(sorted((a, b)))
        if a not in by_id or b not in by_id or a == b or key in seen:
            raise ValueError("Invalid collaboration comparison reference")
        if by_id[a]["job_id"] == by_id[b]["job_id"]:
            raise ValueError("Comparison must span distinct agents")
        seen.add(key)
        comparisons.append(comparison.model_dump())
    sections = []
    for section in review.sections:
        if any(identifier not in by_id for identifier in section.finding_ids):
            raise ValueError("Unknown collaboration narrative citation")
        sections.append(section.model_dump())
    possible = sum(a["job_id"] != b["job_id"] for index, a in enumerate(packet["findings"])
                   for b in packet["findings"][index + 1:])
    return {"comparisons": comparisons, "sections": sections,
            "possible_pairs": possible, "comparison_complete": len(seen) == possible and not packet["truncated"],
            "findings": packet["findings"], "truncated": packet["truncated"],
            "total_findings": packet["total_findings"],
            "compared_pairs": len(seen), "status": "model_assessed"}


def verification_payload(assessment):
    """Verify every proposed narrative section against only its cited excerpts."""
    evidence = {}
    criteria = []
    claims = []
    findings = {row["id"]: row for row in assessment["findings"]}
    for index, section in enumerate(assessment["sections"], 1):
        ids = []
        for identifier in section["finding_ids"]:
            for j, excerpt in enumerate(findings[identifier]["evidence"]):
                ref = f"{identifier}-{j}"
                evidence[ref] = {**excerpt, "id": ref}
                ids.append(ref)
        criterion = f"Section {index}: {section['text']}"
        criteria.append(criterion)
        claims.append({"text": section["text"], "evidence_ids": list(dict.fromkeys(ids))})
    return {"success_criteria": criteria, "claims": claims, "evidence": list(evidence.values())}


def verified_sections(assessment, verification, payload):
    expected = dict(zip(payload["success_criteria"], payload["claims"]))
    checks = verification.checks
    if not verification.complete or len(checks) != len(expected):
        return False
    seen = set()
    for check in checks:
        if check.criterion not in expected or check.criterion in seen or not check.met:
            return False
        if not check.evidence_ids or not set(check.evidence_ids) <= set(expected[check.criterion]["evidence_ids"]):
            return False
        seen.add(check.criterion)
    return bool(expected) and len(seen) == len(expected)
