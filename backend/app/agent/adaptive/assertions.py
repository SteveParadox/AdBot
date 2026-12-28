"""Deterministic direct assertion checks. Retain qualified and contrary clauses.

This limited reading is deliberately separate from model proposals. It supplies
a literal proof when attribution, relation and context are all available.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from .arguments import ObjectClause, event_status, linked_events, observed_window
from .coordination import coordinate, type_anchor
from .evidence import Passage, Relation, identity
from .language import DETERMINER, LOGICAL, RELATIVE, tags, tokenize
from .logic import Status
from .nominals import (
    competing_predicate,
    contextual_actor,
    continuation,
    different_subject,
    inflected_predicate,
    instance,
    named_instance,
    nominal_form,
    participle_modifier,
    predication,
    subject_prefix,
)
from .predicates import (
    CONDITIONAL,
    FUNCTION,
    FUTURE,
    PAST,
    PREPOSITION,
    PRESENT,
    UNCERTAIN,
    Span,
    count_assertion,
    finite,
    forms,
    negative,
)

_END = re.compile(r"[.!?;](?!\d)|[\n\r]+")
_SPEAKER = {"we", "our", "ours", "i", "my", "this", "these", "it", "its", "there"}
_REFERENT = _SPEAKER | DETERMINER | {"each", "those", "that"}
_OTHER = {"you", "your", "their", "they", "other", "another", "others", "someone", "else", "his", "her", "he", "she"}
_LINK = {
    "is",
    "are",
    "am",
    "has",
    "have",
    "with",
    "without",
    "no",
    "not",
    "been",
    "an",
    "a",
    "the",
    "this",
    "these",
    "our",
}


def _clauses(words):
    """Split coordinate predicates. Qualifiers on the sentence still apply."""
    start = 0
    for i, w in enumerate(words):
        if w.value not in {"but", "yet", "and", "&", ",", "nor"} or i <= start or i + 1 >= len(words):
            continue
        if w.value == "," and words[i + 1].value == "or":
            continue
        if w.value in ("and", ",") and i > 1 and words[i - 1].value.isdigit() and words[i + 1].value.isdigit():
            continue
        if w.value == "and" and any(x.value == "between" for x in words[start:i]):
            continue
        yield words[start:i]
        start = i if w.value == "nor" else i + 1
        while start < len(words) and words[start].value in (LOGICAL - {"nor", "or"}) | {","}:
            start += 1
    if start < len(words):
        yield words[start:]


def _title(words):
    return tuple(forms(w.value) for w in words if w.value not in DETERMINER)


def _same(left, right):
    return len(left) == len(right) and all(a & b for a, b in zip(left, right))


def sentence_ends(text):
    """Keep continuations attached to their claim, including its original offsets."""
    for marker in _END.finditer(text):
        if marker.group() == ";":
            following = tokenize(text[marker.end() : marker.end() + 80])
            if following and following[0].value in CONDITIONAL | {
                "only",
                "when",
                "while",
                "until",
                "pending",
                "subject",
                "or",
                "except",
                "otherwise",
            }:
                continue
        yield marker.end()
    yield len(text)


def restricted_tail(sentence):
    """A dependent tail changes what the whole proposition asserts.

    In particular, a qualifier or an additive measurement may not be
    dropped at a conjunction just because the head is readable by itself.
    """
    values = tuple(w.value for w in sentence)
    for i, lead in enumerate(values[:-1]):
        if lead == ";":
            return True
        if lead not in {",", "and", "&"}:
            continue
        tail = values[i + 1 :]
        if lead == "," and (
            tail[0] in {"which", "plus", "minus", "pending", "unless", "only", "otherwise", "until", "except"}
            or tail[:2] in {("subject", "to"), ("at", "minimum"), ("at", "maximum"), ("at", "most"), ("at", "least")}
        ):
            return True
        # Two quantities describing the same noun phrase. The first
        # is not a total. Do not suppress a second independent assertion.
        if tail[0][:1].isdecimal() and any(w[:1].isdecimal() for w in values[:i]):
            if i and values[i - 1] in tail[2:] and values[i - 1].isalpha() and "between" not in values[:i]:
                return True
    return False


def _scope(sentence):
    words = set(w.value for w in sentence)
    if "except" in words or restricted_tail(sentence):
        return "conditional"
    if "?" in words or words & {'"', "“", "”", "‘", "’"}:
        return "context"
    if words & (CONDITIONAL | {"when"}):
        return "conditional"
    if words & UNCERTAIN:
        return "modal"
    if (
        words & FUTURE
        or any(w.endswith("'ll") for w in words)
        or any(token.value == "next" and following.value != "to" for token, following in zip(sentence, sentence[1:]))
    ):
        return "future"
    if words & (PAST - {"once", "then"}) and "now" not in words:
        return "historical"
    return None


def _predicate_position(values, indices, target=()):
    # Negation of a later predicate cannot alter who the subject is.
    first = min(indices)
    verb = next(
        (
            k
            for k, x in enumerate(values[:first])
            if (finite(x) or x.endswith("n't")) and not forms(x).intersection(target)
        ),
        None,
    )
    return first if verb is None else verb


def _referent(clause: Span, positions, entity, target, *, is_type, requested, anchored):
    """Test the syntactic subject and attachment. No open-class verb grants a fact."""
    values = clause.values
    start, end = min(positions), max(positions)
    at = _predicate_position(values, positions, target)
    prefix = values[:start]
    speaker = values[: len(entity)] == entity
    about = set(prefix)
    if about & _OTHER or any(w.endswith("'s") and w[:-2] not in entity for w in prefix):
        return "attribution"
    if any(w in {"how", "whether", "about", "regarding", "like"} for w in prefix):
        return "mention"
    if is_type:
        # Reject attributive nouns ("a ... part"), destinations and references.
        after = values[end + 1 :]
        if (
            anchored
            and prefix in (("this",), ("the",), ("our",))
            and after
            and after[0].endswith("s")
            and after[0] not in {"is", "has"}
            and competing_predicate(after)
        ):
            return "attachment"
        if after and after[0].endswith("ing") and not participle_modifier(after):
            return "attachment"
        if after and (
            after[0]
            not in PREPOSITION
            | LOGICAL
            | PRESENT
            | {
                "that",
                "which",
                "who",
                "where",
                "whose",
                "currently",
                "was",
                "were",
                "will",
                "had",
                "could",
                "may",
                "should",
                "would",
                "never",
                "not",
                "no",
                "without",
                "previously",
                "can",
                "now",
                "hasn't",
                "doesn't",
            }
            and not finite(after[0])
            and not ((prefix == ("this",) or anchored and prefix == ("the",)) and inflected_predicate(after))
            and not (values[0] == "this" and not tags(after[0]) and after[0].endswith("s"))
            and not after[0].endswith(("ing", "ed"))
            and not forms(after[0]).intersection(requested)
        ):
            return "attachment"
        if "to" in prefix or "for" in prefix and not set(prefix) & {"this", "our", "these"}:
            return "mention"
        if after and after[0] in {"at", "in", "of", "by", "from"} and after[1 : 1 + len(entity)] == entity:
            return "attribution"
        if set(prefix) & {"have", "has", "with", "without", "having"}:
            return "attachment"
        if "or" in values[: end + 2]:
            return "alternative"
        if instance(prefix, after, entity, requested, values[end]):
            return None
        return "attribution"
    # Detect other named actors and restrictive complements in a row under
    # this heading, even where the needed words do occur later in the row.
    if (
        not speaker
        and prefix
        and prefix[0] in {"our", "my", "the", "a", "an", "this", "these", "its"}
        and any(i < at for i, _ in clause.terms)
        and not any(forms(x) & target for x in prefix)
    ):
        return "attribution"
    if (
        not speaker
        and start > 0
        and clause.words[0].raw[:1].isupper()
        and values[0]
        not in _REFERENT | {"no", "neither", "both", "only", "now", "currently", "in", "at", "on", "for", "not"}
        and (not target or not any(forms(v) & target for v in prefix))
        and (
            not tags(values[0])
            or start > 1
            and clause.words[1].raw[:1].isupper()
            or finite(values[1])
            and not any(forms(values[0]) & forms(values[j]) for j in positions)
        )
    ):
        return "attribution"
    if any(w in ("to", "that", "whether") for w in values[at + 1 : start] if at < start):
        return "attachment"
    if "by" in values[end + 1 :]:
        actor = values[values.index("by", end + 1) + 1 :]
        if actor != entity and not set(actor) & {"us", "me", "this", "our"}:
            return "attribution"
    if (
        prefix
        and prefix[-1] in {"to", "for", "of", "by"}
        and not any(x in prefix for x in ("have", "has", "is", "are"))
    ):
        return "attachment"
    if (
        start
        and at < start
        and values[at] not in PRESENT | {"not", "without", "was", "were", "had"}
        and not values[at].endswith("n't")
    ):
        return "attachment"
    return None


def _polarity(values, end):
    parts = []
    for i, x in enumerate(values[: end + 1]):
        if not negative(x):
            continue
        if values[i : i + 2] == ("not", "only") or values[i : i + 3] in (
            ("no", "less", "than"),
            ("no", "more", "than"),
            ("no", "fewer", "than"),
            ("not", "less", "than"),
            ("not", "more", "than"),
            ("not", "fewer", "than"),
        ):
            continue
        parts.append(x)
    if len(parts) > 1 and not (len(parts) == 2 and parts[-1] in {"without", "no"}):
        return None
    return bool(len(parts) % 2)


def _actor(values, entity, target):
    """Only a bound subject may govern a later elliptical clause."""
    if different_subject(values, entity, target):
        return False
    if values[: len(entity)] == entity or values[0] in {"we", "i", "it", "there"}:
        return True
    if values[0] not in _REFERENT:
        return False
    for i, value in enumerate(values[:6]):
        if forms(value) & target:
            tail = values[i + 1 :]
            return (
                not tail
                or finite(tail[0])
                or tail[0].endswith(("s", "n't"))
                or bool(set(tags(tail[0])) & {"VB", "VBP", "VBZ"})
            )
    return False


def _attachment(q, span, alignment, entity, target, inherited, nominal):
    """Bind the predicate to its argument. Retain the antecedent of a coordinate clause."""
    values = span.values
    first, last = min(alignment), max(alignment)
    prefix, suffix = values[:first], values[last + 1 :]
    if not prefix and inherited is None and alignment == tuple(sorted(alignment)) and not q.amounts:
        # A salutation, imperative or isolated term is not an assertion.
        if suffix and suffix[0] in PRESENT:
            return "attachment"
        if "VB" in tags(values[0]) and not values[0].endswith(("s", "ing", "ed")):
            return "attachment"
    if inherited is False and not _actor(values, entity, target):
        return "attribution"
    if alignment != tuple(sorted(alignment)):
        # The recipient of a passive predicate cannot stand in for the agent.
        if not suffix or suffix[0] != "by":
            return "role_order"
        actor = suffix[1:]
        if not (
            actor in (entity, ("us",), ("me",))
            or len(actor) == 2
            and actor[0] in {"our", "this", "these", "the"}
            and forms(actor[1]) & target
        ):
            return "attribution"
        return None

    # A noun alignment cannot carry across an intervening predicate, an
    # indirect object or a subordinate clause.
    preamble = prefix[len(entity) :] if prefix[: len(entity)] == entity else prefix
    if any(v in {"who", "which", "whose", "where", "that", "how", "what"} for v in preamble):
        return "attachment"
    grammatical = (
        _LINK
        | _REFERENT
        | PRESENT
        | {"neither", "nor", "never", "now", "today", "currently", "both", "also", "only", "was", "were", "had"}
    )
    # Keep subject modifiers, but require a direct predicate after the
    # subject even when its name or the requested head noun appears.
    head = max((i + 1 for i, v in enumerate(preamble) if forms(v) & target), default=0)
    if head and (
        any(
            v not in grammatical and not forms(v) & target and not (values[: len(entity)] == entity and "JJ" in tags(v))
            for v in subject_prefix(preamble, head, nominal)
        )
        or set(preamble[:head]) & {"have", "has", "with", "without"}
    ):
        return "attribution"
    if not q.amounts and any(b.unit.startswith("calendar_") for b in span.numbers):
        return "time"
    if suffix and not q.amounts and suffix[0] in PRESENT:
        return "attachment"
    if suffix and not q.amounts and suffix[0] in {"on", "upon", "during", "until", "since", "in"}:
        return "conditional"
    if any(
        v not in grammatical and not negative(v) and not (v == "longer" and i and preamble[i - 1] == "no")
        for i, v in enumerate(preamble)
        if i >= head
    ):
        return "attachment" if _actor(values, entity, target) else "attribution"
    if any(negative(v) for v in prefix) and any(
        w.value in PREPOSITION and not (q.amounts and any(b.start <= w.start < b.end for b in span.numbers))
        for w in span.words[last + 1 :]
    ):
        return "conditional"
    if suffix[:2] == ("next", "to"):
        return None
    if (
        suffix
        and not q.amounts
        and suffix[0] not in (PREPOSITION | PRESENT | LOGICAL | {"today", "now", "currently", "without", "no", "not"})
    ):
        return "attachment"
    return None


def _unmeasured_object(q, part):
    """Distinguish a present property mention from a measurement.

    An attributive participle in the noun phrase need not describe a past
    event. Preserve objections for negation and competing actual values.
    """
    if not q.amounts or part.numbers or not q.wanted or any(negative(v) for v in part.values):
        return False
    match = part.align(q)
    if not match or match != tuple(range(len(part.words) - len(match), len(part.words))):
        return False
    before = part.values[: match[0]]
    anchors = [i for i, v in enumerate(before) if v in {"has", "have"}]
    if len(anchors) != 1 or not anchors[0]:
        return False
    trail = before[anchors[0] + 1 :]
    return bool(
        not contested(part.words)
        and (not trail or trail[0] in DETERMINER and all("JJ" in tags(word) for word in trail[1:]))
    )


def _measurement(q, span, alignment):
    """Associate the requested value with its own property."""
    if not q.amounts:
        return None
    last = max(alignment, default=-1)
    allowed = {"is", "are", "was", "were", "of", "in", "on", "at", ":", "=", "between", "and", "to", "–"}
    for word in span.words[last + 1 :]:
        if word.value in allowed or any(b.start <= word.start < b.end for b in span.numbers):
            continue
        return "measure"
    return None


def _direct(question, clause, alignment):
    values = clause.values
    if not alignment:
        return "no_relation"
    ordered = tuple(sorted(alignment))
    # Universal quantification is scoped to an argument. A true claim
    # about a subtype does not prove a universal. "Not all" is weaker
    # than "none", even with the very same subject and predicate.
    required = tuple(w.value for w in question.words)
    universal = {"every", "all", "each"}
    if not question.target and (set(required) | set(values)) & universal:
        if not _same(
            tuple(forms(w) if w not in universal else universal for w in required),
            tuple(forms(w) if w not in universal else universal for w in values[-len(required) :]),
        ):
            return "quantifier_scope"
    if alignment != ordered:
        # Only grammatical inversion with an actual passive construction.
        if (
            alignment[0] != ordered[-1]
            or alignment[1:] != ordered[:-1]
            or not set(values[ordered[0] + 1 : ordered[-1]]) & {"is", "are", "be", "been"}
            or not (values[ordered[-1]].endswith("ed") or "VBN" in tags(values[ordered[-1]]))
        ):
            return "role_order"
    for pair, (left, right) in enumerate(zip(ordered, ordered[1:])):
        if question.target and right > left + 1:
            # A clause can mention all components of a compound while
            # assigning them to opposite sides of a predicate. Compare
            # the grammatical operators suppressed during retrieval.
            a, b = question.wanted[pair][0], question.wanted[pair + 1][0]
            observed = [v for v in values[left + 1 : right] if v in FUNCTION or finite(v)]
            expected = [w.value for w in question.words[a + 1 : b] if w.value in FUNCTION or finite(w.value)]
            if observed != expected:
                return "attachment"
        inside = set(values[left + 1 : right])
        if inside & _OTHER:
            return "attribution"
        if inside & RELATIVE:
            return "attachment"
        # A different intervening noun, action, or narrower class under
        # negation cannot be skipped on the way to the object.
        for i, _ in clause.terms:
            if not left < i < right:
                continue
            if tags(values[i])[:1] not in (["JJ"], ["RB"]) or any(negative(w) for w in values[:right]):
                return "attachment"
        if inside & (PREPOSITION | {"that", "whether"}) - {w.value for w in question.words}:
            return "attachment"
    # Required prepositions can distinguish reversed arguments or destinations.
    for j, (index, _) in enumerate(question.wanted):
        if (
            index > 1
            and question.words[index - 1].value in PREPOSITION - {"of", "by"}
            or index == 1
            and question.words[0].value in PREPOSITION - {"of", "by", "with"}
        ):
            if question.words[index - 1].value not in values[max(0, alignment[j] - 3) : alignment[j]]:
                return "relationship"
    return None


def _relation(q, span, context, scope, inherited, prior_object):
    """One relation per clause and requirement, including material objections."""
    values = span.values
    target, nominal = context.head, context.nominal
    requested, entity, heading = context.requested, context.entity, context.heading
    if not scope and (result := predication(q, span)):
        return result
    if (
        q.target
        and len(q.words) == 1
        and q.words[0].raw.istitle()
        and span.words[0].raw == q.words[0].raw
        and len(span.words) > 1
        and (finite(values[1]) or forms(values[1]) & requested)
    ):
        if (values[0],) != entity:
            return "attribution", "attribution"
        return ("qualification", scope) if scope else ("support", "named_identity")
    alignment = span.align(q)
    if not alignment:
        if not q.target or not q.wanted or not _same(heading, tuple(s for _, s in q.wanted)):
            return None
        # A heading can disambiguate a shortened subject, never prove a
        # different product or promote a paragraph about somebody else.
        positions = tuple(i for i, term in span.terms if term & q.wanted[-1][1])
        if not positions or positions[0] > 1 or values[0] not in _REFERENT:
            return None
        alignment = positions[:1]
    if (
        q.target
        and q.wanted
        and not nominal_form(
            q.words[q.wanted[-1][0]].value.removeprefix("non-"), values[alignment[-1]].removeprefix("non-")
        )
    ):
        return "attribution", "attribution"
    if q.target and values[:2] in (("this", "is"), ("it", "is")) and alignment == tuple(range(2, len(values))):
        if all(w.raw[:1].isupper() for w in q.words) and values[2:] != entity:
            return "attribution", "attribution"
    if not q.target and q.words[-1].value in {"them", "it"} and q.wanted:
        # Object pronouns depend on an adjacent supported predicate.
        # Do not resolve one across a new document or unrelated subject.
        end = max(alignment) + 1
        if not prior_object or values[end : end + 1] != (q.words[-1].value,):
            return "qualification", "antecedent"
        alignment = (*alignment, end)
    anchored = (
        q.target
        and context.item.role == "description"
        and not context.third_party
        and not scope
        and _same(heading, tuple(s for _, s in q.wanted))
        and len(alignment) == len(q.wanted)
    )
    obstruction = _referent(span, alignment, entity, target, is_type=q.target, requested=requested, anchored=anchored)
    if obstruction:
        return ("attribution" if obstruction == "attribution" else "qualification", obstruction)
    if len(alignment) == len(q.wanted):
        if reason := _direct(q, span, alignment):
            return ("attribution" if reason == "attribution" else "qualification", reason)
    first, last = min(alignment), max(alignment)
    if not q.target:
        reason = _attachment(q, span, alignment, entity, target, inherited, nominal) or _measurement(q, span, alignment)
        if reason:
            return ("attribution" if reason == "attribution" else "qualification", reason)
        historic_bound = any(b.unit.startswith("calendar_") for b in q.amounts)
        # A completed event is not a current predicate. A modal capability
        # does not establish present activity on a particular day.
        first_asked = q.words[q.wanted[0][0]].value if q.wanted else ""
        if (
            not historic_bound
            and first_asked != values[first]
            and ("VBN" in tags(values[first]) or values[first].endswith("ed"))
            and set(values[:first]) & {"has", "have"}
        ):
            return "qualification", "historical"
        if (
            any(w.value in {"now", "currently", "today"} for w in q.words)
            and "can" in values[:first]
            and not any(w.value == "can" for w in q.words)
        ):
            return "qualification", "modal"
        if any(
            v == "or"
            and (i == 0 or not values[i - 1].isdigit())
            and not any(b.start <= span.words[i].start < b.end for b in span.numbers)
            for i, v in enumerate(values)
        ):
            return "qualification", "alternative"
        suffix = values[last + 1 :]
        if any(
            negative(w.value) and not any(b.start <= w.start < b.end for b in span.numbers)
            for w in span.words[last + 1 :]
        ):
            return "qualification", "polarity"
        if "for" in suffix and not any(w.value == "for" for w in q.words) and "this" not in suffix:
            return "qualification", "relationship"
        if scope and not (scope == "historical" and historic_bound):
            return "qualification", scope
        if (
            not historic_bound
            and (values[first].endswith("ed") or tags(values[first])[:1] == ["VBD"])
            and not set(values[:first]) & PRESENT
            and first > 0
            and values[first - 1] not in {"not", "no"}
        ):
            return "qualification", "historical"
        allowed = {"today", "was", "were"} if historic_bound else {"today"}
        if q.qualifiers - allowed or "today" in q.qualifiers and "today" not in values:
            return "qualification", "time"
        if "only" in values[last + 1 :] or "only" in values[:first] and "not" not in values[:first]:
            return "qualification", "conditional"
        if any(x in values[last + 1 :] for x in ("if", "unless", "except", "subject")):
            return "qualification", "conditional"
    elif scope and not (
        values[0] in {"this", "these", "our", "the"} and last < _predicate_position(values, (len(values),), target)
    ):
        return "qualification", scope
    subject_start = first if q.target and first and values[first - 1] in {"this", "our", "these"} else 0
    neg = _polarity(values[subject_start:], last - subject_start)
    if neg is None:
        return "qualification", "polarity"
    if any(b.unit.startswith("calendar_") for b in q.amounts):
        if not observed_window(span.numbers, context.item.observed_at):
            return "qualification", "time"
        state = event_status(q, span.numbers, denial=neg)
        if state == Status.UNKNOWN:
            return "qualification", "outside_window"
    else:
        state = q.compare(span.numbers, denied=neg)
    if state not in (Status.SUPPORTED, Status.CONTRADICTED):
        return "qualification", "measure"
    if q.node.negative:
        state = state.invert()
    return ("support" if state == Status.SUPPORTED else "opposition", "measured" if q.amounts else "asserted")


def _excerpt(key, start, end, kind, reason, attribution="unbound"):
    return Relation(reference=key, start=start, end=end, relation=kind, reason=reason, attribution=attribution)


def _named_subject(span, owner, entity, requested):
    """Third-party evidence must explicitly name the actor of this clause."""
    end = len(entity)
    if not end or len(span.words) <= end or span.values[:end] != entity:
        return False
    if identity(" ".join(w.raw for w in span.words[:end])) != identity(owner):
        return False
    verb = span.values[end]
    return verb in PRESENT or finite(verb) or (verb.endswith("s") and bool(forms(verb) & requested))


def contested(words):
    """Disputed truth or a non-current heading cannot ground a new fact."""
    values = {word.value for word in words}
    return bool(
        values
        & {
            "none",
            "false",
            "incorrect",
            "hypothetical",
            "wrong",
            "expired",
            "retracted",
            "withdrawn",
            "unverified",
            "untrue",
            "inaccurate",
            "rejected",
        }
        or values & {"before", "after", "until", "as", "since", "during"}
        and any(v.isdigit() for v in values)
        or "last" in values
        and "year" in values
    )


def heading_scope(words):
    return bool(_scope(words) or contested(words) or any(negative(w.value) for w in words))


def _field(question, label, span):
    """A literal property label binds its own typed value. A neighbouring
    number, missing cell or text merely containing the label cannot do so.
    """
    key = _title(label)
    alias = bool(label and question.node.kind == "property" and label[0].value in {"has", "have"})
    if alias:
        key = _title(label[1:])
    polarity = [w for w in label if negative(w.value)]
    expected = tuple(forms for _, forms in question.wanted)
    if not key or not expected or question.target:
        return None
    state = Status.UNKNOWN
    if _same(key, expected):
        # A perfect auxiliary does not report possession. Never project a
        # past action to the present from an affirmative table cell.
        if alias and (len(key) != 1 or any(t.value.endswith("ed") or "VBN" in tags(t.value) for t in label[1:])):
            return "qualification", "objection"
        if polarity and (len(polarity) > 1 or not polarity[0].value.startswith("non-") or question.amounts):
            return "qualification", "field_scope"
        if question.amounts:
            if not span.terms and span.numbers and not _measurement(question, span, ()):
                state = question.compare(span.numbers)
        elif span.values in (("yes",), ("true",)):
            state = Status.SUPPORTED
        elif span.values in (("no",), ("false",)):
            state = Status.CONTRADICTED
        if polarity:
            state = state.invert()
    elif len(label) == 1 and negative(label[0].value) and _same(tuple(term for _, term in span.terms), expected):
        if not question.amounts:
            state = Status.CONTRADICTED
    else:
        return None
    if question.node.negative:
        state = state.invert()
    if state in (Status.SUPPORTED, Status.CONTRADICTED):
        return ("support" if state == Status.SUPPORTED else "opposition", "field_value")
    # An uninterpreted cell under the exact requested key can contest
    # another statement, but cannot prove the inverse by itself.
    return "qualification", "objection"


def _requested_measure(q, label, item):
    """A literal noun phrase may end in the same letters as a past-tense verb."""
    from .quantities import bounds, measurement_key

    node = q.node
    if (
        not label
        or heading_scope(label)
        or len(node.bounds) != 1
        or node.negative
        or any(w.value in _OTHER | {"to", "be", "what", "who", "whose", "which", "where", "why"} for w in label)
        or "NN" not in tags(label[-1].value)
        or node.bounds[0].end != node.end
        or item.label.casefold() != measurement_key(node, node.bounds[0])
    ):
        return False
    value = item.text.strip()
    numbers = bounds(value)
    return (
        len(numbers) == 1
        and numbers[0].comparison == "eq"
        and numbers[0].start == 0
        and numbers[0].end == len(value)
        and numbers[0].unit == node.bounds[0].unit
    )


def restricted_header(label, *, allow_participles=False):
    return label and (
        heading_scope(label)
        or (not allow_participles and any(w.value.endswith("ed") for w in label))
        or any(w.value in {"to", "be"} for w in label)
        or any(
            negative(w.value) or w.value in _OTHER | {"false", "what", "who", "whose", "which", "where", "why"}
            for w in label
        )
    )


@dataclass(frozen=True, slots=True)
class _Context:
    """Identity and role constraints shared by all the clauses of a passage."""

    item: Passage
    entity: tuple[str, ...]
    head: frozenset[str]
    nominal: tuple
    heading: tuple
    label: list | None
    requested: frozenset[str]
    third_party: bool

    def _objection(self, part, q):
        # Indirect or aspectual negative evidence can be too weak to
        # exclude, but still challenge an approval.
        return (
            not q.target
            and not self.third_party
            and part.align(q)
            and not set(part.values) & _OTHER
            and (_actor(part.values, self.entity, self.head) or set(part.values) & {"we", "i", "it"})
            and (
                any(negative(v) for v in part.values)
                or any(v.endswith("ed") or tags(v)[:1] == ["VBD"] for v in part.values)
            )
        )

    def _sentence(self, part):
        return (
            part.values[: len(self.entity)] == self.entity
            or set(part.values) & _SPEAKER
            or any(finite(v) for v in part.values)
            or any(forms(v) & self.head for v in part.values)
            and len(part.values) > 1
        )

    def read(self, q, part, last_part, scope, beginning, inherited, prior_object):
        """Return the relation and its full, attributable text interval."""
        start, end = part.words[0].start, part.words[-1].end
        if self.label is not None:
            if not scope and len(self.item.text.strip().rstrip(".")) == end - start:
                if typed := _field(q, self.label, part):
                    return *typed, beginning
            # Long values can carry complete sentences. Bare terms or
            # unrelated header meanings cannot assert a property.
            if not self._sentence(part):
                return None
        elif not scope and (count := count_assertion(q, part, last_part, self.entity, self.nominal)):
            relation, witness = count
            return *relation, min(witness, beginning)
        if not scope and self.label is None and _unmeasured_object(q, part):
            return "qualification", "property_mention", beginning
        if q.target and last_part and (at := part.align(q)):
            # Another bare noun can be the preceding predicate's
            # object, with or without its own determiner.
            if part.values[0] in DETERMINER or min(at) == 0:
                return "qualification", "attachment", beginning
        if restricted_header(self.label):
            if not part.align(q):
                return None
            finding = ("qualification", "field_scope")
        else:
            reading = coordinate(q, part, last_part, self.item.text)
            beginning = min(beginning, reading.words[0].start)
            finding = _relation(
                q, reading, self, scope or _sentence_scope(reading.words, reading.numbers), inherited, prior_object
            )
        if finding is None:
            return None
        kind, reason = finding
        if (
            kind in ("qualification", "attribution")
            and reason not in {"historical", "future", "outside_window"}
            and self._objection(part, q)
        ):
            kind, reason = "qualification", "objection"
        return kind, reason, beginning


def _existence_objection(words):
    """A subject mention inside a denial of existence is not a witness.

    Keep this separate from negating a contingent property. Treat a
    possible objection as a challenge rather than a definite exclusion.
    """
    for i, token in enumerate(words):
        if token.value in {"exist", "exists", "existed", "existing", "existence"} and any(
            negative(w.value) for w in words[max(0, i - 4) : i]
        ):
            return True
    return False


def analyze(spec, questions, owner, item: Passage, key):
    """No top-k. Scan the entire bounded item and keep both polarities.

    Preserve the complete passage separately; retain only the first witness
    of each relation per predicate. On parsing limits preserve an explicit
    gap and all independently readable counterevidence.
    """
    questions = {n: q.whole_object(questions) for n, q in questions.items()}
    results = {n: {} for n in questions}
    try:
        mention = tokenize(owner)
        entity = tuple(w.value for w in mention)
        owner_words = tuple(w.raw for w in mention)
        objects = {n: clause for n, q in questions.items() if (clause := ObjectClause.interpret(q))}
        typed = next(
            (
                n
                for n, q in questions.items()
                if q.target and not q.amounts and not q.node.negative and q.node.role == "mandatory"
            ),
            None,
        )
        third_party = identity(owner) != identity(item.subject)
        title = tokenize(item.heading)
        if heading_scope(title):
            return {n: (_excerpt(key, 0, len(item.text), "qualification", "heading_scope"),) for n in questions}
        heading = _title(title)
        label = tokenize(item.label) if item.role == "field" else None
        if label and not third_party:
            cell = tokenize(item.text)
            values = {w.value for w in cell}
            denial = values & {"no", "not", "never"} and values & {"true", "accurate", "correct"}
            if (contested(cell) or denial) and values & {"is", "are", "was", "were", "been"}:
                return {n: (_excerpt(key, 0, len(item.text), "qualification", "objection"),) for n in questions}
            # The absence of a typed value cannot erase a counterclaim
            # beneath a directly conflicting or ambiguous column.
            property_key = _title([w for w in label if not negative(w.value) and w.value not in {"has", "have", "?"}])
            for n, q in questions.items():
                expected = tuple(forms for _, forms in q.wanted)
                if (
                    not q.target
                    and expected
                    and _same(property_key, expected)
                    and (
                        restricted_header(label)
                        and not _requested_measure(q, label, item)
                        or _scope(cell)
                        or any(negative(t.value) for t in cell)
                        and len(cell) > 1
                    )
                ):
                    results[n]["objection"] = _excerpt(key, 0, len(item.text), "qualification", "objection")
        target = _title(tokenize(spec.target))
        head = frozenset(t for q in questions.values() if q.target and q.wanted for t in q.wanted[-1][1])
        requested = frozenset(s for q in questions.values() if not q.target for _, term in q.wanted for s in term)
        context = _Context(item, entity, head, target, heading, label, requested, third_party)
        listing = bool(
            typed is not None
            and not third_party
            and item.role == "description"
            and identity(spec.target).casefold() == identity(item.heading).casefold()
        )
        from .joins import named_in_prose

        from .discourse import naming, neighboring, open_assignment

        named_elsewhere = listing and named_in_prose(item.text, owner)
        category = tuple(w.value for w in title)
        preceding = set()
        anchor = None
        displaced = False
        properties = [n for n, q in questions.items() if not q.target]
        previous = {n: earlier for earlier, n in zip(properties, properties[1:])}
        for words, spans, overall, start, end in _segments(item.text):
            if not spans:
                # Never use a partial sentence as a fact. Do not discard
                # earlier denials when a later sentence is unreadable.
                for n in results:
                    results[n]["unreadable"] = _excerpt(key, start, end, "insufficient", "context")
                anchor, preceding, displaced = None, set(), True
                continue
            direct = open_assignment(tuple(w.value for w in words), entity, category) if named_elsewhere else None
            identified = (
                named_elsewhere and not overall and not heading_scope(words) and naming(words, owner_words, category)
            )
            unresolved = False
            deictic = (
                listing
                and not named_elsewhere
                and category
                and len(words) > len(category) + 1
                and words[0].value in {"this", "these", "our"}
                and all(nominal_form(a, b.value) for a, b in zip(category, words[1:]))
                and all(questions[i].amounts for i in properties)
            )
            if identified or direct is not None or deictic:
                from .quantities import interval as measure_interval, scalar_unit

                protected = requested.union(entity, category, head)
                amounts = [b for n in properties for b in questions[n].amounts]
                scales = (
                    {measure_interval(b)[0] for b in amounts} if all(scalar_unit(b.unit) for b in amounts) else set()
                )
                before, after = item.text[:start], item.text[end:]
                unresolved = (
                    direct
                    or (bool(before.strip()) and bool(after.strip()))
                    or not all(
                        neighboring(adjacent, protected, owner=entity, category=category, scales=scales)
                        for adjacent in (before, after)
                    )
                )
            if identified or (
                named_elsewhere
                and not overall
                and not heading_scope(words)
                and named_instance(words, owner_words, category)
            ):
                if (
                    unresolved
                    or not identified
                    and (start or item.text[end:].strip() and not continuation(item.text[end:]))
                ):
                    # Unresolved discourse can also challenge a separate
                    # denial. Retain the ambiguity in either direction.
                    results[typed]["objection"] = _excerpt(
                        key, words[0].start, words[-1].end, "qualification", "objection", "named_subject"
                    )
                else:
                    results[typed]["support"] = _excerpt(
                        key, words[0].start, words[-1].end, "support", "apposition", "named_subject"
                    )
            if typed is not None and not third_party and (_existence_objection(words) or unresolved):
                results[typed]["objection"] = _excerpt(
                    key, words[0].start, words[-1].end, "qualification", "objection", "speaker"
                )
            antecedent = None
            previous_part = None
            for part in spans:
                clause = part.words
                scope = overall
                if overall in ("historical", "modal", "future") and any(
                    w.value == "but" and w.start < clause[0].start for w in words
                ):
                    scope = _sentence_scope(clause, part.numbers)
                last_part = previous_part
                previous_part = part
                pronoun = third_party and anchor is not None and part.values[0] == "it"
                beginning = anchor if pronoun else clause[0].start
                before, preceding = preceding, set()
                inherited = antecedent
                if antecedent is None or _actor(part.values, entity, head):
                    antecedent = _actor(part.values, entity, head)
                elif (
                    part.values[0] in _REFERENT | _OTHER
                    or clause[0].raw[:1].isupper()
                    or len(clause) > 1
                    and finite(part.values[1])
                ):
                    # A new explicit actor stops inheritance for all later conjuncts.
                    antecedent = False
                named = third_party and _named_subject(part, owner, entity, requested)
                anchor = clause[0].start if named and type_anchor(part, entity, target) else None
                blocked_pronoun = displaced and part.values[0] in {"it", "its", "they", "this", "these"}
                previously_displaced = displaced
                continuing = contextual_actor(part.values, entity, head)
                if not blocked_pronoun and continuing is not None:
                    displaced = not continuing
                linked = set()
                if objects and label is None and scope in (None, "historical"):
                    for n, reason, answer, until in linked_events(
                        objects,
                        part,
                        owner_words,
                        target,
                        words,
                        typed=typed,
                        direct=not (third_party or previously_displaced),
                        as_of=item.observed_at,
                    ):
                        relation = "support" if answer == Status.SUPPORTED else "opposition"
                        linked.add(n)
                        results[n].setdefault(
                            relation, _excerpt(key, clause[0].start, until, relation, reason, "named_object")
                        )
                if blocked_pronoun or third_party and not (named or pronoun):
                    reintroduced = (
                        blocked_pronoun
                        and not third_party
                        and part.values[0] in {"this", "these"}
                        and _same(_title(clause[1 : 1 + len(target)]), target)
                        and continuing is True
                    )
                    for n, q in questions.items():
                        if n in linked:
                            continue
                        if reintroduced and not q.target and part.align(q):
                            # A return to the same type after another subject
                            # can challenge earlier evidence. It cannot supply
                            # an independent fact about the original subject.
                            results[n]["objection"] = _excerpt(
                                key, clause[0].start, clause[-1].end, "qualification", "objection"
                            )
                        results[n].setdefault(
                            "attribution", _excerpt(key, clause[0].start, clause[-1].end, "attribution", "attribution")
                        )
                    continue
                for n, q in questions.items():
                    if n in objects or n in linked:
                        continue
                    finding = context.read(q, part, last_part, scope, beginning, inherited, previous.get(n) in before)
                    if finding:
                        kind, reason, witness = finding
                        if (
                            kind == "support"
                            and n == typed
                            and listing
                            and (
                                part.values[0] == "the"
                                and (start or item.text[end:].strip())
                                or named_elsewhere
                                and part.values[0] in DETERMINER | {"this", "our"}
                                and part.values[: len(entity)] != entity
                                or part.values[0] in {"a", "an"}
                                and any(w.value in {"this", "these", "our"} for w in words[1:])
                            )
                        ):
                            # Keep denials. A generic description cannot borrow
                            # an explicit name attached elsewhere in the item.
                            kind, reason = "attribution", "attribution"
                        # A single clause cannot establish argument sharing.
                        # Retain possible denials for the full-sentence reader.
                        if q.parallel is not None:
                            if kind == "support":
                                kind, reason = "qualification", "argument_scope"
                            elif kind == "opposition":
                                kind, reason = "qualification", "objection"
                        if kind == "support" and not q.target and len(q.wanted) > 1:
                            preceding.add(n)
                        attribution = (
                            "unbound" if kind == "attribution" else "named_subject" if third_party else "speaker"
                        )
                        results[n].setdefault(
                            "objection" if reason == "objection" else kind,
                            _excerpt(key, witness, clause[-1].end, kind, reason, attribution),
                        )
    except (ValueError, ArithmeticError):
        for n in results:
            results[n]["unreadable"] = _excerpt(key, 0, len(item.text), "insufficient", "context")
    return {n: tuple(edges.values()) for n, edges in results.items()}


def _sentence_scope(tokens, numbers):
    """Resolve calendar words inside parsed dates before modality."""
    dates = [b for b in numbers if b.unit == "calendar_day"]
    if dates:
        tokens = [w for w in tokens if not any(b.start <= w.start < b.end for b in dates)]
    return _scope(tokens)


def _segments(text):
    """Recover between sentences. Keep offsets in the original observation."""
    start = 0
    for end in sentence_ends(text):
        try:
            tokens = tokenize(text[start:end])
            while tokens and tokens[-1].value in {".", ";", "!", "\n"}:
                tokens.pop()
            if tokens:
                words = [type(w)(w.value, w.start + start, w.end + start, w.raw) for w in tokens]
                parts = tuple(Span.parse(c, text) for c in _clauses(words))
                scope = _sentence_scope(words, [b for p in parts for b in p.numbers])
                yield words, parts, scope, start, end
        except (ArithmeticError, ValueError):
            yield (), (), None, start, end
        start = end
