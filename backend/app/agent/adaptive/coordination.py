"""Small, source-preserving joins of English clauses.

Use original tokens with their original offsets. No guessed noun, predicate
or new fact enters a witness. The witness spans both halves of a join.
"""

from .language import DETERMINER, tokenize
from .predicates import Span, forms, negative, content
from .quantities import is_count_unit


def type_anchor(span, entity, target):
    """An immediately preceding unambiguous copular clause fixes one subject."""
    words = span.values
    i = len(entity)
    if words[:i] != entity or words[i : i + 1] not in (("is",), ("are",)):
        return False
    description = tuple(forms(w) for w in words[i + 1 :] if w not in DETERMINER)
    return len(description) == len(target) and all(a & b for a, b in zip(description, target))


def _simple_object(part):
    return (
        len(part.terms) == 1
        and not part.numbers
        and part.terms[0][0] == len(part.words) - 1
        and all(w in DETERMINER for w in part.values[:-1])
    )


def _share(lead, tail, q, source):
    # Only an exact object argument may use an elided predicate. An
    # independent verb, pronoun, amount or extra argument defeats this join.
    remaining = q.wanted[1:]
    if (
        lead.numbers
        or tail.numbers
        or len(tail.terms) != len(remaining)
        or not all(terms & wanted for (_, terms), (_, wanted) in zip(tail.terms, remaining))
        or any(w not in DETERMINER | {"no", "not", "nor"} for w in tail.values[: tail.terms[0][0]])
    ):
        return None
    first = [i for i, term in lead.terms if term & q.wanted[0][1]]
    if len(first) != 1 or first[0] + 1 >= len(lead.words):
        return None
    bound = first[0] + 1
    if not _simple_object(Span.parse(lead.words[bound:], source)):
        return None
    prefix = lead.words[:bound]
    # In contrastive ellipsis a denied first object can contrast with
    # an affirmed second. Keep the entire excerpt as the witness.
    bridge = [t.value for t in tokenize(source[lead.words[-1].end : tail.words[0].start])]
    if "but" in bridge and any(negative(v.value) for v in prefix):
        if (
            sum(negative(v.value) for v in prefix) != 1
            or any(negative(v) for v in tail.values)
            or not any(v.value == "not" or v.value.endswith("n't") for v in prefix)
        ):
            return None
        prefix = tuple(v for v in prefix if not negative(v.value))
    return Span.parse(prefix + tail.words, source) if prefix else None


def coordinate(q, part, previous, source):
    """Resolve a directly adjacent coordinated object, including a negated disjunction."""
    # The second of two adjacent, fully measured objects may inherit
    # the first predicate. Never copy the previous quantity or its unit.
    if (
        previous
        and q.amounts
        and len(q.wanted) == 1
        and len(part.numbers) == len(previous.numbers) == 1
        and all(is_count_unit(b.unit) and b.value.isdigit() for b in (*previous.numbers, *part.numbers))
        and previous.numbers[0].end == previous.words[-1].end
        and part.numbers[0].start == part.words[0].start
        and part.numbers[0].end == part.words[-1].end
        and source[previous.words[-1].end : part.words[0].start].strip().casefold() == "and"
    ):
        prefix = tuple(w for w in previous.words if w.end <= previous.numbers[0].start)
        if prefix and forms(prefix[-1].value) & q.wanted[0][1] and not any(negative(w.value) for w in prefix):
            joined = (*prefix, *part.words)
            return Span(joined, part.numbers, content(joined, part.numbers), tuple(w.value for w in joined))
    if q.target or len(q.wanted) < 2 or q.amounts:
        return part
    if part.values.count("or") == 1:
        sep = part.values.index("or")
        if 0 < sep < len(part.words) - 1 and any(negative(w) for w in part.values[:sep]):
            lead = Span.parse(part.words[:sep], source)
            tail = Span.parse(part.words[sep + 1 :], source)
            if lead.align(q) and _simple_object(tail):
                return lead
            return _share(lead, tail, q, source) or part
    if previous is None or part.align(q):
        return part
    return _share(previous, part, q, source) or part


def _subject(words, target, who, clear):
    from .nominals import nominal_form

    def explicit_type(part):
        return (
            len(part) == len(target)
            and all(w.raw == t for w, t in zip(part[:-1], target[:-1]))
            and part[-1].raw == part[-1].value
            and nominal_form(target[-1], part[-1].value)
        )

    name = tuple(w.raw for w in tokenize(who))
    values = tuple(w.value for w in words)
    if tuple(w.raw for w in words[: len(name)]) == name:
        at = len(name)
        end = at + 2 + len(target)
        if (
            len(words) > end
            and values[at + 1] in {"a", "an", "the"}
            and explicit_type(words[at + 2 : end])
            and (values[at] == "is" and values[end] in {"that", "which", "who"} or values[at] == values[end] == ",")
        ):
            return end + 1, True, "named_subject"
        return at, False, "named_subject"
    if values[0] in {"we", "i"} or clear and values[0] == "it":
        return 1, False, "speaker"
    if clear and values[0] in {"this", "these", "our"} and explicit_type(words[1 : len(target) + 1]):
        return len(target) + 1, True, "speaker"
    return None


_PERSONAL = {
    "i",
    "we",
    "you",
    "your",
    "our",
    "us",
    "me",
    "my",
    "its",
    "their",
    "his",
    "her",
    "yourself",
    "yourselves",
    "myself",
    "ourselves",
    "ours",
    "mine",
    "yours",
}


def _denials(values, paired):
    """An unqualified denial can be stronger than either interpretation.

    Do not convert denial of a conjunction into two negative facts. A
    denial naming a different object cannot defeat a direct assertion.
    """
    from .logic import Status

    for n, q in paired.items():
        verb = q.wanted[0][1]
        obj = tuple(w.value for w in q.whole_object(paired).words[1:])
        positions = [i for i, v in enumerate(values) if forms(v) & verb]
        for i in positions:
            before, tail = values[:i], values[i + 1 :]
            bare = len(q.wanted) == 1
            simple = before in {("never",), ("does", "not"), ("do", "not"), ("don't",), ("doesn't",)}
            opposite = paired[q.parallel].wanted[0][1]
            neither = len(before) == 3 and before[0] == "neither" and before[2] == "nor" and forms(before[1]) & opposite
            if simple and (not tail or tail == obj and not bare) or neither and tail == obj and not bare:
                yield n, Status.CONTRADICTED, "joint_denial"
            elif not (
                simple
                and len(tail) == 1
                and tail[0].endswith("s")
                and all(not forms(tail[0]) & forms(term) for term in obj)
            ):
                yield n, Status.UNKNOWN, "objection"


def parallel_claims(words, paired, typed, target, who, clear):
    """Bind the whole sentence to two predicates with an identical complement.

    Either argument may be repeated or separately sourced. Do not inherit
    across intervening material, even another plausible predicate of the
    candidate. Every successful witness includes its subject and object.
    """
    from .logic import Status

    anchor = _subject(words, target, who, clear)
    if not anchor:
        return
    start, describes, actor = anchor
    body = words[start:]
    if not body:
        return
    values = tuple(w.value for w in body)
    if values[:1] == ("both",):
        body = body[1:]
        values = values[1:]
        if "and" not in values:
            return
    trace = (words[0].start, words[-1].end, actor)
    if any(negative(v) for v in values):
        for n, state, reason in _denials(values, paired):
            yield n, state, reason, *trace
        return
    if values.count("and") > 1 or not body:
        return

    def verb_matches(index, token):
        verb = paired[index].words[-1 if len(paired[index].wanted) == 1 else 0].value
        value = token.raw
        return verb == value or value.endswith("s") and verb in forms(value)

    for key, part in paired.items():
        if len(part.wanted) == 1:
            continue
        obj = tuple(w.raw for w in part.words[1:])
        if not obj or set(w.casefold() for w in obj) & _PERSONAL:
            continue
        pair = (part.parallel, key)
        if "and" in values:
            at = values.index("and")
            left, right = body[:at], body[at + 1 :]
            if (
                not left
                or not right
                or tuple(w.raw for w in left[1:]) not in ((), obj)
                or tuple(w.raw for w in right[1:]) != obj
                or not any(verb_matches(a, left[0]) and verb_matches(b, right[0]) for a, b in (pair, pair[::-1]))
            ):
                continue
            matched = pair
        else:
            if tuple(w.raw for w in body[1:]) != obj:
                continue
            matched = tuple(n for n in pair if verb_matches(n, body[0]))
            if len(matched) != 1:
                continue
        if describes:
            yield typed, Status.SUPPORTED, "instance", *trace
        for node in matched:
            yield node, Status.SUPPORTED, "joint_argument", *trace
