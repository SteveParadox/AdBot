"""Check requested outputs separately from eligibility, counts and model votes.

Only the immutable task and its success criteria can impose deliverables.
Headers and cells establish what was observed. They cannot authorize an action.
"""
from dataclasses import dataclass
import math
import re

from ..public_urls import credential_name, sensitive_url
from ..research.policy import canonical_key
from ..research.ranking import domain_group
from ..research.requirements import Limit, source_limit
from ..security import Policy, normalize
from .cardinality import COUNT_PATTERN, quantity_request
from .report_contract import _SENSITIVE, label_key, normalized
from .report_review import _ADDRESS, absent_cell
from .routing import exhaustive_request, requested_operation


_MAIL = re.compile(r"\b(?:(public(?:ly available)?) )?(?:(?:business|company|contact) )?e-?mails?(?: address(?:es)?)?\b")
_CONTACT = re.compile(r"\bpublic(?:ly available)? (?:business )?contact (?:channels?|details?|information)\b")
_NEGATED = re.compile(r"\b(?:do not|don't|never|no|without|exclude|excluding|except|omit|avoid)\s+(?:\w+ ){0,3}$")
_DRAFT = re.compile(
    r"\b(?:prepare|write|compose|create|generate|include|provide|return|produce) (?:\w+ ){0,5}drafts?\b|"
    r"\b(?:outreach|message|email) drafts?\b|\bdraft (?:\w+ ){0,4}(?:outreach|e-?mails?|messages?|letters?)\b"
)
_REPORT = re.compile(r"\b(?:prepare|write|compile|generate|create|deliver|produce|provide|return|in|as) "
                     r"(?:an? |the )?(?:(?:structured|summary|detailed|final|written|consolidated) ){0,2}reports?\b")
_RECHECK = re.compile(
    r"\b(?:re-?check|revisit|check again|second (?:pass|observation)|"
    r"(?:report|identify|find|track|monitor|show|verify) (?:only |verified |any |the ){0,3}changes?|"
    r"compare (?:two|both|successive|repeated) observations)\b"
)
_COMPLETE = re.compile(r"\b(?:(?:full|whole|entire|complete|exhaustive|untruncated) "
                       r"(?:collection|catalog(?:ue)?|inventory|dataset|list|table|export|coverage)|"
                       r"(?:export|retrieve|capture|deliver|return|obtain|output|compile|gather) "
                       r"(?:the )?(?:all|every|full|whole|complete|entire|exhaustive)|"
                       r"(?:all|every) (?:eligible |matching |qualifying )?(?:records?|entries|items?|rows?|pages?)|"
                       r"no (?:omissions|truncation)|without (?:omissions|truncation)|nothing omitted)\b")
_FIELD_LIST = re.compile(r"\b(?:(?:required |return |show |with |include )?(?:fields|columns)\s*:?|includ(?:e|ing)) "
                         r"(?:(?:the|their) )?(.+)")
_COMMAND = r"(?:please )?(?:return|show|provide|give|output|report) (?:me )?(?:their |the )?"
_RETURN = re.compile(r"(?:^|\band )" + _COMMAND + r"(.+)")
_SCOPED_FIELDS = re.compile(_COMMAND + r"([^.!?;\n]+?) for ([^.!?;\n]+)[.!?]*", re.I)
_FIELD_END = re.compile(r"(?:,? (?:and )?|\s+)(?:prepare|draft|generate|send|write|recheck|check again|"
                        r"verify|then|do not|never|excluding|except|without|for (?:each|every)|per (?=[\w-]+)|from |across )\b")
_INDEPENDENT = re.compile(r"\bindependent(?:ly)?\b.{0,50}\b(?:sources?|references?|corroborat\w+|citations?)\b")
_LABEL = re.compile(r"[\w][\w '’/%°()-]{0,79}")


def _positive(text, pattern):
    return any(not _NEGATED.search(text[max(0, match.start()-120):match.start()]) for match in pattern.finditer(text))


def field_key(label):
    # A field identifier can be snake_case in a configured dataset. Preserve
    # mixed-case measurement suffixes while accepting common plural headings.
    name = " ".join(label.replace("_", " ").split())
    folded = normalized(name)
    mail = _MAIL.fullmatch(folded)
    if mail:
        return "public email" if mail[1] else "email"
    if _CONTACT.fullmatch(folded):
        return "public contact"
    if folded in {"names", "name"}:
        return "name"
    return " ".join(label_key(part) if len(part) <= 2 or any(c.isupper() for c in part[1:]) else part.casefold()
                    for part in name.split())


def _requested_names(text, *, repeated=False):
    """Read bounded column clauses. A count or an output verb is not a field."""
    for clause in re.split(r"[.!?;\n]\s*|,\s*(?=(?:include|show|return|provide) )", text):
        clause = clause.strip()
        fields = _FIELD_LIST.search(clause.casefold())
        alternative = _RETURN.search(clause.casefold())
        if fields and not _NEGATED.search(clause[:fields.start()].casefold()):
            start = fields.start(1)
        elif alternative and not re.match(COUNT_PATTERN, alternative[1]) and (
                re.search(r"\b(?:names?|e-?mails?|address(?:es)?)\b|,| and ", alternative[1])
                or re.search(r" (?:for (?:each|every)\b|per [\w-]+)", alternative[1])
                or repeated and re.fullmatch(r"[\w-]+", _FIELD_END.split(alternative[1], 1)[0])):
            start = alternative.start(1)
        elif " with " in clause.casefold() and " and " in clause.casefold().split(" with ")[-1]:
            start = clause.casefold().rindex(" with ") + 6
        else:
            continue
        selected = _FIELD_END.split(clause[start:].casefold(), 1)[0]
        # Use the same boundary as the independent answer verifier. The
        # collection heading is a proof obligation of its own, not a column.
        scoped = _SCOPED_FIELDS.fullmatch(clause)
        if scoped and start < scoped.end(1):
            selected = selected[:scoped.end(1) - start]
        for token in re.split(r", *(?:and )?| and | & ", clause[start:start+len(selected)], flags=re.I):
            token = re.sub(r"^(?:the|their|its|each|both) ", "", token.strip(), flags=re.I)
            if (not _LABEL.fullmatch(token) or re.match(COUNT_PATTERN, token.casefold()) or _COMPLETE.search(token.casefold())
                    or re.search(r"\b(?:sources?|references?|citations?|drafts?|reports?|changes?|pages?)\b",
                                 token, re.I)):
                continue
            yield field_key(token)


def _bounds_met(limit, size):
    return not limit or (not limit.unresolved and limit.minimum <= size
                         and (limit.maximum is None or size <= limit.maximum))


@dataclass(frozen=True)
class Outputs:
    fields: frozenset[str]
    drafts: bool
    report: bool
    recheck: bool
    exhaustive: bool
    pages: Limit | None
    sources: Limit | None
    independent: bool
    excluded: frozenset[str] = frozenset()

    def excludes(self, name):
        key = field_key(name)
        return (key in self.excluded or key == "public email" and bool({"email", "public contact"} & self.excluded))

    def source_gaps(self, urls):
        missing = []
        if self.pages and not _bounds_met(self.pages, len({canonical_key(url) for url in urls})):
            missing.append("source_pages")
        if self.sources and not _bounds_met(self.sources, len({domain_group(url) for url in urls})):
            missing.append("source_count")
        # Listing receipts contain one observation per selected identity.
        # They do not attest independent lineages for each substantive fact.
        if self.independent:
            missing.append("independent_support")
        return missing


_EXCLUSIONS = re.compile(
    r"\b(?:exclude|excluding|except|omit|without|(?:never|do not|don't) (?:show|include|return|output|provide)) "
    r"(?:(?:the|their) )?(?:(?:fields?|columns?) *: *)?([^.;!?\n]+)", re.I,
)


def _excluded_columns(instruction):
    for match in _EXCLUSIONS.finditer(instruction):
        labels = _FIELD_END.split(match[1], 1)[0]
        for token in re.split(r", *(?:(?:and|or) )?| (?:and|or|&) ", labels, flags=re.I):
            if _LABEL.fullmatch(token.strip()):
                yield field_key(token.strip())


def requested_outputs(objective, criteria=()):
    instructions = list(dict.fromkeys((" ".join(text.split()) for text in (objective, *criteria))))
    text = ". ".join(normalized(part) for part in instructions)
    # Multiple projection commands may be independent success criteria.
    # Treat a bare single label as a field only within a series of projections.
    repeated = len(re.findall(r"(?:^|[.!?;,]\s*)(?:" + _COMMAND + r"|include )", text)) > 1
    fields = {name for part in instructions for name in _requested_names(part, repeated=repeated)}
    # Contact mentions may appear after commas inside a negative field
    # list. Exclude that span, preserving positive requests elsewhere.
    contact_text = _EXCLUSIONS.sub(" ", text)
    if _positive(contact_text, _CONTACT):
        fields.add("public contact")
    for match in _MAIL.finditer(contact_text):
        if match[1] and not _NEGATED.search(contact_text[max(0, match.start()-120):match.start()]):
            fields.add("public email")
    # "Return <entity> names" may refer back to a counted subject. Keep
    # qualifiers such as "legal name" intact when they are not that subject.
    for key in tuple(fields):
        if key.endswith(" names"):
            noun = key.removesuffix(" names")
            forms = {noun + "s", noun + "es", noun.removesuffix("y") + "ies"}
            if any(re.search(rf"\b{re.escape(form)}\b", text) for form in forms):
                fields.remove(key)
                fields.add("name")
    # Reuse the same bounds parser, keeping pages separate from origins.
    pages = (re.sub(r"\bpages?\b", "sources", re.sub(r"\b(?:sources?|references?|citations?)\b", "items", part))
             for part in map(normalized, instructions) if re.search(r"\bpages?\b", part))
    return Outputs(frozenset(fields), _positive(text, _DRAFT), _positive(text, _REPORT),
                   _positive(text, _RECHECK), bool(_COMPLETE.search(text)) or any(
                       exhaustive_request(re.sub(r"\b(?:for|to) each\b", "", part, flags=re.I)) for part in instructions),
                   source_limit(pages), source_limit(instructions), _positive(text, _INDEPENDENT),
                   frozenset(name for part in instructions for name in _excluded_columns(part)))


def restrict_capture(request, group, capture):
    """Remove forbidden mappings and withhold cells from excerpts and candidate proofs."""
    if not request.excluded or not group.get("records"):
        return group, capture
    example = group["records"][0]["segments"]
    blocked = {i for i, cell in enumerate(example, 1) if request.excludes(cell["label"])}
    fields = [field for field in capture.fields if field.position not in blocked and not request.excludes(field.name)]
    if not blocked and len(fields) == len(capture.fields) and all(
            not request.excludes(c["label"]) for row in group["records"] for c in row["segments"]):
        return group, capture
    if capture.identity in blocked or not fields:
        raise ValueError("The requested exclusions preclude this record mapping")
    # Keep the observed positions unchanged, including when columns reorder.
    rows = [{**row, "segments": [
        {**cell, "value": ""} if request.excludes(cell["label"]) else cell for cell in row["segments"]
    ]} for row in group["records"]]
    return {**group, "records": rows}, capture.model_copy(update={"fields": fields})


def verified_columns(group, capture):
    """Do not let model-proposed aliases rename an unrelated observed cell."""
    example = group["records"][0]["segments"]
    approved = []
    labels = {}
    for row in group["records"]:
        for cell in row["segments"]:
            labels.setdefault(normalized(cell["label"]), set()).add(field_key(cell["label"]))
    for field in capture.fields:
        if field.position > len(example):
            continue
        label = example[field.position - 1]["label"]
        if not label or field_key(label) != field_key(field.name):
            continue
        # map_group uses a folded lookup for repeated headings. A later
        # heading with different case-sensitive units cannot prove a field.
        if labels[normalized(label)] == {field_key(label)}:
            approved.append(field.name)
    return approved


def additional_columns(example, required, selected):
    """Offer explicitly requested fields when the table provides a single exact heading."""
    columns = []
    keys = {field_key(name) for name in selected}
    for position, cell in enumerate(example, 1):
        label = cell["label"]
        name = field_key(label)
        if (name in keys or not _LABEL.fullmatch(label) or cell.get("truncated")
                or credential_name(label.replace(" ", "_")) or _SENSITIVE.search(name)):
            continue
        if name not in required and not (name == "public email" and required & {"public contact", "email"}):
            continue
        if sum(field_key(item["label"]) == name for item in example) == 1:
            columns.append({"name": label, "position": position})
            keys.add(name)
    return columns[:12 - len(selected)]


def _suitable(key, value):
    if isinstance(value, str):
        if absent_cell(normalized(value)):
            return False
        if key in {"email", "public email", "public contact"}:
            return bool(_ADDRESS.fullmatch(value) and ".." not in value and ".@" not in value)
        return True
    if key in {"name", "email", "public email", "public contact"}:
        return False
    return isinstance(value, int) or isinstance(value, float) and math.isfinite(value)


def field_gaps(request, fields, columns):
    if request.excluded and any(request.excludes(name) for name in columns):
        return True
    if not request.fields:
        return False
    available = set()
    for name in columns:
        key = field_key(name)
        if _suitable(key, fields.get(name)):
            available.add(key)
            if key == "public email":
                available.update(("email", "public contact"))
    return not request.fields <= available


def named_projection(instruction):
    """Read a scoped column request separately from free-form inquiry verbs."""
    clause = _SCOPED_FIELDS.fullmatch(instruction.strip())
    if not clause or re.match(COUNT_PATTERN, clause[1].casefold()) or re.match(
        r"(?:each|every)\b", clause[2], re.I
    ):
        return None
    fields = re.split(r",\s*(?:and )?| and | & ", clause[1], flags=re.I)
    if not 1 <= len(fields) <= 12 or not all(_LABEL.fullmatch(name) for name in fields):
        return None
    return fields, normalized(clause[2])


def projection_clauses(instruction):
    """Preserve independent clauses and the original criterion's citation scope."""
    parts = re.split(r"(?<=[.!?])\s+|[;\n]+|,\s*(?=(?:please )?(?:return|show|report|output|provide|give) )",
                     instruction, flags=re.I)
    requests, remaining = [], []
    for part in parts:
        if part.strip():
            (requests if named_projection(part) else remaining).append(part.strip())
    return requests, "\n".join(remaining)


def field_answer(instruction, observed, rows, memory):
    """Verify a named field request against the records actually being delivered.

    Page titles alone do not prove any values. Require the entire selected
    projection, the original observed heading and each row's capture receipt.
    This can resolve only the field question, never an additional clause.
    """
    from .outcomes import backed_by_capture
    from .review_protocol import digest

    if not rows or not memory:
        return False
    request = named_projection(instruction)
    if not request:
        return False
    fields, subject = request
    required = {field_key(name) for name in fields}
    if len(required) != len(fields):
        return False
    capture = memory.get("structured_capture") or {}
    scope = capture.get("scope") or []
    if len(scope) != 4 or not scope[2]:
        return False
    heading = normalized(scope[2])
    if not heading or subject != heading:
        # A qualified subset requires a separate classification of the
        # original request, with evidence from every selected record.
        if (not capture.get("restrict_to_objective") or not subject.startswith(heading + " for ")
                or instruction != memory["planning"]["specification"]["objective"]
                or not re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){0,3}", subject[len(heading) + 5:])
                or any(r.get("classification") != "match" or not r.get("classification_evidence") for r in rows)):
            return False
    current = list(capture.get("records", {}).values())
    if any(r.get("classification", "match") not in {"match", "excluded"} for r in current):
        return False
    expected = [r for r in current if r.get("classification", "match") == "match"]
    if sorted(map(digest, expected)) != sorted(map(digest, rows)):
        return False
    for row in rows:
        key = f"capture-{row['step_id']}"
        source = observed.get(key)
        if (not source or normalized(source["quote"].partition("\n")[0]) != heading
                or not backed_by_capture(row, source, memory.get("capture_receipts", {}))):
            return False
        labels = row.get("observed_labels", ())
        present = [field_key(name) for name in labels if _suitable(field_key(name), row["fields"].get(name))]
        if any(present.count(name) != 1 for name in required):
            return False
    return True


def missing_outputs(objective, criteria, result, memory, *, policy=None, dataset=None):
    """Check observed projections and authorized contributors, never prose claims."""
    from .outcomes import backed_by_capture
    from .report_review import publishable

    request = requested_outputs(objective, criteria)
    report = result.get("report") or {}
    rows = result.get("structured_records") or []
    if not (rows or report or dataset or result.get("directory") or memory.get("structured_capture")):
        # Standalone writing tasks can produce ordinary text. A per-record
        # deliverable remains required even if a route returned prose only.
        count = quantity_request(objective, criteria)
        per_record = (request.drafts or request.report or request.fields) and any(
            re.search(r"\b(?:(?:for|to) (?:each|every)|per [\w-]+)\b", part, re.I)
            for part in (objective, *criteria)
        )
        if (not per_record and (not count or count.get("unit") == "claims")
                and requested_operation(objective) != "enumeration"):
            return []
    missing = []
    if request.excluded and any(request.excludes(name) for row in rows for name in row["fields"]):
        missing.append("excluded_fields")
    if report:
        spec = memory["planning"]["specification"]
        if (spec["objective"] != objective or list(criteria) != spec["success_criteria"]
                or not publishable(result, memory)):
            return ["report_integrity"]
    if request.drafts and (not rows or len(report.get("drafts", ())) != len(rows)):
        missing.append("drafts")
    if request.report and not report:
        missing.append("report")
    if request.recheck and (not rows or report.get("rechecked") != len(rows) or report.get("pending_rechecks")):
        missing.append("second_observation")
    if dataset is not None:
        missing.extend(dataset.missing)
        if not rows:
            return missing
    capture = memory.get("structured_capture") or {}
    if request.exhaustive and not result.get("directory") and (
            not capture.get("exhaustive") or not capture.get("count_quote")
            or len(capture.get("records", {})) != capture.get("expected_count")):
        missing.append("inventory_coverage")
    if not rows:
        if request.fields:
            missing.append("required_fields")
        return missing + request.source_gaps(set())
    proofs = {key for check in result.get("verification", {}).get("checks", [])
              if check.get("met") is True for key in check["evidence_ids"]}
    observations = {source["id"]: source for source in result["evidence"]}
    receipts = memory.get("capture_receipts", {})
    urls = set()
    for row in rows:
        key = f"capture-{row['step_id']}"
        source = observations.get(key, {})
        if key not in proofs or not report and not backed_by_capture(row, source, receipts):
            return [*missing, "source_binding"]
        try:
            if sensitive_url(row["source_url"]):
                return [*missing, "source_authorization"]
            url = policy.check(row["source_url"]) if policy else normalize(row["source_url"])
        except ValueError:
            return [*missing, "source_authorization"]
        urls.add(url)
        if (not report and "required_fields" not in missing
                and field_gaps(request, row["fields"], row.get("observed_labels", ()))):
            missing.append("required_fields")
    return missing + request.source_gaps(urls)


def terminal_outputs(task, job, result):
    """Re-evaluate in the worker's current transaction, ignoring proposed totals."""
    snapshot = getattr(job, "snapshot", {}) or {}
    criteria = task.options.get("success_criteria", ())
    policy = Policy(snapshot["allowed_domains"], snapshot.get("configuration")) if "allowed_domains" in snapshot else None
    dataset = None
    if snapshot.get("extraction"):
        from sqlalchemy.orm import object_session
        from ..db import Job
        from .dataset_review import inspect_dataset
        from .planning import specification

        session = object_session(job) if isinstance(job, Job) else None
        if not session or task.job_id != job.id:
            raise ValueError("The extraction receipt requires the owned job transaction")
        spec = specification(task.objective, criteria, task.options, snapshot["allowed_domains"])
        dataset = inspect_dataset(session, job, requested_outputs(task.objective, criteria), final=True,
                                  output=result.get("artifact"), requested_format=spec["output_format"],
                                  requested_query=task.options.get("dataset_query"))
    return dataset, missing_outputs(task.objective, criteria, result, task.memory, policy=policy, dataset=dataset)
