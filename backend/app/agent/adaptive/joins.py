"""Check a literal field against the context of the same subject.

Do not assign an unbound competing quantity to a particular property
based only on its unit. Preserve the gap until attribution is clear.
"""

from .assertions import sentence_ends
from .evidence import Relation, identity
from .language import tokenize, tags
from .nominals import nominal_form
from .predicates import forms, negative
from .quantities import bounds, interval


def disputed_link(text, entity, target):
    """An explicit description of a join needs the same referent.

    Source roles describe provenance. If a source itself is the subject
    of a sentence, require an unambiguous reference back to this entry
    before binding another page's value. Silence alone adds no support.
    """
    start = 0
    for end in sentence_ends(text):
        values = [x.value for x in tokenize(text[start:end]) if x.value not in {".", ";", "!", "\n"}]
        start = end
        # A subject can name a provenance object or the datum itself.
        # Bind both to the same actor before either kind of join.
        roles = {"link", "record", "reference", "page", "source", "profile", "field", "value", "measurement"}
        i = int(values[:1] in (["the"], ["this"], ["a"], ["our"]))
        first = i
        while i < min(len(values), first + 3) and values[i] not in roles and (
            {"JJ", "VBN", "VBG"}.intersection(tags(values[i]))
        ):
            i += 1
        if i >= len(values) or values[i] not in roles:
            continue
        category = [w.value for w in tokenize(target)]
        if first == i and category and nominal_form(category[-1], values[i]):
            continue  # A claim about the requested thing itself.
        tail = values[i + 1 :]
        if not tail:
            continue
        if any(negative(v) for v in tail) or {"other", "another", "else"}.intersection(tail):
            return True
        # The source is the subject. An unrelated object of the
        # predicate cannot establish the requested subject's quantity.
        name = [w.value for w in tokenize(entity)]
        complement = tail[2:] if tail[:2] == ["is", "for"] else tail[1:]
        if name and complement == name:
            continue
        # Check the complete complement. A prepositional modifier
        # of another object is insufficient, even if the final noun
        # phrase agrees with this subject.
        modifier = complement[:-1]
        if complement and complement[-1] in {"entry", "item", "one"} and (
            modifier == ["the", "same"]
            or modifier[:1] == ["this"] and all(v in {"same", "very"} for v in modifier[1:])
        ):
            continue
        after = complement[1:]
        if (
            complement[:1] == ["this"] and category and len(category) == len(after)
            and all(nominal_form(q, t) for q, t in zip(category, after))
        ):
            continue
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


def _denial(words, target):
    # Restrict identity denial to the predicative complement. A negated
    # action on another instance or sentence concerns a different claim.
    v = [x.value for x in words if x.value not in {".", ";", "!", "\n"}]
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
    if question.target and not any(e.relation == "support" and e.reason == "asserted" for e in own):
        return ()
    units = {interval(a)[0] for a in question.amounts if a.unit}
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
                for end in sentence_ends(item.text):
                    words = tokenize(item.text[start:end])
                    attributed = any(start <= r.start < end and r.reason == "asserted" for r in spans)
                    if _denial(words, question.words[-1].value) or (
                        attributed and not supported and _unresolved_subject(words, question.words[-1].value)
                    ):
                        ambiguous = True
                        break
                    start = end
            elif any(index[e.reference].source != item.source for e in own) and disputed_link(item.text, entity, target):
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
                            (b.unit and interval(b)[0] in units or _competing_property(question, item.text, b.start))
                            and not any(r.start <= b.start and b.end <= r.end for r in spans)
                        ):
                            ambiguous = True
                            break
        except (ValueError, ArithmeticError):
            ambiguous = True
        if ambiguous:
            return (Relation(reference=key, start=0, end=len(item.text), relation="qualification", reason="context"),)
    return ()
