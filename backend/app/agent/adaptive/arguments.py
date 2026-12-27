"""Read declared actor and patient relationships in either voice.

A relative clause can leave the requested *object* unsaid. Retain that slot
instead of assuming a named candidate must perform every verb. Only complete
argument spans count. An omitted actor or an unrelated event stays open.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from .language import DETERMINER, tags
from .logic import Status
from .predicates import Question, Span, forms, negative
from .quantities import entails, intersection


def observed_window(numbers, as_of):
    observed = intersection(numbers)
    if not observed or observed[0] != "literal:calendar_day":
        return False
    return not as_of or observed[1] <= (datetime.fromtimestamp(as_of, UTC).date().toordinal(), 0)


def event_status(question, numbers, *, denial):
    """An event can recur. Neither one occurrence outside the window nor
    a partial denial proves non-occurrence over the entire requested span.
    """
    if denial:
        if not numbers or question.amounts and entails(numbers, question.amounts) == Status.SUPPORTED:
            return Status.CONTRADICTED
        return Status.UNKNOWN
    status = question.compare(numbers)
    return status if status == Status.SUPPORTED else Status.UNKNOWN


def _description(values):
    return values[1:] if values and values[0] in DETERMINER else values


def _same_type(words, target):
    nominal = _description(words)
    return (
        bool(target)
        and len(nominal) == len(target)
        and all(not negative(w) and forms(w) & t for w, t in zip(nominal, target))
    )


def _auxiliary(word):
    return word.removesuffix("n't")


def _completed(word):
    return word.endswith("ed") or bool({"VBD", "VBN"}.intersection(tags(word)))


def _date_part(words, numbers):
    return tuple(
        w
        for w in words
        if not any(bound.unit.startswith("calendar_") and bound.start <= w.start < bound.end for bound in numbers)
    )


def _date_stripped(words, numbers):
    if not numbers:
        return words
    remaining = _date_part(words, numbers)
    if len(remaining) != len(words) and remaining and remaining[-1].value in {"on", "in"}:
        return remaining[:-1]
    return remaining


@dataclass(frozen=True, slots=True)
class ObjectClause:
    actor: tuple[str, ...]
    predicate: frozenset[str]
    question: Question
    completed: bool

    @classmethod
    def interpret(cls, question):
        if question.target or any(not b.unit.startswith("calendar_") for b in question.amounts):
            return None
        words = _date_stripped(question.words, question.amounts)
        values = tuple(w.value for w in words)
        if len(words) < 2:
            return None
        if values.count("by") == 1:
            # Passive relative with a stated agent.
            at = values.index("by")
            if at < 1 or at == len(values) - 1 or not _completed(values[at - 1]):
                return None
            if set(values[: at - 1]) - {"was", "were", "been", "is", "are", "not", "never"}:
                return None
            verb = values[at - 1]
            actor = values[at + 1 :]
        elif _completed(values[-1]) or "did" in values:
            # Inflected predicate at the end of a relative, or inversion.
            # Require a real subject NP, never a loose descriptor.
            verb = values[-1]
            start = int(values[0] == "did")
            if not start and not (words[0].raw.istitle() or values[0] in DETERMINER):
                return None
            actor = tuple(v for v in values[start:-1] if v not in {"did", "not", "never"})
        else:
            return None
        actor = _description(actor)
        if (
            not actor
            or len(actor) > 10
            or set(actor) & {"any", "by", "and", "or", "it", "we", "they", "its", "which", "not", "never", "only"}
        ):
            return None
        return cls(actor, forms(verb), question, _completed(verb) or "did" in values)

    def locate(self, part: Span, owner, target, *, direct, as_of):
        words = _date_stripped(part.words, part.numbers)
        values = tuple(w.value for w in words)
        predicates = [i for i, v in enumerate(values) if forms(v) & self.predicate]
        if len(predicates) != 1:
            return None
        point = predicates[0]
        prefix, suffix = values[:point], values[point + 1 :]
        passive = suffix[:1] == ("by",)
        # Associate auxiliaries with this predicate only. No implicit agent
        # inference through a second predicate, preposition or possessive.
        i = len(prefix)
        while i and _auxiliary(prefix[i - 1]) in {
            "did",
            "does",
            "do",
            "was",
            "were",
            "is",
            "are",
            "has",
            "have",
            "been",
            "not",
            "never",
        }:
            i -= 1
        denial = [v for v in prefix[i:] if negative(v)]
        auxiliaries = tuple(map(_auxiliary, prefix[i:]))
        if passive:
            if not set(auxiliaries) & {"was", "were", "is", "are", "been"}:
                return None
            actor, patient = suffix[1:], words[:i]
        else:
            if set(auxiliaries) & {"was", "were", "is", "are", "been"}:
                return None
            actor, patient = prefix[:i], words[point + 1 :]
        if not actor or not patient or not owner:
            return None
        n = len(owner)
        if tuple(w.raw for w in patient[-n:]) == owner:
            apposition = tuple(w.value for w in patient[:-n])
            if apposition and not _same_type(apposition, target):
                return None
        elif direct and patient[0].value == "this":
            apposition = tuple(w.value for w in patient[1:])
            if not _same_type(apposition, target):
                return None
        else:
            return None
        exclusive = actor[:1] == ("only",)
        actor = _description(actor[int(exclusive) :])
        exact = actor == self.actor
        if not exact and not (
            exclusive and len(actor) == len(self.actor) == 1 and words[1].raw.istitle() and not passive
        ):
            return None
        if len(denial) > 1 or denial and not exact:
            return None
        if part.numbers and not observed_window(part.numbers, as_of):
            return None
        if self.completed and not (_completed(values[point]) or "did" in auxiliaries):
            return None
        relation = event_status(self.question, part.numbers, denial=not exact or bool(denial))
        if self.question.node.negative:
            relation = relation.invert()
        role = "passive_recipient" if passive else "active_object"
        return relation, bool(apposition), role


def linked_events(objects, part, owner, target, sentence, *, typed, direct, as_of):
    """Return only referenced claims. An event need not establish category membership."""
    # A dependent, unparsed lead-in or tail may change attribution or
    # modality. Only admit an exact terminal apposition on the object.
    if part.words[0] is not sentence[0]:
        return
    tail = tuple(w.value for w in sentence[len(part.words) :])
    if tail and not (tail[0] == "," and _same_type(tail[1:], target)):
        return
    for n, clause in objects.items():
        found = clause.locate(part, owner, target, direct=direct, as_of=as_of)
        if not found:
            continue
        status, membership, role = found
        if status in (Status.SUPPORTED, Status.CONTRADICTED):
            yield n, role, status, part.words[-1].end
        if typed is None:
            continue
        if membership:
            yield typed, "apposition", Status.SUPPORTED, part.words[-1].end
        elif tail and role == "active_object":
            yield typed, "apposition", Status.SUPPORTED, sentence[-1].end


def exclusive_event(question, body, as_of):
    """Exclusivity is evidence only for the same completed event and arguments.

    A bounded interval says nothing about which individual days in it
    witnessed the event. An explicitly exclusive window disjoint from
    the request can, however, disprove occurrence in the requested period.
    """
    from .quantities import bounds

    if (
        len(question.amounts) != 1
        or not question.amounts[0].unit.startswith("calendar_")
        or question.amounts[0].end != question.words[-1].end
        or question.node.negative
        or not _completed(question.words[0].value)
    ):
        return None
    wanted = tuple(w.raw for w in question.words if w.end <= question.amounts[0].start)
    if (
        not wanted
        or tuple(w.raw for w in body[: len(wanted)]) != wanted
        or any(t.casefold() in {"only", "not", "no", "never", "either", "except", "unless"} for t in wanted)
    ):
        return None
    tail = tuple(w.value for w in body[len(wanted) :])
    if len(tail) == 3 and tail[:2] in {("only", "on"), ("only", "in")}:
        span = bounds(" ".join(tail[1:]))
    elif len(tail) == 5 and tail[:2] == ("only", "from") and tail[3] == "to":
        span = bounds("from " + tail[2] + " through " + tail[4])
    else:
        return None
    if (
        len(span) != (len(tail) - 1) // 2
        or any(not b.unit.startswith("calendar_") for b in span)
        or not observed_window(span, as_of)
    ):
        return None
    status = entails(question.amounts, span)
    return status if status in {Status.SUPPORTED, Status.CONTRADICTED} else None
