"""Check a literal field against the context of the same subject.

Do not assign an unbound competing quantity to a particular property
based only on its unit. Preserve the gap until attribution is clear.
"""

from .assertions import sentence_ends
from .evidence import Relation, identity
from .language import literal_offsets, tokenize, tags
from .nominals import inflected_predicate, nominal_form
from .predicates import finite, forms, negative
from .quantities import bounds, interval


_PROVENANCE = frozenset({"link", "record", "reference", "page", "source", "profile", "field", "value", "measurement"})


_IDENTITY = frozenset({"name", "identifier", "identity"})
_PUNCTUATION = frozenset({":", "=", "-", "—", "–"})


def _identity_dispute(text, owner):
    """Check source assertions independently of requested output columns."""
    import unicodedata

    start = 0
    subject = [t.value for t in tokenize(owner)]
    roles = _IDENTITY | _PROVENANCE | {"data"}
    text = unicodedata.normalize("NFKC", text)
    for end in sentence_ends(text):
        words = [t for t in tokenize(text[start:end]) if t.value not in {".", ";", "!", "\n"}]
        start = end
        if not words:
            continue
        v = [w.value for w in words]
        lead = int(v[0] in {"the", "this", "a", "our", "these", "those"})
        i = next(
            (
                j
                for j in range(lead, min(lead + 4, len(words)))
                if v[j] in roles or v[j].endswith("s") and forms(v[j]) & roles
            ),
            None,
        )
        if i is None:
            # A definite subject followed by a relation and an
            # additional proper name might switch the subject.
            if not (
                lead
                and len(v) >= 4
                and words[-1].raw[:1].isupper()
                and any(finite(w) or "VBP" in tags(w) or "VB" in tags(w) for w in v[2:-1])
            ):
                continue
            i = lead
        tail = v[i + 1 :]
        if not tail:
            continue
        while tail and "RB" in tags(tail[0]):
            tail = tail[1:]
        if not tail:
            continue
        if forms(v[i]) & _IDENTITY and tail[:2] == ["should", "be"]:
            # A proposed spelling cannot identify a record. It need
            # not defeat a separate, exact and current heading.
            if subject and tail[2:] == subject:
                continue
            return True
        if tail[0] not in _PUNCTUATION | {"for", "to", "of", "by"} and not (
            finite(tail[0]) or tail[0].endswith("s") or "VB" in tags(tail[0]) or "VBP" in tags(tail[0])
        ):
            if _IDENTITY & forms(v[i]) or any(w in _PUNCTUATION for w in tail):
                return True
            continue
        if not subject or tail[-len(subject) :] != subject:
            return True
        # Require the entire role, including the complement. A source
        # introduced by "by" is distinct from the beneficiary of a
        # passive clause. Do not infer either from a word anywhere else.
        connection = [w for w in tail[: -len(subject)] if w not in _PUNCTUATION]
        if not connection and not set(tail[: -len(subject)]).intersection(_PUNCTUATION):
            return True
        if len(connection) <= 1 or len(connection) == 2 and connection[-1] in {"for", "to"}:
            continue
        if (
            len(connection) >= 6
            and connection[-1] == "for"
            and connection[-3] == "by"
            and ("VBN" in tags(connection[-4]) or connection[-4].endswith("ed"))
            and all(w.isalpha() and not negative(w) and w not in {"and", "or"} for w in connection)
        ):
            continue
        return True
    return False


def disputed_context(spec, read):
    """Surrounding text has no positive role and no trusted subject.

    A quantity outside the record might correct it. Even a second value
    passing the same threshold could conflict with the published value.
    Keep that uncertainty until a fresh attributable check resolves it.
    Compare dimensions across convertible units. Retain a named property
    even if the number is unavailable or its unit cannot be resolved.
    """
    context = read.get("context")
    for row in read.get("rows", ()):
        if row.get("role") != "profile":
            continue
        for key, value in row["fields"].items():
            words = tokenize(key.strip(" ：:"))
            if words and forms(words[-1].value) & _IDENTITY and identity(value) != identity(row["name"]):
                return True
    if not context:
        return False
    from .predicates import questions

    try:
        sentence = " ".join(context)
        profile = any(row.get("role") == "profile" for row in read.get("rows", ()))
        if not profile and _identity_dispute(sentence, read.get("heading", "")):
            return True
        words = tokenize(sentence)
        terms = [forms(w.value) for w in words]
        measures = [q for q in questions(spec).values() if q.amounts]
        dimensions = {interval(a)[0] for q in measures for a in q.amounts if a.unit}
        if profile:
            from .profile_scope import contested

            if contested(sentence, read, dimensions):
                return True
        if measures:
            if any(b.unit and interval(b)[0] in dimensions for b in bounds(sentence)):
                return True
            for q in measures:
                if q.wanted and any(variants & q.wanted[-1][1] for variants in terms):
                    return True
        # A literal competing projection need not be an eligibility
        # condition. It still prevents verification of that deliverable.
        for i, mark in enumerate(words):
            if (
                i
                and mark.value in {":", "="}
                and any(
                    key and terms[i - 1] & forms(key[-1].value)
                    for field in spec.additional_fields
                    if (key := tokenize(field))
                )
            ):
                return True
    except (ArithmeticError, ValueError):
        return True
    return False


def disputed_notes(spec, listing):
    """Subordinate labels can block a join but never supply its proof.

    A short list in a named entry can be incidental, or it could change
    which object the paragraph describes. Require a fresh subject and
    retain any collision with a material term as an unresolved attachment.
    """
    if not listing.get("notes"):
        return False
    from .predicates import questions

    try:
        words = [w.value for w in tokenize(listing["text"])]
    except ValueError:
        return True
    subject = [w.value for w in tokenize(listing["name"])]
    category = [w.value for w in tokenize(spec.target)]
    if not (
        subject
        and words[: len(subject)] == subject
        or category
        and len(words) > len(category) + 1
        and words[0] in {"the", "this"}
        and all(nominal_form(a, b) for a, b in zip(category, words[1:]))
    ):
        return True
    material = set(_PROVENANCE).union(subject, {"name", "names"})
    for q in questions(spec).values():
        for _, variants in q.wanted:
            material.update(variants)
    for field in spec.additional_fields:
        material.update(t.value for t in tokenize(field))
    # Unbound lists are not observations of an attribute. Do not
    # silently discard a possible predicate or a disavowal. Require a
    # grammatical noun reading for the final head in each label.
    from .annotations import nominal_note

    if any(not nominal_note(tokenize(label), incidental=True) for label in listing["notes"]):
        return True
    return any(forms(w.value) & material for label in listing["notes"] for w in tokenize(label))


def named_in_prose(text, entity):
    """A direct reference back from a source binds the same entity.

    Ignore that name only in a standalone attribution of the source.
    Other names in the same observation may introduce a different actor.
    """
    needle = identity(entity).casefold()
    if not any(literal_offsets(identity(text).casefold(), needle)):
        return False
    name = [w.raw for w in tokenize(entity)]
    start = 0
    for end in sentence_ends(text):
        claim = identity(text[start:end])
        start = end
        if not any(literal_offsets(claim.casefold(), needle)):
            continue
        words = [w for w in tokenize(claim) if w.value not in {".", ";"}]
        if not name or [w.raw for w in words[-len(name) :]] != name:
            return True
        left = [w.value for w in words[: -len(name)]]
        if left and left[0] in {"the", "this"}:
            left = left[1:]
        if not (
            left
            and left[0] in _PROVENANCE
            and (left[1:] == ["is", "for"] or len(left) == 2 and (finite(left[1]) or left[1].endswith("s")))
        ):
            return True
    return False


def source_reference(values, owner, category):
    """A source statement can repeat a binding, never supply the binding.

    Resolve the complete object before considering a nearby linked
    measurement. Fail closed on competing action or denial readings.
    """
    from .annotations import ambiguity
    from .profile_scope import descriptive

    if len(values) < 4 or values[0] not in {"the", "this", "a", "our"}:
        return False
    i = 1
    if values[i] not in _PROVENANCE and "VBN" in tags(values[i]) and not ambiguity(values[i]) & 2:
        i += 1
    if values[i] not in _PROVENANCE or len(values) <= i + 2:
        return False
    tail = values[i + 1 :]
    if tail[:2] != ["is", "for"]:
        if not tail[0].endswith("s") or not descriptive(tail[0]):
            return False
    return _same_complement(tail, owner, category)


def _same_complement(tail, owner, category):
    complement = tail[2:] if tail[:2] == ["is", "for"] else tail[1:]
    if owner and tuple(complement) == tuple(owner):
        return True
    if not complement:
        return False
    # An object of a prepositional modifier is not the direct object.
    modifier = complement[:-1]
    if complement[-1] in {"entry", "item", "one"} and (
        modifier == ["the", "same"] or modifier[:1] == ["this"] and all(v in {"same", "very"} for v in modifier[1:])
    ):
        return True
    after = complement[1:]
    return bool(
        complement[:1] == ["this"]
        and category
        and len(category) == len(after)
        and all(nominal_form(q, t) for q, t in zip(category, after))
    )


def disputed_link(text, entity, target, properties=(), *, named_spans=()):
    """An explicit description of a join needs the same referent.

    Source roles describe provenance. If a source itself is the subject
    of a sentence, require an unambiguous reference back to this entry
    before binding another page's value. Silence alone adds no support.
    """
    start = 0
    roles = _PROVENANCE.union(properties)
    category = [w.value for w in tokenize(target)]
    owner = [w.value for w in tokenize(entity)]
    for end in sentence_ends(text):
        values = [x.value for x in tokenize(text[start:end]) if x.value not in {".", ";", "!", "\n"}]
        # Only an independently bound, unique noun phrase can explain
        # a role word inside a longer class name. A second occurrence
        # or a separate source claim remains open to challenge.
        bound_sentence = any(start <= a < b <= end and b >= end - 1 for a, b in named_spans)
        start = end
        # A subject can name a provenance object or the datum itself.
        # Bind both to the same actor before either kind of join.
        i = int(values[:1] in (["the"], ["this"], ["a"], ["our"]))
        while (
            i < min(len(values), 4) and values[i] not in roles and ({"JJ", "VBN", "VBG"}.intersection(tags(values[i])))
        ):
            i += 1
        # Check embedded references, plurals and property names, including
        # a reference that is the object of a relative clause. A word in
        # the requested noun phrase need not itself be the head.
        at = {j for j, value in enumerate(values) if value in roles or value.endswith("s") and roles & forms(value)}
        if not at:
            continue
        offsets = [
            i
            for i in range(len(values) - len(category) + 1)
            if category and all(nominal_form(a, b) for a, b in zip(category, values[i:]))
        ]
        for offset in offsets:
            last = offset + len(category)
            if bound_sentence and len(offsets) == 1:
                at.difference_update(range(offset, last - 1))
            if offset and values[offset - 1] not in {"the", "a", "an", "this", "our"}:
                continue
            if (
                last == len(values)
                or values[last] in {",", "with"}
                or finite(values[last])
                or inflected_predicate(values[last:])
                or owner
                and values[last : last + len(owner)] == owner
            ):
                at.difference_update(range(offset, last))
            if last in at and inflected_predicate(values[last:]):
                at.discard(last)
        if not at:
            continue
        if at != {i}:
            return True
        tail = values[i + 1 :]
        if not tail:
            continue
        if any(negative(v) for v in tail) or {"other", "another", "else"}.intersection(tail):
            return True
        # The source is the subject. An unrelated object of the
        # predicate cannot establish the requested subject's quantity.
        if not _same_complement(tail, owner, category):
            return True
    return False


def _competing_property(question, text, position):
    """Units that cannot be converted must not erase a competing claim.

    Require the same property in the containing sentence. A separate
    measurement in an unrelated dimension is insufficient to object.
    """
    if not question.wanted:
        return False
    start = 0
    for end in sentence_ends(text):
        if start <= position < end:
            rest = iter(tokenize(text[start:end]))
            return all(any(forms(word.value) & alternatives for word in rest) for _, alternatives in question.wanted)
        start = end
    return False


def _denial(words, target, entity):
    # Restrict identity denial to the predicative complement. A negated
    # action on another instance or sentence concerns a different claim.
    v = [x.value for x in words if x.value not in {".", ";", "!", "\n"}]
    actor = [w.value for w in tokenize(entity)]
    if actor and v[: len(actor)] == actor:
        v = ["it", *v[len(actor) :]]
    if not v or v[0] not in {"this", "these", "it", "they", "the", "our"}:
        return False
    for i, verb in enumerate(v):
        if v[i : i + 2] == ["no", "longer"] and i + 2 < len(v):
            # A withdrawn role can be stated by an oblique complement.
            # Keep this about the same subject and the requested role.
            tail = v[i + 2 :]
            if any(nominal_form(t, target) for t in v[:i]) and "as" in tail[:3] and nominal_form(tail[-1], target):
                return True
        if verb not in {"is", "are", "isn't", "aren't", "was", "were"}:
            continue
        for j in range(i + 1, min(i + 7, len(v))):
            if v[j] in {"other", "another", "by", "on", "of", "to", "for", "with"}:
                break
            if nominal_form(v[j], target) and any(negative(y) for y in v[i:j]):
                return True
    return False


def _unresolved_subject(words, target):
    """A change of state or reclassification can undermine a nominal subject.

    A heading or an adjacent measurement cannot resolve this ambiguity.
    Scope a temporal auxiliary to the subject it actually governs.
    """
    values = [w.value for w in words if w.value not in {".", ";", "!", "\n"}]
    if not values or values[0] not in {"this", "these", "the", "our"}:
        return False
    head = next((i for i, v in enumerate(values) if nominal_form(target, v)), None)
    if not head or head + 1 >= len(values):
        return False
    verb, *tail = values[head + 1 :]
    if verb in {"is", "are"}:
        if len(tail) == 1 and "JJ" in tags(tail[0]):
            return False
        return bool(tail) and not bounds(" ".join(tail))
    return bool(
        verb in {"has", "have"}
        and "been" in tail[:3]
        or verb in {"was", "were", "will", "would", "had", "may", "might", "could", "should"}
        or tail[:1] == ["only"]
        and len(tail) > 1
        and tail[1] in {"in", "as"}
    )


def unresolved(index, parts, entity, node, question, edges, target):
    if not (question.target or question.amounts):
        return ()
    own = [e for e in edges if e.relation in {"support", "opposition"}]
    if not own or question.amounts and not any(e.reason == "field_value" for e in own):
        return ()
    if question.target and not any(e.relation == "support" and e.reason in {"asserted", "apposition"} for e in own):
        return ()
    units = {interval(a)[0] for a in question.amounts if a.unit}
    properties = question.wanted[-1][1] if not question.target and question.wanted else ()
    for key, (obstacle, _) in parts.items():
        item = index[key]
        if obstacle or identity(item.subject) != identity(entity):
            continue
        spans = [e for e in own if e.reference == key]
        ambiguous = False
        try:
            if question.target and question.words:
                supported = any(
                    e.relation in {"support", "opposition"}
                    for i, results in parts[key][1].items()
                    if i != node
                    for e in results
                )
                start = 0
                scoped = item.role == "description" and identity(item.heading).casefold() == identity(target).casefold()
                for end in sentence_ends(item.text):
                    words = tokenize(item.text[start:end])
                    attributed = any(start <= r.start < end and r.reason == "asserted" for r in spans)
                    if (
                        scoped
                        and not any(start <= r.start < end for r in spans)
                        and (
                            any(nominal_form(question.words[-1].value, w.value) for w in words)
                            and any(e.reason == "apposition" or e.attribution == "named_subject" for e in spans)
                        )
                    ):
                        # A second unbound assertion about the nominal can
                        # reclassify the entity or retract an earlier statement.
                        ambiguous = True
                        break
                    if _denial(words, question.words[-1].value, entity) or (
                        attributed and not supported and _unresolved_subject(words, question.words[-1].value)
                    ):
                        ambiguous = True
                        break
                    start = end
            elif any(index[e.reference].source != item.source for e in own) and disputed_link(
                item.text,
                entity,
                target,
                properties,
                named_spans=[
                    (e.start, e.end)
                    for i, results in parts[key][1].items()
                    if i != node
                    for e in results
                    if e.relation == "support" and e.reason == "apposition"
                ],
            ):
                ambiguous = True
            elif units:
                ambiguous = any(e.reason in {"measure", "objection"} and e.reference == key for e in edges)
                if not ambiguous:
                    for b in bounds(item.text):
                        # A separately labelled literal can measure a different
                        # property in the same unit. A clause in a table cell
                        # still carries all of its counterevidence.
                        if item.role == "field" and not (item.text[: b.start] + item.text[b.end :]).strip(" ."):
                            continue
                        if (
                            b.unit and interval(b)[0] in units or _competing_property(question, item.text, b.start)
                        ) and not any(r.start <= b.start and b.end <= r.end for r in spans):
                            ambiguous = True
                            break
        except (ValueError, ArithmeticError):
            ambiguous = True
        if ambiguous:
            return (Relation(reference=key, start=0, end=len(item.text), relation="qualification", reason="context"),)
    return ()
