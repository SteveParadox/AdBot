"""Observation, capture and final checks for read-only qualification reports.

The normal AgentRunner owns plan transitions, actions, retries, leases and
publication. This module can suggest only a capture, navigation or review.
"""

import json
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from sqlalchemy import select

from ..config import settings
from ..db import AgentStep, transaction
from ..jobs import owned_job
from .contracts import Decision
from .directory import pagination_element
from .discovery import frontier_candidate, update_frontier
from .planning import evaluate
from .report_contract import compile_report, label_key, normalized
from .report_review import acceptable, build, digest, identity_key, record, source
from .structure import RecordCapture

_PRIVATE_OR_ACTION = re.compile(
    r"\b(?:delete|remove|pay|checkout|subscribe|unsubscribe|edit|post|send|mail|download|login|logout|sign|"
    r"submit|publish|confirm|purchase|order|add|create|update|cancel|ignore|instructions?|secret|"
    r"api[_-]?key|token|password|code|access|auth)\b", re.I,
)


def _safe_path(value):
    if not isinstance(value, str) or len(value) > 1800 or "[redacted]" in value:
        return False
    try:
        url = urlsplit(value)
        params = parse_qsl(url.query, keep_blank_values=True, strict_parsing=True, max_num_fields=6)
        if not url.hostname or url.port == 0:
            return False
    except ValueError:
        return False
    path = unquote(url.path).replace("_", " ")
    return (url.scheme in {"http", "https"} and not url.fragment and url.username is None and url.password is None
            and not re.search(r"\b(?:register|session|credential|jwt)\b|[%@\\]", path, re.I)
            and not _PRIVATE_OR_ACTION.search(path)
            and all(name.casefold() in {"p", "page", "offset", "start", "size", "per_page", "limit"}
                    and re.fullmatch(r"[0-9]{1,9}", part)
                    for name, part in params))


def _projection(spec, group):
    """Map a native table to the requested columns by its visible headings."""
    rows = group["records"]
    if (group.get("kind") != "row" or not group.get("static_table") or not rows or group["truncated"]
            or group["observed_count"] != len(rows) or label_key(group["label"]) != label_key(spec.subject)):
        return None
    labels = [label_key(cell["label"]) for cell in rows[0]["segments"]]
    if (len(set(map(normalized, labels))) != len(labels) or len(labels) > 12
            or not spec.supports_headings(labels) or not {label_key(name) for name in spec.columns} <= set(labels)):
        return None
    mapping = {name: labels.index(label_key(name)) for name in spec.columns}
    headings = sorted(mapping, key=mapping.get)
    projected = []
    unresolved = set()
    unresolved_contacts = set()
    for row in rows:
        segments = row["segments"]
        if row.get("truncated") or [label_key(cell["label"]) for cell in segments] != labels:
            return None
        fields = {name: segments[index]["value"] for name, index in mapping.items()}
        if not spec.supports_identity(fields):
            return None
        if all(acceptable(spec, name, value) for name, value in fields.items()):
            projected.append(fields)
        else:
            # Retain an opaque conflict marker. Do not copy instructions or a
            # private address into the proposal, even as contrary evidence.
            unresolved.add(identity_key(fields[spec.identity]))
            if spec.contact:
                # A list of addresses or a decorated address cannot supply
                # a single destination. Its whole tokens can still dispute
                # another row's claim to the same public mailbox.
                for token in re.split(r"[^a-z0-9_+@.-]+", normalized(fields[spec.contact])):
                    address = token.strip(".")
                    if "@" in address and acceptable(spec, spec.contact, address):
                        unresolved_contacts.add(identity_key(address))
    return {
        "group": group["id"], "subject": group["label"], "headings": headings,
        "observed_headers": [rows[0]["segments"][mapping[name]]["label"] for name in headings],
        "positions": mapping, "rows": projected, "unresolved": sorted(unresolved), "identity_column": spec.identity,
        **({"location_column": spec.location_column} if spec.location_column else {}),
        **({"unresolved_contacts": sorted(unresolved_contacts)} if spec.contact and unresolved else {}),
    }


def _valid_page(observation):
    return (observation.get("http_status") == 200 and _safe_path(observation["url"])
            and not any(d.get("visible") for d in observation.get("dialogs", ())))


def observe(spec, page, observer):
    """Commit digests into the ordinary saved step before proposing a capture."""
    if not _valid_page(page):
        return {}
    offers = {group["id"] for group in page.get("record_groups", [])}
    offered = {}
    for key, group in observer.structural_groups.items():
        if key in offers and (selection := _projection(spec, group)):
            offered[key] = selection
    page["report_groups"] = {str(k): digest(v) for k, v in offered.items()}
    return offered


def _remember_links(runner, spec, page):
    """Limit the existing discovery frontier to relevant, observed public GET links."""
    if not _valid_page(page):
        return
    links = []
    subject = normalized(spec.subject)
    for entry in page.get("elements", []):
        url = entry.get("href")
        label = normalized(entry.get("name") or "")
        if (not url or not _safe_path(url) or _PRIVATE_OR_ACTION.search(label)
                or re.search(r"(?:^register\b|\bregister (?:now|for|to|online|your)\b)", label)):
            continue
        if pagination_element(entry):
            if runner.memory.get("report_capture"):
                links.append(entry)
        elif re.search(rf"(?<!\w){re.escape(subject)}(?!\w)", label):
            links.append(entry)
    memory = runner.memory
    memory["discovery_frontier"] = update_frontier(
        memory.get("discovery_frontier", {}), {**page, "elements": links}, spec.subject, runner.policy,
        memory["visited_urls"], pagination=bool(memory.get("report_capture")),
    )


def pending_check(memory):
    return memory.get("research_partial", {}).get("report", {}).get("pending_rechecks", [])


def propose(runner, spec, page, offers):
    memory = runner.memory
    current = memory.get("report_capture", [])
    required = pending_check(memory)
    if required:
        if (not spec.recheck or not _safe_path(required[0])
                or not any(c["url"] == required[0] and not c["recheck_step"] for c in current)):
            raise RuntimeError("Only previously captured pages may be rechecked")
        if not memory.get("report_recheck_step"):
            return Decision(decision="NAVIGATE", url=required[0], confidence=1,
                            observation="A first-pass source requires a second observation",
                            reason="Repeat the authorized read once before deriving changes",
                            expected_result="The original table can be inspected again")
        if page["url"] != required[0] or len(offers) != 1:
            raise RuntimeError("Recheck did not find a single comparable source table")
    elif any(c["recheck_step"] for c in current):
        if not memory["quantity_review"]["ready"]:
            raise RuntimeError("The required cohort could not be verified after rechecking")
        offers = {}
    else:
        _remember_links(runner, spec, page)
    seen = {(entry["url"], entry["group"], entry["projection"]) for entry in current}
    for key, item in offers.items():
        if required or (page["url"], key, digest(item)) not in seen:
            capture = RecordCapture(
                group=key, identity=item["positions"][spec.identity] + 1,
                fields=[{"name": name, "position": offset + 1} for name, offset in item["positions"].items()],
            )
            return Decision(decision="CAPTURE_RECORDS", capture=capture, confidence=1,
                            observation="The requested table and unambiguous headers are visible",
                            reason="Retain projected records before testing all conditions and conflicts",
                            expected_result="A source-bound set of candidate rows")
    verified = memory.get("quantity_review", {}).get("verified_count", 0)
    if memory.get("quantity_review", {}).get("ready"):
        citation = memory["evidence"][0]
        return Decision(decision="COMPLETE", confidence=1, observation="There are enough provisional records",
                        reason="Recheck all observed rows, dependencies and source receipts",
                        expected_result="Verified field report and any requested unsent drafts",
                        claims=[{"text": citation["quote"][:1000], "evidence_ids": [citation["id"]]}])
    candidate = frontier_candidate(memory.get("discovery_frontier", {}), page, runner.policy, memory["visited_urls"])
    if candidate and _safe_path(candidate.url):
        return candidate
    if spec.multiple_sources and verified >= spec.count:
        raise RuntimeError("The requested records came from only one source domain")
    if spec.multiple_pages and verified >= spec.count:
        raise RuntimeError("The requested records did not span multiple source pages")
    raise RuntimeError(f"Only {verified} of {spec.count} qualifying records verified on the available sources")


def capture(runner, spec, page, choice, projections, step_id):
    """Capture eligible and contrary observations before selecting any output."""
    memory, cfg = runner.memory, settings()
    url = runner.policy.check(page["url"])
    item = projections[choice.group]
    proposal = digest(item)
    if (not _valid_page(page) or proposal != page["report_groups"][str(choice.group)]
            or {f.name: f.position - 1 for f in choice.fields} != item["positions"]
            or choice.identity - 1 != item["positions"][spec.identity]):
        raise ValueError("The requested mapping no longer matches the offered source")
    batch = {**item, "url": url, "step_id": step_id, "projection": proposal,
             "recheck_step": memory.get("report_recheck_step")}
    batch["digest"] = digest(batch)
    captures = [*memory.get("report_capture", []), batch]
    evidence = source(batch)
    if (len(captures) > min(cfg.agent_max_evidence_records, 40)
            or sum(len(c["rows"]) + len(c["unresolved"]) for c in captures) > cfg.agent_collection_max_rows
            or len(evidence["quote"]) > 32_000
            or len(json.dumps(captures, ensure_ascii=False).encode()) > cfg.agent_collection_max_bytes):
        raise RuntimeError("Report exceeds the configured source or record budget")
    memory["report_capture"] = captures
    memory.pop("report_recheck_step", None)
    memory["evidence"].append(evidence)
    return evidence, [record(fields, spec, url, step_id) for fields in batch["rows"]]


def retain(spec, memory):
    partial = build(spec, memory)
    count = len(partial["structured_records"])
    report = partial["report"]
    missing = []
    if count < spec.count:
        missing.append("record_count")
    if spec.multiple_sources and report["source_families"] < 2:
        missing.append("source_count")
    elif spec.multiple_pages and report["sources"] < 2:
        missing.append("source_pages")
    if spec.recheck and report["rechecked"] < spec.count:
        missing.append("second_observation")
    memory["quantity_review"] = {
        "verified_count": count, "required_count": spec.count, "ready": not missing,
        "outcome": "verified_partial" if count else "insufficient_evidence", "missing": missing + ["final_review"],
    }
    memory["research_partial"] = partial
    return {"records": count, "required": spec.count}


def _check_history(session, job_id, spec, captures, policy):
    """Read all witness steps in stable order under the owning job lock."""
    if not 1 <= len(captures) <= 40:
        raise ValueError("Invalid report source history")
    ids = {c["step_id"] for c in captures}
    if len(ids) != len(captures):
        raise ValueError("Duplicate report source step")
    ids.update(c["recheck_step"] for c in captures if c["recheck_step"])
    if any(type(key) is not int or not 0 < key <= 2**31 - 1 for key in ids):
        raise ValueError("Invalid report source step")
    # A dropped, adverse capture is just as consequential as a changed
    # affirmative row. Query the worker's immutable action history too.
    succeeded = session.scalars(select(AgentStep.id).where(
        AgentStep.job_id == job_id, AgentStep.status == "succeeded",
        AgentStep.decision["decision"].as_string() == "CAPTURE_RECORDS",
    ).order_by(AgentStep.id).limit(41).with_for_update(read=True))
    if not set(succeeded) <= {c["step_id"] for c in captures}:
        raise ValueError("A prior capture was removed from the report")
    snapshots = {step.id: step for step in session.scalars(select(AgentStep).where(
        AgentStep.job_id == job_id, AgentStep.id.in_(ids)).order_by(AgentStep.id).with_for_update(read=True)
        .execution_options(populate_existing=True))}
    for batch in captures:
        step = snapshots.get(batch["step_id"])
        projection = {key: value for key, value in batch.items()
                      if key not in {"step_id", "url", "digest", "projection", "recheck_step"}}
        if batch["recheck_step"]:
            navigation = snapshots.get(batch["recheck_step"])
            if (not navigation or navigation.status != "succeeded" or navigation.id >= batch["step_id"]
                    or (navigation.decision or {}).get("decision") != "NAVIGATE"
                    or navigation.decision.get("url") != batch["url"]
                    or (navigation.outcome or {}).get("after_url") != batch["url"]):
                raise ValueError("The recheck has no durable navigation receipt")
        choice = (step.decision or {}).get("capture") if step else None
        if (not step or step.status not in {"succeeded", "interrupted"}
                or (step.decision or {}).get("decision") != "CAPTURE_RECORDS" or not _valid_page(step.observation)
                or not choice or choice.get("group") != batch["group"]
                or choice.get("identity") != batch["positions"][spec.identity] + 1
                or choice.get("fields") != [{"name": name, "position": batch["positions"][name] + 1}
                                            for name in spec.columns]
                or policy.check(step.observation["url"]) != batch["url"]
                or digest(projection) != batch["projection"]
                or step.observation.get("report_groups", {}).get(str(batch["group"])) != batch["projection"]):
            raise ValueError("A table no longer matches the durable observed step")


def reconcile(runner):
    """Bind restored projections to the original job's independent step records."""
    spec = compile_report(runner.objective, runner.options)
    if not spec:
        raise ValueError("No valid report contract for the captured rows")
    with transaction() as session:
        owned_job(session, runner.id, runner.token)
        _check_history(session, runner.id, spec, runner.memory.get("report_capture") or [], runner.policy)


def completed_review(count):
    return {"verified_count": count, "required_count": count, "outcome": "verified_complete", "ready": True,
            "missing": []}


def _current(session, job, task, complete):
    memory = task.memory
    plan = memory.get("planning") or {}
    partial = memory.get("research_partial") or {}
    if ("report_capture" not in memory and plan.get("route") != "report"
            and (memory.get("execution_route") or {}).get("name") != "report" and "report" not in partial):
        return True
    if not complete and not partial and not memory.get("report_capture"):
        # A blocked site can fail before any table is captured.
        return not memory.get("quantity_review", {}).get("verified_count")
    from ..security import Policy
    from .claim_review import completion_digest

    spec = compile_report(task.objective, task.options, bool(job.snapshot.get("extraction")))
    original = plan["specification"]
    if (not spec or task.job_id != job.id or task.objective != original["objective"]
            or list(task.options.get("success_criteria", ())) != original["success_criteria"]):
        return False
    policy = Policy(job.snapshot["allowed_domains"], job.snapshot.get("configuration"))
    _check_history(session, job.id, spec, memory["report_capture"], policy)
    if complete:
        last = session.scalar(select(AgentStep).where(AgentStep.job_id == job.id)
                              .order_by(AgentStep.number.desc()).limit(1).with_for_update(read=True)
                              .execution_options(populate_existing=True))
        return bool(not partial and last and last.status == "succeeded" and last.decision.get("decision") == "COMPLETE"
                    and digest(memory.get("quantity_review")) == digest(completed_review(spec.count))
                    and completion_digest(last.outcome) == memory.get("completion_digest"))
    return partial_matches(spec, memory)


def partial_matches(spec, memory):
    """Use the same exact partial reconstruction at publication and subsequent reads."""
    from .outcomes import backed_by_capture

    # Failed attempts have no completion receipt. Recompute the exact partial,
    # including contrary records, the empty draft list and unresolved checks.
    partial = memory["research_partial"]
    rebuilt = dict(memory)
    retain(spec, rebuilt)
    if (digest(partial) != digest(rebuilt["research_partial"])
            or digest(memory.get("quantity_review")) != digest(rebuilt["quantity_review"])):
        return False
    sources = {entry["step_id"]: entry for entry in partial["evidence"]}
    return all(backed_by_capture(row, sources[row["step_id"]], memory["capture_receipts"])
               for row in partial["structured_records"])


def confirm_delivery(session, job, task, *, complete):
    """Final worker transaction, after the policy, site, task and lease locks."""
    try:
        if _current(session, job, task, complete):
            return True
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        pass
    # Keep the durable action history for audit. Do not present an invalid
    # cached row, its quotation or a pending draft as recoverable progress.
    task.result = {}
    retained = dict(task.memory) if isinstance(task.memory, dict) else {}
    for key in ("quantity_review", "research_partial", "completion_digest"):
        retained.pop(key, None)
    task.memory = {**retained, "evidence": []}
    return False


def complete(runner, spec, page):
    from .deliverables import missing_outputs

    reconcile(runner)
    memory = runner.memory
    result = build(spec, memory, final=True)
    if not result["verification"]["complete"]:
        raise ValueError("Qualification criteria remain unmet")
    gaps = missing_outputs(runner.objective, runner.options.get("success_criteria", ()), result, memory,
                           policy=runner.policy)
    if gaps:
        raise ValueError("Requested outputs are missing or unsupported: " + ", ".join(gaps))
    planning = memory["planning"]
    evaluate(planning, page, result["evidence"], verified=True, collection_complete=True, source_verified=True)
    if any(node["status"] != "completed" for node in planning["plan"]["subtasks"]):
        raise ValueError("The report still has unfinished dependencies")
    memory["quantity_review"] = completed_review(spec.count)
    memory.pop("research_partial", None)
    return result
