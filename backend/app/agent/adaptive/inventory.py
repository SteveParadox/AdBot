"""Read-only inventory under the existing worker, step log, policy and directory limits.

Derive actionable edges from observed structural associations. Neither saved
frontiers nor fields from a previous conclusion are inputs on resume.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import time
from urllib.parse import urlsplit

from ...document_status import usable_document
from ...security import normalize
from ..contracts import Decision as BrowserAction
from ..directory import DirectoryCollection
from ..policy_memory import destination_restricted
from .evidence import MAX_CHARS, MAX_PASSAGES, Assessment, Passage, identity
from .logic import Evaluator, Status, fingerprint
from .observe import private_address, verify_render


def _stamp(step_id, observation):
    return fingerprint(
        [
            "observed/v1",
            step_id,
            observation["job_key"],
            observation["visit_id"],
            observation["captured_at"],
            observation["http_status"],
            observation["url"],
            observation["evaluator_digest"],
            observation["inventory"]["render"],
        ]
    )


def bind_step(step_id, job_id, data):
    """Seal host response metadata after assigning the durable step ID."""
    observation = dict(data, job_key=job_id)
    return dict(observation, observation_seal=_stamp(step_id, observation))


def check_visit(step, visit, now):
    """Independently compare the outer envelope with the SQL observation and HTTP visit."""
    data = step.observation
    if (
        visit is None
        or visit.id != data.get("visit_id")
        or visit.error
        or visit.job_id != step.job_id
        or step.job_id != data.get("job_key")
        or data["url"] != visit.final_url
        or data["http_status"] != visit.http_status
        or not (visit.visited_at <= step.created_at <= now)
        or not (int(visit.visited_at) <= data["captured_at"] <= int(step.created_at))
    ):
        raise ValueError("The inventory response does not match its recorded visit")


@dataclass(frozen=True, slots=True)
class Sheet:
    url: str
    step: int
    at: int
    read: dict
    usable: bool

    @classmethod
    def from_step(cls, step_id, observation, digest):
        raw = observation["url"]
        if (
            observation.get("evaluator_digest") != digest
            or not verify_render(observation["inventory"], raw)
            or type(observation["captured_at"]) is not int
            or type(step_id) is not int
            or step_id < 1
            or type(observation.get("visit_id")) is not int
            or not observation.get("job_key")
            or observation["captured_at"] > time.time()
            or observation.get("observation_seal") != _stamp(step_id, observation)
        ):
            raise ValueError("Unbound inventory observation")
        status = observation.get("http_status")
        return cls(
            raw,
            step_id,
            observation["captured_at"],
            observation["inventory"],
            status is not None and usable_document(status),
        )


@dataclass(frozen=True, slots=True)
class Lead:
    url: str
    step: int
    subject: str = ""

    def action(self):
        return BrowserAction(
            decision="NAVIGATE",
            url=self.url,
            confidence=1,
            observation="An authorized read was identified in an observed collection",
            reason=(
                "Inspect linked evidence for an unresolved requirement"
                if self.subject
                else "Continue through the observed collection to verify coverage"
            ),
            expected_result="Observe a new source and check the subject, fields and conditions",
        )


def _label(name):
    return identity(name).strip(":： ").casefold()


def _fields(definition, items):
    requested = definition.roles()["fields"]
    fields, sources, missing = {}, {}, []
    for key in requested:
        choices = []
        for sheet, row in items:
            if row["truncated"]:
                continue
            for label, val in row["fields"].items():
                if _label(label) == _label(key) and val and val in row["quote"]:
                    choices.append((val, sheet.step))
        if len({text for text, _ in choices}) == 1:
            fields[key], sources[key] = choices[0]
        else:
            missing.append(key)
    return fields, sources, missing


def passages(items):
    result = []
    for sheet, row in items:
        profile = row["role"] == "profile"
        text = row["text"]
        if text and text not in row["quote"]:
            raise ValueError("Source excerpt detached from its record")
        # Do not read adjacent cells as one sentence or a heading as a capability.
        values = [
            (key, row["fields"][key])
            for key, _ in sorted(row["offsets"].items(), key=lambda p: p[1])
            if row["fields"][key] and row["fields"][key] != row["name"]
        ]
        if row["role"] != "row" and text:
            values.insert(0, ("", text))
        for label, value in values or [("", "")]:
            if value and value not in row["quote"]:
                raise ValueError("Field detached from its observed record")
            if len(result) == MAX_PASSAGES:
                return None
            result.append(
                Passage(
                    subject=row["name"],
                    source=sheet.url,
                    step=sheet.step,
                    text=value or row["name"],
                    role="field" if label else "detail" if profile else "description",
                    label=label,
                    observed_at=sheet.at,
                    binding=row["binding"],
                    truncated=row["truncated"],
                    quality="observed" if value else "uncertain",
                    heading=sheet.read["heading"],
                )
            )
    return result


def _witnesses(items, facts):
    witnesses = []
    index = defaultdict(list)
    for fact in facts:
        index[fact.step, fact.binding].append(fact)
    for sheet, row in items:
        spans = []
        for fact in index[sheet.step, row["binding"]]:
            if fact.label:
                start = row["offsets"][fact.label]
            else:
                start = row["quote"].index(fact.text, len(row["name"]) if row["text"] else 0)
            if row["quote"][start : start + len(fact.text)] != fact.text:
                raise ValueError("The cited cell does not match its field")
            spans.append(
                dict(
                    reference=fact.reference, start=start, end=start + len(fact.text), role=fact.role, label=fact.label
                )
            )
        witnesses.append(
            dict(
                step_id=sheet.step,
                url=sheet.url,
                quote=row["quote"],
                binding=row["binding"],
                observed_at=sheet.at,
                spans=spans,
            )
        )
    return witnesses


def describe(spec, subject, items, assessment, *, earlier=(), clock=None):
    fields, sources, missing = _fields(spec, items)
    facts = passages(items)
    material = {
        "name": subject,
        "fields": fields,
        "field_sources": sources,
        "missing": missing,
        "witnesses": [],
        "classification": "unknown",
    }
    if facts is None or sum(len(f.text) for f in facts) > MAX_CHARS:
        return dict(material, limitation="context_capacity")
    material["witnesses"] = _witnesses(items, facts)
    # Just sharing a name is insufficient to join two distinct directory entries.
    public = [r for _, r in items if r["role"] != "profile"]
    if len({r["quote"] for r in public}) > 1 and (
        not public[0]["links"] or any(r["links"] != public[0]["links"] for r in public)
    ):
        return dict(material, limitation="identity_collision")
    now = max(sheet.at for sheet, _ in items) if clock is None else clock
    decision = assessment.read(facts, now=now)
    if earlier:
        # Changes on a read of the same page do not silently supersede
        # verified observations. A prior claim may oppose a current one,
        # but it can never fill a gap in the latest document.
        prior = passages(earlier)
        if (
            prior is None
            or len(prior) + len(facts) > MAX_PASSAGES
            or sum(len(f.text) for f in prior + facts) > MAX_CHARS
        ):
            return dict(material, limitation="context_capacity")
        with_prior = Assessment(spec, subject).read([*prior, *facts], now=now)
        disputed = any(
            old.status == Status.CONFLICT and new.status != Status.CONFLICT
            for old, new in zip(with_prior.findings, decision.findings, strict=True)
        )
        if disputed:
            material["witnesses"].extend(_witnesses(earlier, prior))
            return dict(
                material,
                limitation="changed_evidence",
                decision=decision.model_dump(mode="json"),
                dispute=with_prior.model_dump(mode="json"),
            )
    classification = {Status.SUPPORTED: "match", Status.CONTRADICTED: "excluded"}.get(decision.status, "unknown")
    if any(r["truncated"] or s.read["truncated"] for s, r in items):
        classification = "unknown"
    return dict(material, classification=classification, decision=decision.model_dump(mode="json"))


class AttributedDirectory(DirectoryCollection):
    """A worker-local read index. Decisions can be restored solely from AgentStep."""

    def __init__(self, definition: Evaluator, base, policy, *, max_rows, max_bytes):
        self.spec = definition
        self.digest = definition.identity
        self.base = policy.check(base)
        self.policy = policy
        if private_address(self.base):
            raise ValueError("The inventory requires a public read target")
        self.sheets = {}
        self._earlier = defaultdict(list)
        self._bytes = 0
        self._previous = (0, 0)
        self._readers = {}
        self._versions = {}
        self._retired = set()
        self._pending = ()
        self._next_read = self.base
        self._last_read = None
        self.items = {}
        super().__init__(definition.target, {}, max_rows=max_rows, max_bytes=max_bytes)

    @property
    def resume_url(self):
        return self._next_read

    def _admit(self, raw):
        if private_address(raw) or "#" in raw:
            return None
        try:
            url = self.policy.check(raw)
        except ValueError:
            return None
        home, proposed = urlsplit(self.base), urlsplit(url)
        return url if (home.scheme, home.netloc) == (proposed.scheme, proposed.netloc) else None

    def _connect(self):
        """Re-walk source edges on changes, invalidating unreachable details."""
        items = defaultdict(list)
        problems = set()
        totals = set()
        index_pages = []
        queue = deque([Lead(self.base, 0)])
        origins = {}
        rendered = set()
        leads = []
        while queue:
            lead = queue.popleft()
            url = lead.url
            if url in origins:
                if lead.subject != origins[url]:
                    problems.add("ambiguous_link")
                continue
            origins[url] = lead.subject
            current = self.sheets.get(url)
            if current is None:
                leads.append(lead)
                continue
            if not current.usable:
                problems.add("incomplete_response")
                continue
            read = current.read
            if read["truncated"]:
                problems.update(read["uncertain"] or ["clipped"])
            if not read["rows"]:
                problems.add("empty_response")
                continue
            if not lead.subject:
                contents = frozenset(fingerprint([row["name"], row["quote"], row["fields"]]) for row in read["rows"])
                repeated = contents.issubset(rendered)
                if repeated:
                    problems.add("repeated_page")
                rendered.update(contents)
                index_pages.append(url)
                total = read.get("total")
                if total is not None:
                    totals.add(total)
                # No more paging for identical content. A new detail for
                # an unresolved subject may still be decisive.
                for href in read["pages"] if not read["truncated"] and not repeated else ():
                    if dest := self._admit(href):
                        queue.append(Lead(dest, current.step))
                    else:
                        problems.add("unavailable_page")
            elif (
                len(read["rows"]) != 1
                or read["rows"][0]["role"] != "profile"
                or identity(read["rows"][0]["name"]) != lead.subject
            ):
                # A link was a lead, never a transfer of identity.
                problems.add("unbound_detail")
                continue
            for row in read["rows"]:
                name = identity(row["name"])
                if not name or not row["quote"] or row["name"] not in row["quote"]:
                    problems.add("ambiguous_subject")
                    continue
                if not lead.subject and row["role"] == "profile":
                    problems.add("unconfirmed_collection")
                if name not in items and len(items) >= self.max_rows:
                    problems.add("record_limit")
                    continue
                items[name].append((current, row))
                if not lead.subject and not read["truncated"]:
                    for href in row["links"]:
                        if dest := self._admit(href):
                            queue.append(Lead(dest, current.step, name))
        if len({name.casefold() for name in items}) != len(items):
            problems.add("ambiguous_subject")
        if not items:
            problems.add("empty")
        if len(totals) > 1 or (totals and len(items) not in totals):
            problems.add("count_mismatch")
        return items, leads, problems, totals, index_pages

    def record(self, step_id, observation):
        sheet = Sheet.from_step(step_id, observation, self.digest)
        url = self._admit(sheet.url)
        if not url or url not in (self._next_read, self._last_read):
            raise ValueError("Observation outside the authorized read path")
        if step_id <= self._previous[0] or sheet.at < self._previous[1]:
            raise ValueError("Inventory observation out of order")
        size = self.record_size(sheet.read)
        if self._bytes + size > self.max_bytes:
            raise ValueError("The authorized observation budget has been reached")
        self._next_read = self._last_read = url
        self._previous = step_id, sheet.at
        self._bytes += size
        previous = self.sheets.get(url)
        if previous and previous.usable and not previous.read["truncated"]:
            current = {identity(row["name"]): row for row in sheet.read["rows"]}
            for row in previous.read["rows"]:
                key = identity(row["name"])
                other = current.get(key, {})
                if any(other.get(k) != row.get(k) for k in ("quote", "fields", "text", "role")):
                    self._earlier[url, key].append((previous, row))
        self.sheets[url] = sheet
        self._summarize()

    def _summarize(self):
        items, leads, issues, totals, index_pages = self._connect()
        used = 0
        records = {}
        versions = {}
        for name, pieces in items.items():
            stamp = fingerprint([self._previous[1] // 86400, [(p.step, r["binding"]) for p, r in pieces]])
            if name in self._versions and self._versions[name][0] == stamp:
                result = self.state["records"][name]
                size = self._versions[name][1]
            else:
                reader = self._readers.get(name) or Assessment(self.spec, name)
                prior = [part for p, _ in pieces for part in self._earlier.get((normalize(p.url), name), ())]
                result = describe(self.spec, name, pieces, reader, earlier=prior, clock=self._previous[1])
                self._readers[name] = reader
                size = self.record_size(result)
            if used + size > self.max_bytes:
                issues.add("payload_limit")
                break
            used += size
            records[name] = result
            versions[name] = (stamp, size)
        self._versions = versions
        self._readers = {k: self._readers[k] for k in records}
        self.items = {name: items[name] for name in records}
        self._pending = tuple(
            lead
            for lead in leads
            if not lead.subject
            or (
                lead.subject in records
                and (
                    records[lead.subject]["classification"] == "unknown"
                    or records[lead.subject]["classification"] == "match"
                    and records[lead.subject]["missing"]
                )
            )
        )
        self.state = {
            "version": 1,
            "entity": self.entity,
            "evaluator_digest": self.digest,
            "collection_url": self.base,
            "pages": index_pages,
            "records": records,
            "record_bytes": used,
            "totals": sorted(totals),
            "attempted": len(self._retired),
            "outstanding": len(self._pending),
            "issues": sorted(issues),
            "terminal": not self._pending and not issues,
            "sources": [{"step_id": s.step, "render": s.read["render"]} for s in self.sheets.values()],
        }

    def available(self, memory):
        return [
            lead
            for lead in self._pending
            if lead.url not in self._retired and not destination_restricted(memory, lead.url)
        ]

    def propose(self, memory):
        leads = self.available(memory)
        if not leads:
            return None

        # Prefer fresh coverage, then cases for which several gaps can be
        # investigated with a single detail read. Stable ties use display order.
        def value(link):
            if not link.subject:
                return (1, 0)
            entry = self.state["records"][link.subject]
            return (0, len(entry["missing"]) + len(entry.get("decision", {}).get("gaps", ())))

        return max(leads, key=value).action()

    def issued(self, url):
        dest = normalize(url)
        if dest in self._retired or not any(dest == lead.url for lead in self._pending):
            raise ValueError("Cannot follow an unobserved or retired read")
        lead = next(item for item in self._pending if dest == item.url)
        source = next((s for s in self.sheets.values() if s.step == lead.step), None)
        if not source or not verify_render(source.read, source.url) or not source.usable or source.read["truncated"]:
            raise ValueError("Missing source for the proposed read")
        self._retired.add(dest)
        self._next_read = dest

    def replay(self, steps):
        for step in steps:
            self.record(step.id, step.observation)
            action = step.decision or {}
            if action.get("decision") == "NAVIGATE":
                self.issued(action["url"])
                if step.status != "succeeded":
                    self._next_read = self._last_read
            elif action.get("decision") not in (None, "VERIFY_COLLECTION"):
                raise ValueError("Unexpected action in read-only history")


def open_inventory(runner):
    """Never navigate to a URL recovered from saved working memory."""
    from sqlalchemy import select
    from ...config import settings
    from ...db import AgentStep, PageVisit, transaction
    from ...jobs import owned_job

    cfg = settings()
    reader = AttributedDirectory(
        runner.evaluator,
        runner.snapshot["base_url"],
        runner.policy,
        max_rows=cfg.agent_collection_max_rows,
        max_bytes=cfg.agent_collection_max_bytes,
    )
    with transaction() as db:
        job = owned_job(db, runner.id, runner.token)
        if job.pages_visited >= runner.cfg["max_pages"]:
            raise ValueError("Session page limit reached before restore")
        rows = db.scalars(
            select(AgentStep)
            .where(AgentStep.job_id == runner.id)
            .order_by(AgentStep.number)
            .limit(runner.options["max_steps"] + 1)
        ).all()
        if len(rows) > runner.options["max_steps"]:
            raise ValueError("Observation history exceeds the current budget")
        visits = {v.id: v for v in db.scalars(select(PageVisit).where(PageVisit.job_id == runner.id))}
        for row in rows:
            check_visit(row, visits.get(row.observation.get("visit_id")), time.time())
        reader.replay(rows)
    return reader
