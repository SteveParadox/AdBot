"""Narrow disproofs for bounded grammatical arguments.

These checks only challenge a positive request. They cannot supply a new
capability, infer the identity of a third party, or turn a failed alignment
into a denial. All spans refer to a single attributable assertion.
"""

from .language import tags
from .logic import Status
from .nominals import nominal_form
from .predicates import negative, forms
from .quantities import bounds, is_count_unit


def _terms(words):
    return tuple(w.value for w in words)


def _elsewhere(q, claim):
    """Inside and outside are mutually exclusive for the same named region.

    Require a current spatial complement of the subject. Activities or
    served territories outside a border say nothing about its location.
    """
    area = q.words[1:]
    if (
        q.node.kind != "location"
        or q.words[0].value not in {"in", "within", "inside"}
        or not area
        or any(not w.raw[:1].isupper() or not w.raw.isalpha() for w in area)
        or len(claim) <= len(area) + 1
        or claim[0] not in {"is", "are", "am"}
    ):
        return False
    place = claim[1:]
    if place[0] in {"located", "situated"}:
        place = place[1:]
    return place == ("outside", *_terms(area))


def _reflexive(actor, requested, preceding, current, previous):
    """Resolve person agreement only inside an adjacent, parallel pair.

    The subject must be unchanged. Both the preceding object and its
    predicate must match before the pronoun can inherit that object.
    """
    if not previous or len(requested) != 3 or requested[-1] != "themselves" or requested[1] not in {"it", "them"}:
        return False
    if current != ("never", *requested[:-1], "myself" if actor == "i" else "ourselves"):
        return False
    other = _terms(previous.words)
    return (
        len(other) == 2
        and len(preceding) == 2
        and other[1] == preceding[1]
        and bool(forms(other[0]) & forms(preceding[0]))
        and all(word.isalpha() and not negative(word) for word in preceding)
    )


def denials(questions, actor, body, target):
    """Run after the main reader has checked the local speaker and tense."""
    if not body:
        return
    values = _terms(body)
    stop = next((i for i, t in enumerate(values) if t in {"and", "but"}), len(body))
    clause = values[:stop]
    previous = None
    for n, q in questions.items():
        if not q.amounts and not q.node.negative:
            requested = _terms(q.words)
            trailing = values[stop + 1 :]
            whole = stop == len(body) or (
                values[stop] == "and"
                and len(trailing) >= 2
                and "VB" in tags(trailing[0])
                and all(t.isalpha() and not negative(t) and t not in {"only", "outside", "inside"} for t in trailing)
            )
            if whole and _elsewhere(q, clause):
                yield n, body[0].start, body[stop - 1].end
            if actor in {"we", "i"} and q.node.kind == "property":
                # A deictic site qualification must identify the current target.
                suffix = ("at", "this", *target[:-1])
                if (
                    len(requested) >= 2
                    and target
                    and values[:-1] == ("never", *requested, *suffix)
                    and nominal_form(target[-1], values[-1])
                ):
                    yield n, body[0].start, body[-1].end
                if _reflexive(actor, requested, clause, values[stop + 1 :], previous):
                    yield n, body[stop + 1].start, body[-1].end
        previous = q


def independent_count(q, body, text):
    """A later comma adjunct can qualify a different quantity.

    Only isolate an explicit first composition count contradicted by
    the supplied number. No inference about the adjunct's owner or
    any approval depends on this split.
    """
    values = _terms(body)
    if (
        len(q.amounts) != 1
        or q.node.negative
        or values[:2] not in {("consist", "of"), ("consists", "of")}
        or values.count(",") != 1
    ):
        return False
    edge = values.index(",")
    if edge < 4 or edge + 2 >= len(values) or values[edge + 1] != "with":
        return False
    measures = bounds(text[body[2].start : body[-1].end], body[2].start)
    if len(measures) != 2:
        return False
    first, second = measures
    requested = q.amounts[0]
    return (
        first.start == body[2].start
        and first.end == body[edge - 1].end
        and second.start == body[edge + 2].start
        and second.end == body[-1].end
        and is_count_unit(first.unit)
        and is_count_unit(second.unit)
        and not nominal_form(first.unit, second.unit)
        and requested.start == q.words[0].start
        and requested.end == q.words[-1].end
        and first.comparison == "eq"
        and first.value.isdigit()
        and q.compare([first]) == Status.CONTRADICTED
    )


def direct_activity(question, requirements, clause):
    """A purpose adjunct does not erase an explicit transitive event.

    Keep only a whole affirmative verb and its entire plural object,
    followed by a definite reference to another requested object. Do
    not detach a possessor, restriction, new beneficiary or time limit.
    """

    requested = _terms(question.words)
    if (
        question.node.kind != "property"
        or question.node.negative
        or len(requested) < 2
        or len(clause) != len(requested) + 3
        or clause[-3:-1] != ("for", "the")
        or clause[1:-3] != requested[1:]
        or requested[0] in {"be", "have", "do"}
        or "VB" not in tags(requested[0])
        or not forms(requested[0]) & forms(clause[0])
        or not clause[0].endswith("s")
        or "NNS" not in tags(requested[-1])
        or not all(v.isalpha() and not negative(v) for v in clause)
    ):
        return False
    return any(
        other is not question
        and other.node.kind == "property"
        and not other.node.negative
        and not other.amounts
        and len(other.words) >= 2
        and "VB" in tags(other.words[0].value)
        and other.words[-1].value == clause[-1]
        for other in requirements.values()
    )
