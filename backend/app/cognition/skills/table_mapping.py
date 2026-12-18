"""An approved identity field can propose a mapping of a newly observed table.

No page location, selector, navigation, value, prompt or model output is
replayed. This module cannot return a completion or execute a browser action.
"""
from dataclasses import dataclass
import hashlib
import json
import re
from unicodedata import normalize

from ...agent.claim_review import publishable
from ...agent.routing import exhaustive_request, requested_operation, task_text_only, words
from ...agent.structure import RecordCapture, map_group, rejected_group, summarize_structure
from ...db import AgentStep, Job, Website
from ...document_status import usable_document
from ...security import Policy
from ..memory.screening import screened
from .projection import MAX_COLUMNS, comparison_key

STRATEGY = "explicit-table-v1"
PERMISSION = "propose_read_only_mapping_and_project_verified_output"
MAX_ROWS = 32
_SENSITIVE_LABEL = re.compile(
    r"\b(?:api[ _-]?keys?|access[ _-]?tokens?|passwords?|passphrases?|cookies?|authorization|secrets?|"
    r"credentials?|session[ _-]?(?:ids?|tokens?))\b", re.IGNORECASE)


def eligible(objective, options, memory):
    spec = memory.get("planning", {}).get("specification", {})
    return (options.get("memory_enabled") is True and not options.get("allow_form_input")
            and not spec.get("constraints") and spec.get("objective", objective) == objective
            and requested_operation(objective) == "enumeration" and not exhaustive_request(objective)
            and task_text_only(objective, options)
            and all(c.strip() == objective.strip() for c in options.get("success_criteria", ())))


def _requested(objective, heading, fields):
    """Conservative grammar for unfiltered, explicit table requests only."""
    if not all(
        isinstance(label, str) and 1 <= len(label) <= 64 and re.fullmatch(r"[\w][\w ./%()-]*", label)
        and not _SENSITIVE_LABEL.search(normalize("NFKC", label))
        and label == " ".join(label.split()) for label in (heading, *fields)
    ) or not screened([heading, *fields]):
        return False
    if set(words(heading)) & {"only", "without", "excluding", "except", "not", "before", "after", "between"}:
        return False
    text = " ".join(objective.split())
    match = re.fullmatch(
        r"(?:please )?(?:list|enumerate|collect|extract|catalog|catalogue|inventory) (?:the )?"
        + "(" + re.escape(heading) + r")(?: with | including |: )(.+?)[.?]?", text, re.I)
    # Unicode regular expressions with IGNORECASE can equate the long s
    # and ordinary s, or dotted and dotless i. Require the observed subject.
    if not match or match[1].lower() != heading.lower():
        return False
    columns = re.split(r", (?:and )?| and | & ", match[2])
    # Retain case, especially in units and codes.
    return sorted(columns) == sorted(fields)


@dataclass(frozen=True, slots=True)
class Table:
    group: int
    fields: tuple[str, ...]
    fingerprint: str

    def propose(self, identity):
        if identity not in self.fields:
            raise ValueError("Unknown identity")
        return RecordCapture(group=self.group, identity=self.fields.index(identity) + 1,
                             fields=[{"name": name, "position": i} for i, name in enumerate(self.fields, 1)],
                             restrict_to_objective=True)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def inspect_table(objective, observation, groups, *, limit, rejected=()):
    """Require a single, complete native table identical to its offered summary."""
    if (not observation.get("url") or type(observation.get("http_status")) is not int
            or not usable_document(observation["http_status"])
            or any(dialog.get("visible") for dialog in observation.get("dialogs", []))
            or len(groups) != 1 or type(next(iter(groups))) is not int
            or len(observation.get("record_groups", ())) != 1):
        return None
    group = next(iter(groups.values()))
    rows = group.get("records", [])
    if (type(group.get("id")) is not int or not 1 <= group["id"] <= 12 or type(group.get("observed_count")) is not int
            or not 2 <= len(rows) <= min(MAX_ROWS, limit) or group.get("observed_count") != len(rows)
            or group.get("kind") != "row" or group.get("static_table") is not True
            or group.get("truncated") is not False or group.get("id") not in groups
            or rejected_group(observation["url"], group, rejected)):
        return None
    fields = tuple(segment["label"] for segment in rows[0]["segments"])
    if (not 2 <= len(fields) <= MAX_COLUMNS or len({comparison_key(name) for name in fields}) != len(fields)
            or not _requested(objective, group["label"], fields)):
        return None
    lines = [group["label"], *group["context"]]
    for row in rows:
        segments = row["segments"]
        if (row.get("truncated") or tuple(cell["label"] for cell in segments) != fields
                or any(cell.get("truncated") or not cell["value"].strip() or " | " in cell["value"]
                       or not cell["value"].isprintable() for cell in segments)):
            return None
        lines.append(" | ".join(cell["value"] for cell in segments))
    # A capture quote must retain every row for independent verification.
    if (len("\n".join(lines)) > 4000 or not screened(lines)
            or summarize_structure([group]) != observation["record_groups"]):
        return None
    return Table(group["id"], fields, _digest([objective, observation["url"], fields, lines]))


def checked_capture(table, groups, identity):
    """Reuse the production field mapper and reject duplicate identities."""
    if table is None:
        return None
    try:
        capture = table.propose(identity)
        records = map_group(groups[table.group], capture)
    except ValueError:
        return None
    if len({comparison_key(key) for key in records}) != len(records):
        return None
    for key, fields in records.items():
        # The agent's classifier requires an excerpt beyond the identity.
        excerpts = sorted(dict.fromkeys(fields.values()), key=len, reverse=True)[:5]
        if not any(len(set(words(value)) - set(words(key))) >= 3 for value in excerpts):
            return None
    return capture


def learn(session, task):
    """Derive a template from a single independently verified worker trace."""
    result = task.result
    records = result["structured_records"]
    if (task.mode != "autonomous" or not eligible(task.objective, task.options, task.memory)
            or not publishable(result, task.memory, require_receipt=True)
            or not 2 <= len(records) <= MAX_ROWS or len({r["step_id"] for r in records}) != 1
            or any(r.get("classification") != "match" for r in records)):
        return None
    # A receipt binds the output. Re-establish which objective the worker
    # actually checked, including its reference to this specific capture.
    proof = f"capture-{records[0]['step_id']}"
    checks = [check for check in result["verification"]["checks"] if check["criterion"] == task.objective]
    if (len(checks) != 1 or proof not in checks[0]["evidence_ids"]
            or task.memory["structured_capture"].get("restrict_to_objective") is not True
            or task.memory["structured_capture"].get("exhaustive")):
        return None
    step = session.get(AgentStep, records[0]["step_id"])
    if (not step or type(records[0]["step_id"]) is not int or step.job_id != task.job_id or step.status != "succeeded"
            or step.decision.get("decision") != "CAPTURE_RECORDS" or step.outcome.get("decision_origin") != "model"):
        return None
    # Replay requires the training source still to be in bounds, even when
    # only its field names would be transferred. Check both scopes without
    # navigating or contacting the historical site.
    job = session.get(Job, task.job_id)
    site = session.get(Website, job.website_id)
    if not site or site.owner != job.owner:
        return None
    source = step.observation["url"]
    Policy(job.snapshot["allowed_domains"], job.snapshot["configuration"]).check(source)
    Policy(site.allowed_domains, site.configuration).check(source)
    capture = RecordCapture.model_validate(step.decision["capture"])
    if capture.exhaustive or capture.total_quote or len(step.observation.get("record_groups", [])) != 1:
        return None
    summary = step.observation["record_groups"][0]
    ordered = sorted(capture.fields, key=lambda field: field.position)
    if [field.position for field in ordered] != list(range(1, len(ordered) + 1)) or capture.identity > len(ordered):
        return None
    identity = ordered[capture.identity - 1].name
    stored = task.memory["structured_capture"]["records"]
    if len(records) != len(stored):
        return None
    rows, lines = [], []
    for record in records:
        fields = record["fields"]
        key = fields[identity]
        if (type(record.get("step_id")) is not int or record.get("identity") != key or stored.get(key) != record
                or record.get("classification_evidence") not in fields.values()
                or len(set(words(record["classification_evidence"])) - set(words(key))) < 3
                or record["source_url"] != step.observation["url"]):
            return None
        rows.append({"truncated": False, "segments": [
            {"label": field.name, "value": fields[field.name], "truncated": False} for field in ordered]})
        lines.append(" | ".join(fields[field.name] for field in ordered))
    # Rebuild and recheck the offered summary and every quoted row. A model
    # assigning a plausible name to a different column cannot train a skill.
    evidence = next(item for item in result["evidence"] if item["id"] == proof)
    if evidence["quote"] != "\n".join([summary["label"], *summary["context"], *lines]):
        return None
    group = {k: v for k, v in summary.items() if k not in {"examples", "signature"}}
    groups = {capture.group: {**group, "records": rows}}
    table = inspect_table(task.objective, step.observation, groups, limit=MAX_ROWS)
    if checked_capture(table, groups, identity) is None:
        return None
    return {"strategy": STRATEGY, "identity_field": identity, "proposal_limit": 1, "row_limit": MAX_ROWS,
            "trace_digest": _digest([step.id, table.fingerprint, capture.model_dump(), task.memory["completion_digest"],
                                     job.execution_state["objective_outcome"], source, job.owner, job.website_id])}
