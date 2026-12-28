"""Derive training observations from source records, never a prior recommendation.

The browser adapter can prove a narrow class of scalar filters independently:
compare the actual cells of a unique linked record with every explicitly
requested bound, then require agreement with the whole contextual assessment.
It cannot certify an open-ended semantic interpretation as a training label.
"""

from __future__ import annotations

from decimal import Decimal
import operator
import re

from .evidence import identity
from .inventory import Sheet, check_visit, passages
from .learning import Card, Label, MAX_AGE
from .logic import Status, fingerprint
from .reasoning import resolve

VERIFIER = "linked-scalar/17"
COMPARISONS = dict(eq=operator.eq, le=operator.le, ge=operator.ge, lt=operator.lt, gt=operator.gt)
NUMBER = re.compile(r"(-?[0-9]{1,24}(?:\.[0-9]{1,12})?)(?:\s+(\S{1,48}))?")


def requirements(spec):
    if spec.issues or spec.additional_fields:
        return ()
    filters = []
    for i in spec.atoms:
        node = spec.nodes[i]
        if node.kind == "target":
            continue
        if node.negative or node.role != "mandatory" or len(node.bounds) != 1 or node.governed_by is not None:
            return ()
        (bound,) = node.bounds
        from .quantities import measurement_key

        field = measurement_key(node, bound)
        if not field or bound.end != node.end:
            return ()
        filters.append((i, field, bound))
    return tuple(filters) if len(filters) == len({k for _, k, _ in filters}) else ()


def measure(filters, detail):
    if not filters or detail["text"] or detail["truncated"]:
        return None
    entries = {k.casefold(): v for k, v in detail["fields"].items()}
    if len(entries) != len(detail["fields"]) or set(entries) != {k for _, k, _ in filters}:
        return None
    tested = {}
    for i, field, bound in filters:
        cell = NUMBER.fullmatch(entries[field])
        if not cell or (cell[2] or "") != bound.unit:
            return None
        tested[i] = COMPARISONS[bound.comparison](Decimal(cell[1]), Decimal(bound.value))
    return tested


def summary(name, parts):
    rows = [(s, r) for s, r in parts if r["role"] != "profile"]
    if len(rows) != 1:
        return None
    [(sheet, row)] = rows
    if (
        not sheet.usable
        or sheet.read["truncated"]
        or row["truncated"]
        or len(row["links"]) != 1
        or not row["text"]
        or len(row["text"]) > 4096
    ):
        return None
    text = " ".join([row["text"], *row.get("notes", [])])
    if len(text) > 4096:
        return None
    source = fingerprint(sheet.url)
    return Card(name, source, source, fingerprint([row["role"], list(row["fields"])]), text, sheet.at)


def unqualified(spec, source, listing):
    from .assertions import heading_scope, restricted_tail, sentence_ends
    from .joins import disputed_link, disputed_notes
    from .language import tokenize
    from .quantities import bounds

    text = listing["text"]
    if (
        listing["fields"]
        or disputed_notes(spec, listing)
        or identity(spec.target).casefold() != identity(source.read["heading"]).casefold()
        or len(text) > 512
        or not text.strip()
    ):
        return False
    tokens = tokenize(text)
    # The subtask is *only* the outcome of the linked numeric comparison.
    # A free predicate is not an independent verification of identity.
    # Admit a distinct present predicate with an overt complement.
    # Don't let a competing informal measurement validate its own label.
    from .nominals import inflected_predicate, nominal_form, participle_modifier
    from .language import DETERMINER, tags

    if not tokens or heading_scope(tokens) or restricted_tail(tokens) or bounds(text):
        return False
    keys = {w.value for _, key, _ in requirements(spec) for w in tokenize(key)[-1:]}
    if disputed_link(text, listing.get("name", ""), spec.target, keys):
        return False
    # Parse single present statements independently. Additional sentences
    # must introduce their own explicit subjects and cannot restate a
    # property, scope, modality, quantity or identity. They do not supply
    # a label. The separate detail and complete decision are still required.
    sentences = []
    start = 0
    for end in sentence_ends(text):
        clause = tokenize(text[start:end])
        if clause:
            if heading_scope(clause):
                return False
            sentence = [w.value for w in clause if w.value != "."]
            if not sentence or not all(w.isalpha() for w in sentence):
                return False
            sentences.append(sentence)
        start = end
    if not 1 <= len(sentences) <= 3:
        return False
    category = tokenize(spec.target)
    words = sentences[0]
    if len(sentences)==1 and listing.get("named_heading") and len(tokens)==len(words)+int(tokens[-1].value=="."):
        # The independently read title, owner complement and complete
        # subject type must agree. This only admits the record to the
        # subsequent fresh scalar check and independent replay.
        from .discourse import naming
        owner_words=tuple(w.raw for w in tokenize(listing.get("name","")))
        if naming(tokens[:len(words)],owner_words, tuple(w.value for w in category)):
            return True
    if not category or len(words) < len(category) + 3:
        return False
    actor = [w.value for w in tokenize(listing.get("name", ""))]
    named = bool(actor and words[:len(actor)] == actor and
                 words[len(actor):len(actor)+1] == ["is"] and
                 words[len(actor)+1:len(actor)+2] in (["a"], ["an"]))
    if not named and words[0] not in DETERMINER | {"this", "these"}:
        return False
    first = len(actor) + 2 if named else 1
    noun = words[first:first + len(category)]
    if len(noun) != len(category) or not all(nominal_form(q.value, a) for q, a in zip(category, noun)):
        return False
    tail = words[first + len(category) :]
    properties = {w.value for _, key, _ in requirements(spec) for w in tokenize(key)}
    excluded = properties | {"been", "only", "being"}
    if named:
        # In a copular assertion require a boundary after the complete
        # nominal. A second bare noun could be the actual category head.
        from .predicates import forms

        relative = (
            len(tail) >= 3 and tail[0] in {"that", "which"}
            and tail[1].endswith("s") and tail[1] not in {"is", "does"}
            and ("VBZ" in tags(tail[1]) or any("VB" in tags(base) for base in forms(tail[1])))
        )
        present = not tail or relative or participle_modifier(tail) or len(tail) >= 2 and tail[0] == "with"
        excluded.update({"is", "are", "or"})
    else:
        present = tail[0] in {"has", "have"} or words[0] in {"this", "the"} and inflected_predicate(tail)
    if not present or not excluded.isdisjoint(tail):
        return False
    for other in sentences[1:]:
        from .discourse import neighboring
        if (
            not neighboring(" ".join(other), properties | set(actor))
            or len(other) < 5
            or other[0] not in {"a", "an", "the"}
            or not excluded.isdisjoint(other)
            or any(nominal_form(category[-1].value, w) for w in other)
        ):
            return False
        # A short, separately grounded subject followed by an unambiguous
        # present predicate. Reject unsupported or elliptic continuations.
        if not any(
            not any("PRP" in tags(w) or w in {"is", "was", "it", "they"} for w in other[1:i])
            and other[i + 1] in {"a", "an", "the"}
            and (other[i] == "has" or inflected_predicate(other[i:]))
            for i in range(2, min(5, len(other) - 2))
        ):
            return False
    return True


def observation(scope, spec, filters, card, parts, current, now):
    """Strict subset. No NLP result supplies an actual property value."""
    if (
        scope.evaluator != spec.identity
        or len(parts) != 2
        or summary(card.entity, parts) != card
        or not all(
            sheet.usable and not sheet.read["truncated"] and identity(row["name"]) == card.entity
            for sheet, row in parts
        )
    ):
        return None
    from .joins import disputed_context

    (source, listing), (detail, record) = parts
    if (
        any(disputed_context(spec, sheet.read) for sheet, _ in parts)
        or not unqualified(spec, source, listing)
        or record["role"] != "profile"
        or source.step >= detail.step
        or not source.at <= detail.at <= now
        or now - source.at > MAX_AGE
        or detail.url not in listing["links"]
        or record["links"]
        or current.get("limitation")
        or current.get("missing")
    ):
        return None
    measured = measure(filters, record)
    if not measured:
        return None
    positive = all(measured.values())
    if current["classification"] != ("match" if positive else "excluded"):
        return None

    # Read the whole record again without any proposed verdict or cached
    # inference. Numeric proof alone cannot carry a category or clear a veto.
    facts = passages(parts)
    if not facts:
        return None
    fresh = resolve(spec, card.entity, facts, now=now)
    decision = fresh.decision
    if (
        decision.model_dump(mode="json") != current.get("decision")
        or decision.status != (Status.SUPPORTED if positive else Status.CONTRADICTED)
        or decision.model_revision
        or decision.gaps
    ):
        return None
    findings = {f.node: f for f in decision.findings}
    for i in spec.atoms:
        status = Status.SUPPORTED if measured.get(i, True) else Status.CONTRADICTED
        if i not in findings or findings[i].status != status:
            return None
    references = tuple(x.reference for x in facts)
    if not references or any(x.obstacle(card.entity, now) for x in facts):
        return None
    return Label(
        scope,
        card.digest,
        "match" if positive else "nonmatch",
        "deterministic",
        VERIFIER,
        detail.at,
        references,
        subtask="observed_fields",
    )


def confirm(db, job, book, now):
    """Check causal steps against SQL on resume and before admitting their observations."""
    from sqlalchemy import select

    from ...db import AgentStep, PageVisit

    sheets = {sheet.step: sheet for sheet in book.sheets.values()}
    if len(sheets) != len(book.sheets) or len(sheets) > 500:
        return False
    steps = db.scalars(select(AgentStep).where(AgentStep.job_id == job.id, AgentStep.id.in_(sheets))).all()
    if len(steps) != len(sheets):
        return False
    visits = {
        v.id: v
        for v in db.scalars(
            select(PageVisit).where(
                PageVisit.job_id == job.id,
                PageVisit.id.in_([step.observation["visit_id"] for step in steps]),
            )
        )
    }
    read_times = []
    for step in steps:
        check_visit(step, visits.get(step.observation["visit_id"]), now)
        if Sheet.from_step(step.id, step.observation, book.digest) != sheets[step.id]:
            return False
        if any(r["role"] == "profile" for r in sheets[step.id].read["rows"]):
            visit = visits[step.observation["visit_id"]]
            ms = visit.navigation_duration_ms
            if 0 <= ms < 3_600_000:
                # Cap event-loop stalls between the navigation and observation
                # at one more navigation. Exclude inter-step approval waits.
                capture = min(ms, max(0, step.created_at - visit.visited_at) * 1000)
                read_times.append((ms + capture) * 1000)
    book._read_times_us = read_times
    return True
