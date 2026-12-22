"""Bind a single-source factual request to a rendered, authorized document.

The source comes from the literal task, never a proposed plan or a quote.
A link can identify an opaque path on a site with a shared document title.
Retain its step for independent replay at publication, not a second raw URL.
"""

import re
from urllib.parse import unquote, urlsplit

from ..document_status import usable_document
from .discovery import requested_link, source_identity, source_names, source_suffix
from .policy_memory import destination_restricted
from .research import destination_key, rendered_context
from .review_protocol import digest, observed_context, provenance
from .routing import QUESTION_PREFIX, factual_question

_REFERENCE = re.compile(
    r"\b(?:according to|based on|as reported by|(?:use|cite) only|only (?:use|cite)) "
    r"([^.,?!;]{1,140})[.?!]?$", re.I,
)
# A reference to a presentation format alone supplies no document identity.
_GENERIC = re.compile(
    r"(?:(?:the|a|this|that|current|provided|summary|reference|above|following) )*"
    r"(?:table|page|chart|data|source|document|site|website|text|profile|article|report)", re.I,
)
_LIVE = re.compile(r"\b(?:current(?:ly)?|now|today|latest|presently|up[- ]to[- ]date|right now)\b", re.I)


def _reference(prefix):
    value = prefix["reference"]
    if not value or _GENERIC.fullmatch(value):
        return None
    marker = prefix["attribution"].lower()
    if marker in {"according to", "based on", "as reported by"}:
        return value
    # "From", "using", "on" and "in" can introduce a time range, unit,
    # place or format. Require a literal name before using these to bind a URL.
    parts = value.split()
    if value[0] in "\"'“‘" or _GENERIC.fullmatch(parts[-1]):
        return value
    proper = sum(word[0].isupper() and word.lower() != "the" for word in parts)
    if not proper or marker == "on" or re.fullmatch(r"units?|formats?|dates?|notation|precision", parts[-1], re.I):
        return None
    if marker in {"in", "from"}:
        from ..research.evidence import COUNTRY_PATTERN
        from ..research.integrity import event_precision

        if COUNTRY_PATTERN.fullmatch(value.casefold().removeprefix("the ")):
            return None
        if all(word.isdigit() or word.casefold() in {"to", "through", "until", "and"}
               or event_precision(word, "month") or event_precision(word, "day") for word in parts):
            return None
    if marker == "in" and not (parts[0].lower() == "the" and proper > 1):
        return None
    return value


def required_source(objective, criteria=()):
    """Read the open directive and attribution separately from the route.

    Multiple distinct named requirements are never silently reduced to the
    first one. This shortcut only supports a single identifiable document.
    """
    if not objective or ("?" not in objective and not factual_question(objective, compound=True)):
        return None
    names = {}
    for text in dict.fromkeys((objective, *criteria)):
        text = " ".join(text.split())
        prefix = re.match(QUESTION_PREFIX, text, re.I)
        candidates = [prefix["destination"], _reference(prefix)]
        if (match := _REFERENCE.search(text.split("?", 1)[0])) and not _GENERIC.fullmatch(match[1]):
            candidates.append(match[1])
        for value in candidates:
            if value:
                names.setdefault(tuple(source_names(value)[0]), value)
    if len(names) > 1:
        raise ValueError("Different required sources need separate evidence checks")
    return next(iter(names.values()), None)


def _location(page):
    return digest(destination_key(page["url"]))


def expect_link(memory, destination):
    """Pin a distinct requested link before reading evidence from its index.

    The index may share its title with the destination. A failed read or a
    changed link after restoration cannot make the index a substitute.
    """
    location = digest(destination_key(destination))
    return memory.setdefault("source_anchor", {"location": location})["location"] == location


def _asks_about_destination(memory, short):
    """A report can contain named records other than the report itself."""
    objective = memory.get("planning", {}).get("specification", {}).get("objective", "")
    text = " ".join(objective.split())
    directive = re.match(QUESTION_PREFIX, text, re.I)
    if not directive["destination"]:
        return False
    question = text[directive.end():]
    tokens = source_names(question)[0]
    return bool(re.search(r"\b(?:it|he|she|they|his|her|their|its)\b", question, re.I)
                or (short and any(tokens[i:i + len(short)] == short for i in range(len(tokens)))))


def _matches(name, page, anchor, memory):
    if not usable_document(page.get("http_status")):
        return False
    if anchor and _location(page) != anchor["location"]:
        return False
    title = page.get("title", "")
    match = source_identity(name, title, page["url"])
    if match == "conflict":
        return False
    full, short = source_names(name)
    chunks = page.get("research_chunks", ())
    # A matching title does not override a different named record
    # governing every available excerpt. Check before candidate capture.
    headings = {chunk.get("heading") or "" for chunk in chunks}
    if len(headings) == 1 and _asks_about_destination(memory, short):
        heading = next(iter(headings))
        words = heading.split()
        if (len(words) >= 2 and all(word[0].isupper() for word in words)
                and source_names(heading)[0] not in (full, short)
                and source_names(title)[0] in (full, short)
                and not all(_explicit_actor(chunk["quote"], full, short) for chunk in chunks)):
            return False
    # A literal path can identify a link, but cannot make an unrelated
    # document's text evidence for that source. Require a rendered name
    # or corroborating edition. An index can still share an opaque linked
    # page's site title when that page supplies no competing heading.
    if chunks and source_names(title)[0] not in (full, short):
        edition = (match == "full" and any(re.search(r"\d", word) for word in full)
                   and source_suffix(full, source_names(title)[0]))
        if not edition and not (match == "unknown" and not any(c.get("heading") for c in chunks)):
            if not all(source_names(c.get("heading") or "")[0] in (full, short) for c in chunks):
                return False
    if match == "full":
        return True
    if match == "short":
        qualifiers = full[len(short):]
        parent = unquote(urlsplit(page["url"]).path.rstrip("/").rsplit("/", 1)[0])
        # A request may append a page type to a proper name. Require an
        # observed qualifier outside that closed presentation vocabulary.
        return (qualifiers[-1] in {"profile", "page"} and set(qualifiers[:-1]) <= set(source_names(parent)[0])
                or any(f" {' '.join(full)} " in f" {' '.join(source_names(chunk['quote'])[0])} "
                       for chunk in page.get("research_chunks", ())))
    return bool(full == short and anchor and "redirect" not in anchor and anchor.get("link_step") and (
        not title or anchor["shared_title"] == digest(title)
    ))


def _canonical_read(name, before, after, destination, redirect, memory):
    """The final document must identify itself without a shared-title shortcut."""
    if (not name or not isinstance(redirect, dict) or type(redirect.get("visit")) is not int
            or not 0 < redirect["visit"] <= 2**31 - 1 or type(redirect.get("status")) is not int
            or redirect["status"] not in (301, 302, 303, 307, 308) or after.get("http_status") != 200
            or not after.get("research_chunks")):
        return False
    final = after["url"]
    shorter, longer = sorted((destination, final), key=len)
    return (not shorter.endswith("/") and not any(c in shorter for c in "?#")
            and longer == shorter + "/" and _location(before) != _location(after)
            and not destination_restricted(memory, final) and _matches(name, after, None, memory))


def bind_link(memory, before, after, step_id, destination, *, name=None, redirect=None):
    """Only called after executing the unique requested ordinary link."""
    if not (usable_document(before.get("http_status")) and usable_document(after.get("http_status"))):
        return False
    anchor = {"location": _location(after), "link_step": step_id, "shared_title": digest(before.get("title", ""))}
    if destination_key(after["url"]) != destination_key(destination):
        # Observing the index for a current-information request records
        # an empty set of eligible excerpts before the link is followed.
        pin = {"location": digest(destination_key(destination))}
        if (memory.get("source_anchor") not in (pin, {**pin, "current": []})
                or not _canonical_read(name, before, after, destination, redirect, memory)):
            return False
        anchor["redirect"] = digest([step_id, destination, after["url"], redirect])
    memory["source_anchor"] = anchor
    return "redirect" in anchor


def _confirmed_redirect(session, task, policy, name, step, destination, anchor):
    """Recheck both sides of the observed hop and the job's own visit at publication."""
    from ..db import PageVisit

    redirect = step.outcome.get("source_redirect")
    after = step.outcome.get("evidence_observation")
    if (not after or not _canonical_read(name, step.observation, after, destination, redirect, task.memory)
            or _location(after) != anchor["location"] or after["url"] != step.outcome.get("after_url")
            or digest([step.id, destination, after["url"], redirect]) != anchor["redirect"]):
        return False
    try:
        if policy.check(after["url"]) != after["url"]:
            return False
    except ValueError:
        return False
    visit = session.get(PageVisit, redirect["visit"])
    return bool(visit and visit.job_id == task.job_id and not visit.error and visit.http_status == 200
                and visit.requested_url == destination and visit.final_url == after["url"])


def _fingerprint(row):
    return digest([row["quote"], observed_context(row)])


def _observed(page):
    return {_fingerprint({"quote": chunk["quote"], **rendered_context(chunk, page.get("title", ""))})
            for chunk in page.get("research_chunks", ())}


def selection_context(memory, name, page, quote):
    """Manual extraction has the same source and field constraints as automatic capture."""
    anchor = memory.get("source_anchor")
    chunks = [chunk for chunk in page.get("research_chunks", ()) if chunk["quote"] == quote]
    if not anchor or not _matches(name, page, anchor, memory) or len(chunks) != 1:
        raise ValueError("Choose one observed excerpt on the requested source")
    return rendered_context(chunks[0], page.get("title", ""))


def observe(memory, name, page):
    """Track the latest read of a required URL without replacing history."""
    if not name:
        return True
    anchor = memory.get("source_anchor")
    accepted = _matches(name, page, anchor, memory)
    if accepted and not anchor:
        anchor = memory["source_anchor"] = {"location": _location(page)}
    if anchor:
        if accepted:
            anchor["identity"] = digest(name)
            # Bind explicit statements under a different section heading
            # to the observed quote and context, never a supplied heading.
            full, short = source_names(name)
            if _asks_about_destination(memory, short):
                anchor["explicit"] = sorted({
                    _fingerprint({"quote": c["quote"], **rendered_context(c, page.get("title", ""))})
                    for c in page.get("research_chunks", ())
                    if c.get("heading") and source_names(c["heading"])[0] not in (full, short)
                    and _explicit_actor(c["quote"], full, short)
                })
        spec = memory["planning"]["specification"]
        if _LIVE.search(" ".join((spec["objective"], *spec.get("success_criteria", ())))):
            anchor["current"] = sorted(_observed(page)) if accepted else []
            anchor.pop("standalone_field", None)
            chunks = page.get("research_chunks", ())
            if accepted and len(chunks) == 1 and chunks[0].get("standalone_field") is True:
                anchor["standalone_field"] = True
    return accepted


def _explicit_actor(text, full, short):
    """Require the requested name before the predicate, not a later mention."""
    verb = re.search(r"\b(?:is|are|was|were|has|have|had|can|will)\b", text, re.I)
    if verb:
        return source_names(text[:verb.start()])[0] in (full, short)
    tokens = re.findall(r"[^\W_]+", text)
    if tokens and tokens[0].casefold() in {"the", "a", "an"}:
        tokens = tokens[1:]
    for actor in (full, short):
        if actor and len(tokens) > len(actor) and [w.casefold() for w in tokens[:len(actor)]] == actor:
            # Reject additional distinguishing proper names and editions.
            return tokens[len(actor)][0].islower()
    return False


def _consistent_actor(name, rows, question, anchor):
    """Only a bound field or pronoun may inherit the destination's identity."""
    from ..research.coverage import attributed_event
    from ..research.event_scope import standalone_calendar
    from ..research.requirements import facets, terms
    from ..research.statements import statements

    full, short = source_names(name)
    requested = terms(question)
    events = [f for f in facets(question) if f.temporal and not f.subject]
    for row in rows:
        for key in ("record_subject", "item_name"):
            if row.get(key) and source_names(row[key])[0] not in (full, short):
                return False
        for part in statements(row["quote"]):
            different = row.get("heading") and source_names(row["heading"])[0] not in (full, short)
            if _explicit_actor(part, full, short):
                if events and not attributed_event(part, events, name, (name, " ".join(short))):
                    return False
                if different and _fingerprint(row) not in anchor.get("explicit", ()):
                    return False
                continue
            if different:
                return False
            if pronoun := re.match(r"^(?:he|she|it|they)\b", part, re.I):
                reference = {"he": "his", "she": "her", "it": "its", "they": "their"}
                actor = pronoun[0].casefold()
                if not re.search(rf"\b(?:{actor}|{reference[actor]})\b", question, re.I):
                    return False
                if events and not attributed_event(part, events, name, (pronoun[0],)):
                    return False
                continue
            label, sep, value = part.partition(":")
            if not sep or not value.strip() or len(label) > 60:
                return False
            if any(not standalone_calendar(value, facet.kind) for facet in events):
                return False
            # Date granularity can be explicit in the label and implicit
            # in a when-question. Never drop a foreign actor from a label.
            allowed = requested
            if re.match(r"when\b", question, re.I):
                allowed |= terms("date year month day time")
            if not terms(label) & requested or not terms(label) <= allowed:
                return False
    return True


def supported(spec, memory, rows):
    """A stored citation must still point at the user's requested source."""
    objective, criteria = spec.get("objective", ""), spec.get("success_criteria", ())
    try:
        name = required_source(objective, criteria)
    except ValueError:
        return False
    if not name:
        return True
    anchor = memory.get("source_anchor")
    if not anchor or anchor.get("identity") != digest(name):
        return False
    text = " ".join(objective.split())
    directive = re.match(QUESTION_PREFIX, text, re.I)
    if (directive["destination"]
            and re.search(r"\b(?:it|he|she|they|his|her|their|its)\b", text[directive.end():], re.I)
            and not _consistent_actor(name, rows, text[directive.end():], anchor)):
        return False
    live = _LIVE.search(" ".join((objective, *criteria)))
    return bool(rows) and all(_location(row) == anchor["location"] and (
        not live or _fingerprint(row) in anchor.get("current", ())
    ) for row in rows)


def current_field(spec, memory, rows):
    """Attest a single fresh field to coverage, never from model-supplied row metadata."""
    if (not memory or len(rows) != 1 or len(memory.get("evidence", ())) != 1
            or memory.get("source_anchor", {}).get("standalone_field") is not True
            or len(memory.get("source_anchor", {}).get("current", ())) != 1):
        return None
    row, = rows.values()
    stored, = memory["evidence"]
    if (row.get("id") != stored.get("id") or provenance(row) != provenance(stored)
            or row.get("extraction_method") != "rendered_dom" or not row.get("step_id")
            or row.get("row") or "table_header" in row or "table_owner" in row
            or row.get("record_subject") or row.get("item_name") or row.get("collection_item")
            or not row.get("heading") or row.get("heading") != row.get("source_title")
            or memory["source_anchor"]["current"] != [_fingerprint(row)]
            or not supported(spec, memory, [row])):
        return None
    name = required_source(spec["objective"], spec.get("success_criteria", ()))
    if not name or source_names(row["heading"])[0] != source_names(name)[0]:
        return None
    return row["id"]


def confirmed(session, task, runner):
    """Reconstruct named-source identity from this job's durable steps."""
    from sqlalchemy import select

    from ..db import AgentStep

    spec = {"objective": task.objective, "success_criteria": task.options.get("success_criteria", ())}
    name = required_source(task.objective, spec["success_criteria"])
    if not name:
        return True
    memory = task.memory
    anchor = memory.get("source_anchor")
    if not anchor:
        return False
    if "redirect" in anchor and "link_step" not in anchor:
        return False
    if "link_step" in anchor:
        key = anchor["link_step"]
        if type(key) is not int or not 0 < key <= 2**31 - 1:
            return False
        step = session.get(AgentStep, key)
        if not step or step.job_id != task.job_id or step.status != "succeeded":
            return False
        decision = requested_link(step.observation, name, runner.policy, ())
        if (not decision or step.decision.get("decision") != "NAVIGATE"
                or step.decision.get("url") != decision.url
                or digest(step.observation.get("title", "")) != anchor["shared_title"]):
            return False
        if "redirect" in anchor:
            if not _confirmed_redirect(session, task, runner.policy, name, step, decision.url, anchor):
                return False
        elif digest(destination_key(decision.url)) != anchor["location"]:
            return False
    rows = (runner.verified_result or {}).get("evidence", ())
    if not supported(spec, memory, rows):
        return False
    pending = {}
    for row in rows:
        key = row["step_id"]
        if type(key) is not int or not 0 < key <= 2**31 - 1:
            return False
        pending.setdefault(key, set()).add(_fingerprint(row))
    if _LIVE.search(" ".join((task.objective, *spec["success_criteria"]))):
        latest = session.scalar(select(AgentStep.observation).where(
            AgentStep.job_id == task.job_id).order_by(AgentStep.number.desc()).limit(1))
        if (not latest or not _matches(name, latest, anchor, memory)
                or not set().union(*pending.values()) <= _observed(latest)):
            return False
        if anchor.get("standalone_field") and not (
                len(latest.get("research_chunks", ())) == 1
                and latest["research_chunks"][0].get("standalone_field") is True):
            return False
    # The source of an excerpt may be the read performed by its step rather
    # than that step's starting page. Resolve both sides in one bounded query.
    observations = session.execute(select(
        AgentStep.id, AgentStep.observation, AgentStep.outcome["evidence_observation"],
    ).where(AgentStep.job_id == task.job_id, AgentStep.id.in_(pending.keys())).execution_options(yield_per=8))
    for key, before, after in observations:
        for page in (before, after):
            if page and _matches(name, page, anchor, memory):
                pending[key].difference_update(_observed(page))
    return not any(pending.values())
