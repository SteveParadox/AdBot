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
