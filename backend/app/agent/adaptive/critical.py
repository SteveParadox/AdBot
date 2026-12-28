"""A second, source-first reading.

Look for an entire, independently parseable assertion and test its participants.
Unlike retrieval, a failed alignment here is silent. It is neither a negative
label nor a vote against evidence read through a different construction.
"""

from __future__ import annotations

from typing import Literal

from .evidence import Decision, Passage, Relation, _finding, _retired, decide, identity, observations
from .language import tags, tokenize
from .logic import Evaluator, Record, Status
from .nominals import different_subject, nominal_form
from .arguments import exclusive_event
from .scope_proofs import denials, independent_count, direct_activity
from .predicates import (
    CONDITIONAL,
    FUTURE,
    PAST,
    PREPOSITION,
    UNCERTAIN,
    forms,
    negative,
    questions,
)
from .quantities import bounds, entails, is_count_unit

_ARTICLE = {"a", "an", "the"}
_COPULA = {"is", "are", "am"}
_SUBJECT = {"this", "these", "our", "the"}
_POSSESSION = {"has", "have", "with", "without"}
_FIXED = PREPOSITION | {"is", "are", "in", "it", "they", "to", "of", "by", "all", "each", "some", "any", "only"}
_UNSTABLE = FUTURE | CONDITIONAL | PAST | UNCERTAIN | {"except", "otherwise", "until", "alleged", "former", "pending"}
_TENSE = _COPULA | _POSSESSION | {"can", "do", "does"}


class Objection(Record):
    node: int
    kind: Literal["disproof", "inconsistent", "scope", "missing"]
    sources: tuple[str, ...]


class Reading(Record):
    initial: Decision
    observations: tuple[str, ...]
    objections: tuple[Objection, ...]


def _same(left, right):
    return bool(
        left
        and len(left) == len(right)
        and all(
            x == y
            or x in {"each", "every", "all"}
            and y in {"each", "every", "all"}
            or x not in _FIXED
            and y not in _FIXED
            and not negative(x)
            and not negative(y)
            and forms(x) & forms(y)
            for x, y in zip(left, right, strict=True)
        )
    )


def _bare(values):
    return values[1:] if values and values[0] in _ARTICLE else values


def _sentences(text, *, inquiry=False):
    # A question, quotation or clipped clause is not a direct assertion.
    from .assertions import sentence_ends

    # Keep the tokenizer's per-sentence work cap without dropping later
    # denials in an otherwise readable passage.
    start = 0
    for end in sentence_ends(text):
        words = tokenize(text[start:end])
        if words:
            if words[-1].value in {".", ";", "\n"} or inquiry and words[-1].value == "!":
                words.pop()
            if words and words[-1].value in {"?", "!"}:
                words = []
            yield [type(w)(w.value, w.start + start, w.end + start, w.raw) for w in words]
        start = end


def _words(words):
    return tuple(w.value for w in words)


def _voice(predicate, statement, actor):
    """A passive needs the entire patient and the same event.

    An omitted agent can refer to an established subject in its own record.
    A named different agent, changed tense, or modifier prevents that reading.
    """
    if len(predicate) < 2 or len(statement) < 3 or predicate[0] in _TENSE | PREPOSITION:
        return None
    copula = next((i for i, w in enumerate(statement) if w in _COPULA), -1)
    if copula < 1:
        return None
    object_part = statement[:copula]
    remainder = statement[copula + 1 :]
    if not remainder:
        return None
    negative_object = object_part[0] == "no"
    if negative_object:
        object_part = object_part[1:]
    if not _same(_bare(object_part), _bare(predicate[1:])):
        return None
    denial = remainder[0] == "not"
    if denial:
        remainder = remainder[1:]
    if not remainder or (denial and negative_object):
        return None
    verb = remainder[0]
    if not ("VBN" in tags(verb) or verb.endswith("ed")) or not forms(verb) & forms(predicate[0]):
        return None
    if len(remainder) > 1 and (remainder[1] != "by" or remainder[2:] != actor):
        return None
    return Status.CONTRADICTED if denial or negative_object else Status.SUPPORTED


def _predicate(raw):
    """Retain voice, modality, subject complements and argument order."""
    if raw and raw[0] in {"either", "both"}:
        raw = raw[1:]
    if not raw:
        return None
    if raw[0] in {"doesn't", "don't", "cannot", "can't"}:
        raw = ("not", *raw[1:])
    if len(raw) > 1 and raw[0] in {"does", "do"}:
        raw = raw[1:]
    copula = raw[0] in _COPULA
    mode = "copula" if copula else "possession" if raw[0] in _POSSESSION else "predicate"
    if mode != "predicate":
        raw = raw[1:]
    if raw and raw[0] in {"not", "no", "never", "without"}:
        raw = raw[1:]
    if not raw or any(negative(w) or w in _UNSTABLE for w in raw):
        return None
    body = _bare(raw)
    if not body:
        return None
    return mode, body


def _simple(q, text, *, anchored=False, intransitive=False):
    # Full-substitution proof. No removing unmatched words between arguments.
    asked = _words(q.words)
    explicit = _predicate(asked)
    observed = _predicate(text)
    if not explicit or not observed:
        return None
    kind, left = explicit
    voice, right = observed
    if not _same(left, right):
        return None
    denial = any(negative(x) for x in text)
    if kind != voice and not (
        kind == "predicate"
        and voice == "possession"
        and anchored
        and (left[0] == right[0] or not (right[0].endswith("ed") or "VBN" in tags(right[0])))
        or kind == "predicate"
        and voice == "copula"
        and left[0] == right[0]
        and (left[0].endswith("ed") or "VBN" in tags(left[0]))
    ):
        return None
    if kind == voice == "predicate":
        if (
            not intransitive
            and len(left) == 1
            and tags(left[0])[:1] not in (["VB"], ["VBP"], ["VBZ"])
            or left[0] in PREPOSITION
            or left[0] != right[0]
            and (right[0].endswith("ed") or tags(right[0])[:1] == ["VBD"])
        ):
            return None
    return Status.CONTRADICTED if denial else Status.SUPPORTED


def _measurement(q, words, text, *, possession):
    """Check the whole measured noun phrase, including the tail of a multi-word unit."""
    terms = _words(words)
    if terms.count("while") == 1:
        cut = terms.index("while")
        second = terms[cut + 1 :]
        # A contrast between two overt subjects can preserve the first
        # comparison. A temporal condition without a second quantity cannot.
        if (
            cut >= 3
            and len(second) >= 4
            and second[0] in _ARTICLE
            and terms[0] in _POSSESSION | _COPULA
            and terms[0] in second[2:]
            and bounds(text[words[cut + 1].start : words[-1].end])
        ):
            words = words[:cut]
    observed = bounds(text[words[0].start : words[-1].end], words[0].start)
    if (
        not observed
        or any(b.unit.startswith("calendar_") for b in (*q.amounts, *observed))
        or not all(b.unit for b in (*observed, *q.amounts))
    ):
        return None

    # A comparison belongs to one predicate. A second amount can
    # constrain the first only through an immediate interval connector.
    for low, high in zip(observed, observed[1:]):
        if text[low.end : high.start].strip().casefold() not in {"to", "–", "—", "-", "and"}:
            return None

    def arguments(tokens, values):
        left = _bare(_words([w for w in tokens if w.end <= values[0].start]))
        if left and left[0] in (_POSSESSION | _COPULA) - {"without"}:
            left = _bare(left[1:])
        elif left[:2] in {("consists", "of"), ("consist", "of")}:
            left = _bare(left[2:])
        if left and left[-1] in {"of", "is", "are", ":"}:
            left = left[:-1]
        right = _words([w for w in tokens if w.start >= values[-1].end])
        return left, right

    ask_left, ask_right = arguments(q.words, q.amounts)
    before, after = arguments(words, observed)
    if (
        not ask_left
        and (not possession or any(is_count_unit(b.unit) and not b.value.isdigit() for b in (*q.amounts, *observed)))
        or not (before == ask_left or _same(before, ask_left))
        or not (after == ask_right or _same(after, ask_right))
        or q.node.governed_by is not None
        or any(negative(w.value) for w in words if not any(b.start <= w.start < b.end for b in observed))
    ):
        return None
    return entails(q.amounts, observed)


def _same_nominal(observed, target):
    return bool(target and observed and nominal_form(target[-1], observed[-1]) and _same(observed, target))


def _subject(values, target, who, local, clear, *, words, owner):
    if target and different_subject(values, who, forms(target[-1])):
        return None
    if (
        values[: len(who)] == who
        and len(values) > len(who)
        and identity(" ".join(w.raw for w in words[: len(who)])) == identity(owner)
    ):
        return len(who), "named_subject"
    if not local:
        return None
    if clear and values[:2] == ("the", "same") and _same_nominal(values[2 : 2 + len(target)], target):
        return len(target) + 2, "speaker"
    if clear and values[0] in _SUBJECT and _same_nominal(values[1 : 1 + len(target)], target):
        return len(target) + 1, "speaker"
    if len(values) > 1 and (
        values[0] in {"i", "we"}
        or clear
        and (values[0] == "it" or values[0] in {"this", "these"} and values[1] in _TENSE)
    ):
        return 1, "speaker"
    return None


def _parts(words):
    start = 0
    for i, w in enumerate(words):
        if w.value in {"and", "but"}:
            if start < i:
                yield words[start:i]
            start = i + 1
    if start < len(words):
        yield words[start:]


def _instance(body, target):
    if not body or body[0] not in _COPULA:
        return None
    stated = _bare(body[1:])
    if not stated or any(negative(v) for v in stated):
        return None
    if _same_nominal(stated, target):
        return ()
    if len(stated) > len(target) and _same_nominal(stated[-len(target) :], target):
        return stated[: -len(target)]
    return None


def _compound(q, body):
    """A scalar qualifier is part of the noun. Lack of the whole class
    excludes each subtype. Another subtype need not exclude this one.
    """
    wanted = _words(q.words)
    if not (
        len(q.amounts) == 1
        and q.amounts[0].comparison == "eq"
        and len(wanted) >= 4
        and wanted[0].isdigit()
        and wanted[1] == "-"
        and all(t.isalpha() and t not in PREPOSITION for t in wanted[2:])
    ):
        return None
    stated = _words(body)
    if stated[:1] not in {("has",), ("have",)}:
        return None
    noun = _bare(stated[1:])
    if noun == wanted:
        return Status.SUPPORTED
    if noun[:1] == ("neither",) and noun.count("nor") == 1 and not set(noun) & (_UNSTABLE | PREPOSITION | _TENSE):
        alternatives = (noun[1 : noun.index("nor")], noun[noun.index("nor") + 1 :])
    elif noun[:1] == ("no",):
        alternatives = (noun[1:],)
    else:
        return None
    for alternative in alternatives:
        direct = alternative[1:] if alternative[:1] == ("any",) else _bare(alternative)
        if direct in {wanted, wanted[3:]}:
            return Status.CONTRADICTED
    return None


def _weekly(asked, text):
    """Exclusive recurrence on one weekday rules out other weekdays.
    A stated recurrence alone says nothing about the rest of the week.
    """
    from calendar import day_name

    if (
        len(asked) < 3
        or asked[-2] != "on"
        or not asked[-1].endswith("s")
        or len(asked) + 1 != len(text)
        or text.count("only") != 1
    ):
        return None
    if text[-1] == "only":
        text = text[:-1]
    elif text[-3:-1] == ("only", "on"):
        text = (*text[:-3], *text[-2:])
    else:
        return None
    recurring = {d.casefold() + "s" for d in day_name}
    if asked[-1] not in recurring or text[-1] not in recurring or not _same(asked[:-1], text[:-1]):
        return None
    return Status.SUPPORTED if asked[-1] == text[-1] else Status.CONTRADICTED


def _scope_test(q, body):
    """Test full complements. A counterexample refutes a universal.

    A restricted positive statement can challenge a blanket prohibition.
    Do not infer the corresponding general capability from a subtype.
    """
    if q.amounts:
        return _compound(q, body)
    if not q.wanted or len(body) < 3:
        return None
    asked = _words(q.words)
    if body[0].value == "also":
        body = body[1:]
    text = _words(body)
    if not forms(asked[q.wanted[0][0]]) & forms(text[0]) or text[0].endswith(("ed", "ing")):
        return None
    if (
        not q.node.negative
        and len(asked) >= 5
        and asked[-3:-1] == ("only", "to")
        and len(text) == len(asked) - 1
        and text[-2] == "to"
        and _same(asked[:-3], text[:-2])
        and q.words[-1].raw.istitle()
        and body[-1].raw.istitle()
        and text[-1] != asked[-1]
        and not any(negative(v) or v in _UNSTABLE for v in text)
    ):
        return Status.CONTRADICTED
    if not q.node.negative and not any(negative(w) for w in text):
        if weekly := _weekly(asked, text):
            return weekly
    if len(asked) >= 3 and asked[1] in {"all", "every", "each"} and not q.node.negative:
        if text[1:5] == ("some", "but", "not", "all") and _same(asked[2:], text[5:]):
            return Status.CONTRADICTED
        if (
            len(text) > len(asked) + 1
            and text[len(asked)] == "except"
            and _same(asked, text[: len(asked)])
            and _same(asked[2:], text[-len(asked) + 2 :])
        ):
            return Status.CONTRADICTED
    if (
        q.node.negative
        and len(q.wanted) == 2
        and len(text) == 4
        and text[1] == "only"
        and tags(text[2])[:1] == ["NN"]
        and _same(asked[-1:], text[-1:])
    ):
        return Status.SUPPORTED
    # The dative alternation binds both the exact named indirect
    # object and the complete direct object. No loose role reversal.
    if (
        not q.node.negative
        and len(asked) == 4
        and asked[-2] == "to"
        and len(text) == 3
        and q.words[-1].raw[:1].isupper()
        and q.words[-1].raw == body[1].raw
        and _same(asked[1:2], text[2:])
        and not any(negative(v) for v in text)
    ):
        return Status.SUPPORTED
    return None


def _agreement(source, observed, *, changes_number):
    """Preserve every argument. Only the finite verb may change number."""
    if len(source) != len(observed) or not source:
        return False
    verb = next((i for i, w in enumerate(source) if tags(w.value)[:1] != ["RB"]), None)
    if verb is None or verb == len(source) - 1:
        return False
    asked, actual = source[verb], observed[verb]
    if (
        any(a.raw != b.raw for i, (a, b) in enumerate(zip(source, observed, strict=True)) if i != verb)
        or not asked.raw.isalpha()
        or not actual.raw.isalpha()
        or asked.raw != asked.value
        or actual.raw != actual.value
        or asked.value in PREPOSITION | _ARTICLE | _SUBJECT
    ):
        return False
    # A change in number must be visible on the finite predicate.
    # Require positive POS evidence if inflection supplies no signal.
    if not changes_number:
        return asked.value == actual.value and bool(set(tags(asked.value)) & {"VBZ", "VBP", "VB", "MD"})
    return asked.value != actual.value and actual.value.endswith("s") and asked.value in forms(actual.value)


def _conjoined(spec, typed, target, words):
    """Align an entire subject-bound conjunction with the requested structure.

    A trailing conditional can qualify part or all of an assertion. Only
    accept the same grouping in the same order, without dropping modifiers.
    A matched rule proves the rule, never that its antecedent happened.
    """
    nodes = spec.nodes
    roles = nodes[spec.root].children
    if len(roles) < 3 or roles[0] != typed or spec.clarification:
        return
    head = 1 + len(target)
    values = _words(words)
    if (
        len(words) <= head
        or values[0] not in _SUBJECT
        or values[1 : head - 1] != target[:-1]
        or not nominal_form(target[-1], values[head - 1])
        or any(w.raw[:1].isupper() for w in words[1:head])
        or any(negative(t) or t in FUTURE | PAST | UNCERTAIN | {"or", "except", ";", ":", '"'} for t in values)
    ):
        return
    observed = list(_parts(words[head:]))
    if len(observed) != len(roles) - 1:
        return
    previous = nodes[typed].end
    proofs = []
    for pos, (n, body) in enumerate(zip(roles[1:], observed, strict=True)):
        term = nodes[n]
        gap = _words(tokenize(spec.instruction[previous : term.start]))
        if (
            term.source
            or term.negative
            or term.op not in {"atom", "if", "unless"}
            or term.governed_by is not None
            or not body
            or (pos and gap != ("and",))
            or (not pos and gap not in ((), ("that",), ("who",), ("which",)))
        ):
            return
        if pos and next((w.value for w in reversed(words) if w.end <= body[0].start), None) != "and":
            return
        if not _agreement(tokenize(term.text), body, changes_number=values[head - 1] != target[-1]):
            return
        conditional = term.op in {"if", "unless"}
        if conditional and (n != roles[-1] or not all(nodes[c].predicate for c in term.children)):
            return
        if not conditional and any(w.value in CONDITIONAL | {"when", "if", "unless"} for w in body):
            return
        reason = "conditional_assertion" if conditional else "argument_scope"
        start = body[0].start if pos else words[0].start
        proofs.append((n, Status.SUPPORTED, reason, start, body[-1].end, "speaker"))
        previous = term.end
    yield typed, Status.SUPPORTED, "instance", words[0].start, words[head - 1].end, "speaker"
    yield from proofs


def _read(spec, who, material, predicates, sentences):
    """Yield (atom, status, grounds, start, end, actor). No previous decision available."""
    from .assertions import restricted_header, heading_scope, restricted_tail
    from .coordination import parallel_claims

    owner = _words(tokenize(who))
    local = identity(material.subject) == identity(who)
    target = _words(tokenize(spec.target))
    if (
        not owner
        or not target
        or restricted_header(tokenize(material.label))
        or heading_scope(tokenize(material.heading))
        or any(w.value in _UNSTABLE or negative(w.value) for w in tokenize(material.heading + " " + material.label))
    ):
        return
    typed = next((i for i, q in predicates.items() if q.target and q.node.role == "mandatory"), None)
    if typed is None or (all(w.raw[:1].isupper() for w in predicates[typed].words) and target != owner):
        return
    eligible = {
        i: q
        for i, q in predicates.items()
        if not q.target
        and not q.qualifiers
        and q.node.governed_by is None
        and len(q.words) <= 128
        and q.parallel is None
    }
    # A genitive binds an embedded actor only when the objective
    # actually requested that actor. Never let the owner be the actor.
    sources = (spec.instruction, *spec.criteria)
    owned = {
        i: q
        for i, q in eligible.items()
        if not q.amounts and sources[q.node.source][: q.node.start].rstrip().casefold().endswith(" whose")
    }
    paired = {i: q for i, q in predicates.items() if q.parallel is not None}
    if not paired and local and len(sentences) == 1 and sentences[0] and len(sentences[0]) <= 128:
        yield from _conjoined(spec, typed, target, sentences[0])
    shorter = len(target) > 1 and _same(_words(tokenize(material.heading)), target)
    # Evidence about an unnamed actor can belong to another record
    # when the description itself mentions the linked entity elsewhere.
    listed = local and material.role == "description" and _same(_words(tokenize(material.heading)), target)
    from .joins import named_in_prose

    named = listed and named_in_prose(material.text, who)
    known = False
    clear = True
    for position, words in enumerate(sentences):
        values = _words(words)
        if (
            not values
            or len(values) > 128
            or restricted_tail(words)
            or set(values) & ((_UNSTABLE - {"except"}) | {"when", "or", ":", "“", "”", '"', "(", ")", "?"})
        ):
            known = clear = False
            continue
        if paired and local:
            # A preceding clause can introduce another referent. Resolve
            # a pronoun only at the start or after an exact type anchor.
            prior = _words(sentences[position - 1]) if position else ()
            bound = not position or (
                prior[: len(owner)] == owner
                and prior[len(owner) : len(owner) + 1] in {("is",), ("are",)}
                and _same_nominal(_bare(prior[len(owner) + 1 :]), target)
            )
            yield from parallel_claims(words, paired, typed, target, who, clear and bound)
        if any(v.endswith("n't") for v in values):
            known = clear = False
            continue
        anchor = _subject(values, target, owner, local, clear, words=words, owner=who)
        if (
            not anchor
            and shorter
            and local
            and clear
            and values[0] in _SUBJECT
            and _same_nominal(values[1:2], target[-1:])
            and len(values) > 2
        ):
            anchor = (2, "speaker")
        if anchor:
            head, actor = anchor
            for n, q in eligible.items():
                result = _scope_test(q, words[head:])
                if result is None and q.amounts and actor in {"named_subject", "speaker"}:
                    result = exclusive_event(q, words[head:], material.observed_at)
                if result is not None:
                    yield n, result, "argument_scope", words[0].start, words[-1].end, actor
        if "except" in values or "nor" in values:
            known = clear = False
            continue
        if not anchor:
            if local and clear and "same" in values:
                yield from _reported(target, eligible, words, material.text)
            if owned and len(words) > len(owner):
                name = " ".join(w.raw for w in words[: len(owner)]).replace("’", "'")
                if name == identity(who) + "'s":
                    for n, q in owned.items():
                        state = _simple(q, values[len(owner) :])
                        if state:
                            yield n, state, "genitive", words[0].start, words[-1].end, "named_subject"
            if local and (known and clear or values[0] == "no"):
                for n, q in eligible.items():
                    asked = _predicate(_words(q.words))
                    if q.amounts or not asked or asked[0] != "predicate":
                        continue
                    state = _voice(asked[1], values, owner)
                    if state:
                        yield n, state, "passive_voice", words[0].start, words[-1].end, "speaker"
            known = clear = False
            continue
        head, actor = anchor
        body = words[head:]
        start, end = words[0].start, words[-1].end
        modifier = _instance(values[head:], target)
        if listed and actor == "speaker" and head > 1:
            # A nominal can have the same surface form as a modal.
            # Do not parse a following bare auxiliary as possession.
            from .language import AUXILIARY

            if values[head-1] in AUXILIARY and body and body[0].value in {"have", "be", "do", "can"}:
                continue
            if body and body[0].value in {"has", "have"} and "been" in values[head+1:head+4]:
                continue
        explicit = (
            not named and not (listed and values[0] == "the" and len(sentences) > 1)
            and values[0] in _SUBJECT
            and head == 1 + len(target)
            and _same(values[1:head], target)
            and (
                not body
                or body[0].value in _TENSE
                or values[head : head + 2] in {("consists", "of"), ("consist", "of")}
                or any(
                    _simple(q, _words(body)) == Status.SUPPORTED
                    for q in eligible.values()
                    if not q.amounts and len(q.words) > 1 and not q.node.negative
                )
            )
        )
        if (not modifier and modifier is not None or explicit) and not predicates[typed].amounts:
            known = True
            yield typed, Status.SUPPORTED, "instance", start, end, actor
        if modifier and len(modifier) == 1 and values[head + 1 : head + 2] in {("a",), ("an",), ("the",)}:
            for n, q in eligible.items():
                if (
                    not q.amounts
                    and len(q.words) == 2
                    and q.words[0].value in _COPULA
                    and q.words[1].value == modifier[0]
                    and (tags(modifier[0])[:1] == ["JJ"] or modifier[0].endswith(("able", "ible")))
                ):
                    # An affirmative predicate applied to this exact type.
                    yield n, Status.SUPPORTED, "adjective", start, end, actor
        clear = True
        if not body or any(negative(v) for v in values[:head]):
            continue
        if local:
            for n, begin, finish in denials(eligible, values[0], body, target):
                yield (
                    n,
                    Status.CONTRADICTED,
                    "argument_scope",
                    begin if begin != body[0].start else start,
                    finish,
                    actor,
                )
        if body[0].value in _COPULA and actor in {"named_subject", "speaker"}:
            yield from _axes(eligible, body, material.text, start, end, actor)
        for pos, part in enumerate(_parts(body)):
            clause = _words(part)
            if pos and (
                not local
                or actor != "speaker"
                or any(negative(w.value) for w in body if w.end <= part[0].start)
                or _subject(clause, target, owner, local, clear, words=part, owner=who)
                or part[0].raw[:1].isupper()
                or not (
                    clause[0] in _TENSE | {"never", "not"}
                    or clause[0].endswith("s")
                    or set(tags(clause[0])) & {"VB", "VBZ", "VBP"}
                )
            ):
                clear = False
                break
            if clause[0] in {"our", "my", "their", "its", "this", "we", "they", "it"}:
                break
            if len({i for i, v in enumerate(clause) if negative(v)}) > 1:
                continue
            for n, q in eligible.items():
                if q.amounts:
                    if clause[:2] in {("consists", "of"), ("consist", "of")} and len(part) != len(body):
                        continue
                    if not pos and independent_count(q, body, material.text):
                        yield n, Status.CONTRADICTED, "bound_phrase", start, end, actor
                        continue
                    status = _compound(q, part) or _measurement(
                        q,
                        part,
                        material.text,
                        possession=(
                            clause[0] in {"has", "have"} or clause[:2] in {("consists", "of"), ("consist", "of")}
                        ),
                    )
                    reason = "bound_phrase"
                else:
                    status = _scope_test(q, part) or _simple(
                        q,
                        clause,
                        anchored=clause[0] in _POSSESSION
                        and (
                            q.words[0].value in _ARTICLE | {"no", "without"}
                            or q.node.kind == "property"
                            and not q.node.negative
                        ),
                    )
                    if status is None and len(part) == len(body) and local and direct_activity(q, eligible, clause):
                        status = Status.SUPPORTED
                    reason = "whole_predicate"
                if status in {Status.SUPPORTED, Status.CONTRADICTED}:
                    yield n, status, reason, start, end, actor


def _withdrawn(sentences):
    # A local correction applies to its grammatical antecedent. It cannot
    # erase unrelated assertions, a replacement, or another publisher.
    from .assertions import contested

    regions = []
    for index, words in enumerate(sentences):
        if not words:
            continue
        values = _words(words)
        linking = next((i for i, w in enumerate(values) if w in _COPULA | {"was", "were", "been"}), 0)
        if not linking or linking + 1 >= len(values):
            continue
        subject, predicate = values[:linking], values[linking + 1 :]
        if values[linking] == "been" and subject[-1] in {"has", "have", "had"}:
            subject = subject[:-1]
        if not subject:
            continue
        pointer = {"previous", "preceding", "following", "above", "below"}
        # An adjacent demonstrative that determines an unrelated noun is
        # not an anaphor to the previous assertion. Keep both facts intact.
        # Relative position alone does not identify a claim. Require a
        # bare referent or an explicit reference to text or measurements.
        kinds = {"assertion", "claim", "statement", "sentence", "fact", "numbers", "dimensions"}
        bare = len(subject) == 1 and subject[0] in {"this", "that", "these", "those", "it"}
        anchored = (
            subject[0] in {"the", "this", "that", "these", "those"}
            and (subject[0] != "the" or set(subject) & pointer)
            and len(set(subject[1:]) - pointer) == 1
            and (set(subject[1:]) - pointer) <= kinds
        )
        if not (bare or anchored):
            continue
        if (
            set(subject) & PREPOSITION
            or any(w.raw[:1].isupper() or negative(w.value) for w in words[1:linking])
            or any(t in CONDITIONAL or t in {"and", "but", "or", "?"} for t in predicate)
        ):
            continue
        denial = any(negative(t) for t in predicate)
        # Keep the whole predication. A withdrawal mentioned as a plan,
        # object, or comparison is not a withdrawal of this claim.
        contested_scope = bool(
            set(predicate[:-1]) - {"currently", "now", "not", "no", "longer", "only", "also", "still"}
        )
        if denial:
            if predicate[-1] not in {"true", "correct", "accurate"} or sum(negative(t) for t in predicate) != 1:
                continue
        elif not (contested(words[-1:]) or predicate[-1] == "estimates" and set(subject) & {"numbers", "dimensions"}):
            continue
        antecedent = index + (1 if set(subject) & {"following", "below"} else -1)
        if not 0 <= antecedent < len(sentences) or not sentences[antecedent]:
            continue
        lo, hi = sorted([index, antecedent])
        regions.append((sentences[lo][0].start, sentences[hi][-1].end, contested_scope))
    # A finding retains at most five edges per passage, including an
    # opposing pair and a possible parser error.
    if len(regions) > 2:
        raise ValueError("Too many unresolved revisions")
    return regions


def critique(original: Evaluator, entity: str, passages: tuple[Passage, ...], *, now: int) -> Reading:
    """Read all eligible sources in isolation. Missing proof is separate from disproof."""
    if type(now) is not int or now < 0:
        raise ValueError("Missing observation clock")
    materials = observations(passages)
    retired = _retired(materials, entity, now)
    predicates = questions(original)
    from itertools import chain

    edges = {i: [] for i in original.atoms}
    clauses = [i for i, n in enumerate(original.nodes) if n.op in {"if", "unless"}]
    edges.update({i: [] for i in clauses})
    for key, item in materials.items():
        if key in retired or item.obstacle(entity, now):
            continue
        try:
            sentences = list(_sentences(item.text, inquiry=original.inquiry is not None))
            corrections = _withdrawn(sentences)
            for a, b, uncertain in corrections:
                qualifier = Relation(
                    reference=key,
                    start=a,
                    end=b,
                    relation="qualification",
                    reason="objection" if uncertain else "retraction",
                )
                for matches in edges.values():
                    matches.append(qualifier)
                if not uncertain:
                    sentences = [() if words and a <= words[0].start < b else words for words in sentences]
            if original.inquiry is not None:
                from .inquiry import readings

                node = original.inquiry
                edges[node].extend(readings(original.nodes[node], entity, item, key, sentences))
                continue
            proofs = {}
            stream = chain(
                _read(original, entity, item, predicates, sentences),
                _rules(original, entity, item, predicates, sentences) if clauses else (),
            )
            for n, status, reason, start, end, attribution in stream:
                state = status.invert() if original.nodes[n].negative else status
                proofs.setdefault(
                    (n, state),
                    Relation(
                        reference=key,
                        start=start,
                        end=end,
                        relation=(
                            "qualification"
                            if state == Status.UNKNOWN
                            else "support"
                            if state == Status.SUPPORTED
                            else "opposition"
                        ),
                        reason=reason,
                        attribution=attribution,
                    ),
                )
            for (n, _), edge in proofs.items():
                edges[n].append(edge)
        except ValueError:
            # Missing context cannot erase a possible objection.
            qualifier = Relation(reference=key, start=0, end=len(item.text), relation="qualification", reason="context")
            for matches in edges.values():
                matches.append(qualifier)
    facts = tuple(_finding(materials, i, q.node, edges[i], q.independent) for i, q in predicates.items())
    facts += tuple(_finding(materials, i, original.nodes[i], edges[i], 1) for i in clauses if edges[i])
    second = decide(original, entity, materials, facts).model_copy(update={"method": "whole-assertion-1"})
    objections = []
    for finding in facts:
        if "context" in finding.reasons:
            objections.append(Objection(node=finding.node, kind="scope", sources=finding.ids("qualification")))
        if not (ids := finding.ids("opposition")):
            continue
        objections.append(
            Objection(
                node=finding.node,
                kind="disproof" if finding.status == Status.CONTRADICTED else "inconsistent",
                sources=ids,
            )
        )
    return Reading(initial=second, observations=tuple(materials), objections=tuple(objections))


def _split_rule(values):
    """Return (operator, predicate, condition), retaining the direction of 'only if'."""
    at = [i for i, v in enumerate(values) if v in {"if", "when", "unless"}]
    if len(at) != 1:
        return None
    n = at[0]
    order = "unless" if values[n] == "unless" else "if"
    if n == 0:
        if values.count(",") != 1:
            return None
        comma = values.index(",")
        body = values[comma + 1 :]
        if body[:1] == ("then",):
            body = body[1:]
        condition = values[1:comma]
    else:
        body = values[:n]
        condition = values[n + 1 :]
        if body[-1] == "only" and values[n] in {"if", "when"}:
            order = "only_if"
            body = body[:-1]
        if body[-1:] == (",",):
            body = body[:-1]
    if not body or not condition:
        return None
    return order, body, condition


def _rules(spec, entity, item, claims, sentences):
    from .assertions import restricted_header, heading_scope

    if (
        heading_scope(tokenize(item.heading))
        or restricted_header(tokenize(item.label))
        or any(w.value in _UNSTABLE or negative(w.value) for w in tokenize(item.heading))
    ):
        return
    local = identity(entity) == identity(item.subject)
    owner = _words(tokenize(entity))
    target = _words(tokenize(spec.target))
    if not owner or not target:
        return
    for i, node in enumerate(spec.nodes):
        if node.op not in {"if", "unless"} or any(c not in claims or claims[c].independent != 1 for c in node.children):
            continue
        asked = tokenize(node.text)
        requested = _split_rule(_words(asked))
        if not requested:
            continue
        operator, effect, trigger = requested
        if any(w in _UNSTABLE or negative(w) for w in effect):
            continue
        consequence = claims[node.children[int(operator != "only_if")]]
        if _words(consequence.words) != effect:
            continue
        clear = True
        for words in sentences:
            values = _words(words)
            actual = _split_rule(values)
            if not actual:
                # An unqualified universal denial also covers the requested
                # trigger. A single contrary occurrence might not.
                prior = _subject(values, target, owner, local, clear, words=words, owner=entity) if values else None
                clear = False
                if prior:
                    head, relation = prior
                    body = values[head:]
                    clear = bool(
                        body
                        and not set(body) & {"and", "but", "or", ",", "who", "which"}
                        and (
                            body[0] in _TENSE
                            or _instance(body, target) == ()
                            or any(
                                q.node.role == "mandatory"
                                and not q.target
                                and not q.amounts
                                and not q.node.negative
                                and _same(body, _words(q.words))
                                for q in claims.values()
                            )
                        )
                    )
                    if (
                        body
                        and operator != "only_if"
                        and body[0] in {"never", "cannot", "can't"}
                        and _simple(consequence, body, intransitive=True) == Status.CONTRADICTED
                    ):
                        yield i, Status.CONTRADICTED, "universal_denial", words[0].start, words[-1].end, relation
                continue
            kind, main, premise = actual
            # Case-folding for syntax must not collapse separately named
            # parties. Literal units and numbers in either part of a rule
            # must have the same types, values and operators.
            if not _same_literals(asked, words, item.text):
                clear = False
                continue
            offset = len(words) - len(main) if values[0] in {"if", "when", "unless"} else 0
            actor = _subject(main, target, owner, local, clear, words=words[offset:], owner=entity)
            clear = False
            if not actor:
                continue
            head, relation = actor
            body = main[head:]
            if not body or len(body) > 128:
                continue
            if body[-1] == "even" and any(negative(v) for v in body):
                body = body[:-1]
            status = _simple(consequence, body, intransitive=True)
            if status not in (Status.SUPPORTED, Status.CONTRADICTED):
                continue
            clear = True
            if (kind, premise) == (operator, trigger):
                # Denial of a consequence is not the inverse of denying
                # a necessary condition.
                if operator == "only_if" and status != Status.SUPPORTED:
                    continue
                yield i, status, "conditional_assertion", words[0].start, words[-1].end, relation
            elif status == Status.SUPPORTED and _incompatible(operator, trigger, kind, premise):
                yield i, Status.CONTRADICTED, "incompatible_rule", words[0].start, words[-1].end, relation


def _same_literals(asked, actual, document):
    raw = {t.raw for t in actual}
    if any(t.raw not in raw and any(c.isupper() for c in t.raw[1:]) for t in asked):
        return False
    a = bounds(" ".join(t.raw for t in asked))
    b = bounds(document[actual[0].start : actual[-1].end])

    # A preposed condition reverses the surface order. Full phrase
    # alignment independently checks which role contains each quantity.
    def values(parsed):
        return sorted((q.value, q.comparison, q.unit) for q in parsed)

    return values(a) == values(b)


def _incompatible(left, trigger, right, premise):
    """Does one assertion require a condition the other explicitly bypasses?"""
    if (left == "only_if") == (right == "only_if"):
        return False
    if right == "only_if":
        return _incompatible(right, premise, left, trigger)
    if right == "unless":
        return premise == trigger
    if right != "if" or any(negative(w) for w in trigger):
        return False
    clean = [word for word in premise if not negative(word) and word not in {"does", "do"}]
    return sum(negative(w) for w in premise) == 1 and _same(trigger, tuple(clean))


def _axes(questions, body, text, start, end, actor):
    """A copula may govern coordinated measured adjectives.

    Keep every complete measure attached to its own dimension. A second
    owner, qualifier or incomplete comparison breaks ellipsis for the group.
    """
    from .quantities import scalar_unit

    if len(body) < 3 or body[-1].value in {"and", "but"}:
        return
    axes = []
    for part in _parts(body[1:]):
        values = bounds(text[part[0].start : part[-1].end], part[0].start)
        if (
            len(values) != 1
            or not scalar_unit(values[0].unit)
            or values[0].start != part[0].start
            or len(part) < 2
            or part[-2].end != values[0].end
            or not part[-1].value.isalpha()
        ):
            return
        axes.append((part[-1].value, values))
    for n, q in questions.items():
        if len(q.amounts) != 1 or not scalar_unit(q.amounts[0].unit):
            continue
        measure = q.amounts[0]
        left = _words([word for word in q.words if word.end <= measure.start])
        right = _words([word for word in q.words if word.start >= measure.end])
        if left and (len(left) != 1 or left[0] not in _COPULA) or len(right) != 1:
            continue
        for adjective, observed in axes:
            if adjective != right[0]:
                continue
            status = q.compare(observed)
            if status in {Status.SUPPORTED, Status.CONTRADICTED}:
                yield n, status, "bound_phrase", start, end, actor


def _reported(target, questions, words, text):
    """An attributed report can invalidate certainty without proving an alternative.

    Require a reference back to the same nominal, a finite assertion and
    an incompatible count of the exact required noun. Never infer a positive
    from this indirect construction or read a second subject's figures into it.
    """
    values = _words(words)
    i = values.index("same")
    if i < 2 or values[i - 1] != "the" or values[i - 2] not in PREPOSITION:
        return
    for head in (target, target[-1:]):
        stop = i + 1 + len(head)
        if (
            stop + 2 >= len(values)
            or not _same_nominal(values[i + 1 : stop], head)
            or not (values[stop].endswith("s") or set(tags(values[stop])) & {"VBZ", "VBP"})
        ):
            continue
        amounts = bounds(text[words[stop + 1].start : words[-1].end], words[stop + 1].start)
        if (
            len(amounts) != 1
            or not is_count_unit(amounts[0].unit)
            or amounts[0].start != words[stop + 1].start
            or amounts[0].end != words[-1].end
        ):
            continue
        for n, q in questions.items():
            if not q.wanted and q.amounts and q.compare(amounts) == Status.CONTRADICTED:
                yield n, Status.UNKNOWN, "objection", words[0].start, words[-1].end, "unbound"
        return
