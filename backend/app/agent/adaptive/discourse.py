"""Scope of a direct identity claim, independent of sentence order.

A definite subject and its name have to agree with the observed title.
A neighboring assertion can defeat the binding. It never contributes
a positive witness for a different assertion.
"""

from .annotations import Frame, ambiguity, argument, nominal_note, possible, valency
from .language import tags, tokenize
from .nominals import continuation, nominal_form
from .predicates import forms


def _property(words, *, strict, embedded=False):
    """A small physical phrase with at most one contained attachment."""
    from .quantities import cardinal

    if not words:
        return False
    count = cardinal(words[0].value)
    if len(words) > 1 and (count or words[0].value == "single"):
        words = words[1:]
    if not embedded:
        for i in range(1, min(len(words) - 2, 4)):
            if words[i].value in {"of", "on", "in"} and words[i + 1].value in {"the", "its", "a", "an"}:
                return _property(words[:i], strict=True, embedded=True) and _property(
                    words[i + 2 :], strict=True, embedded=True
                )
    if not 1 <= len(words) <= 3:
        return False
    term = words[-1].value
    heads = forms(term) if term.endswith("s") else (term,)
    return (
        any(
            "C" in possible(head)
            and (not strict or "P" in possible(head) or not ambiguity(head) & 1)
            and not ambiguity(head) & 2
            for head in heads
        )
        and not any(ambiguity(w.value) & 2 for w in words[:-1])
        and (
            nominal_note(words)
            or count is not None
            and count > 1
            and term.endswith("s")
            and any(
                lemma != term and "P" in possible(lemma) and nominal_note([*words[:-1], *tokenize(lemma)])
                for lemma in heads
            )
        )
    )


def _separate_scale(text, words, scales):
    """Only a different constituent, property and dimension can be ignored."""
    from .quantities import bounds, interval, scalar_unit

    if not scales or len(words) != 8 or words[0].value not in {"the", "a", "an", "its"}:
        return False
    v = [w.value for w in words]
    if v[2:4] != ["has", "a"] or v[5] != "of" or not v[6].isdecimal():
        return False
    if not _property(words[1:2], strict=False) or not nominal_note(words[4:5]):
        return False
    actual = bounds(text)
    if len(actual) != 1 or actual[0].unit.casefold() != v[-1]:
        return False
    if scalar_unit(actual[0].unit):
        return interval(actual[0])[0] not in scales
    # A bare ounce can be ambiguous. It cannot be converted into
    # evidence. Preserve both possible dimensions as objections.
    return actual[0].unit in {"oz", "ounce", "ounces"} and not {"mass", "volume"}.intersection(scales)


def _transitive(words):
    """Both endpoints of a separate relation need their own nominal scope."""
    from .joins import _IDENTITY, _PROVENANCE

    if len(words) < 5 or words[0].value not in {"the", "a", "an", "its"}:
        return False
    v = [w.value for w in words]
    if len(v) == 5 and v[3] == "that" and v[2].endswith("s"):
        # A demonstrative points back to a proposition. Corroborative
        # phrasing cannot itself count as a second source or a fact.
        frame = valency(v[2])
        return bool(
            frame & Frame.PROPOSITION
            and frame & Frame.DECLARATIVE
            and not frame & (Frame.OPPOSITION | Frame.STATIVE)
            and nominal_note(words[1:2])
            and nominal_note(words[4:])
            and "N" in possible(v[4])
            and "C" not in possible(v[4])
        )
    if not set(v).isdisjoint(_IDENTITY | _PROVENANCE):
        return False
    if not argument(v[1]) & Frame.OBJECT:
        return False
    if v[3] not in {"a", "an", "the"} or not 5 <= len(words) <= 6:
        return False
    if not _property(words[1:2], strict=False) or not nominal_note(words[4:]):
        return False
    # For non-copular relations require a concrete direct object and
    # a transitive physical reading. A report about a claim can retract it.
    if v[2] != "has":
        return bool(
            v[2].endswith("s")
            and "VBZ" in tags(v[2])
            and valency(v[2]) & Frame.CONTACT
            and argument(v[-1]) & Frame.OBJECT
            and "P" in possible(v[-1])
            and _property(words[4:], strict=True)
        )
    if len(v) != 6 or "JJ" not in tags(v[4]) or "A" not in possible(v[4]):
        return False
    return bool(
        "C" in possible(v[5])
        and argument(v[5]) & (Frame.OBJECT | Frame.ATTRIBUTE)
        and not argument(v[5]) & Frame.INFORMATION
        and "A" not in possible(v[5])
        and ("P" in possible(v[5]) or "P" in possible(v[1]))
    )


def neighboring(text, protected, *, owner=(), category=(), scales=()):
    """At most one scoped elaboration. Never override a material term."""
    if not text.strip():
        return True
    from .assertions import heading_scope

    words = tokenize(text)
    if words and words[-1].value == ".":
        words.pop()
    if 3 <= len(words) <= 14 and not heading_scope(words):
        from .joins import source_reference

        if source_reference([w.value for w in words], owner, category):
            return True
        if not any(forms(w.value) & protected for w in words):
            if _separate_scale(text, words, scales) or _transitive(words):
                return True
    if len(words) == 4 and [w.value for w in words[:3]] == ["it", "does", "not"]:
        frame = valency(words[3].value)
        return bool(
            frame & Frame.EVENT
            and not frame & Frame.STATE
            and "VB" in tags(words[3].value)
            and not (forms(words[3].value) & protected)
        )
    if (
        not 3 <= len(words) <= 14
        or heading_scope(words)
        or any(not w.value.isalpha() or forms(w.value) & protected for w in words)
    ):
        return False
    if continuation(text) and not any("A" in possible(w.value) and ambiguity(w.value) & 2 for w in words[1:]):
        return True
    v = [w.value for w in words]
    if v[0] not in {"the", "its", "a", "an"}:
        return False
    for i in range(2, min(9, len(v) - 1)):
        verb = v[i]
        rest = v[i + 1 :]
        if not _property(words[1:i], strict=True):
            continue
        if verb == "is" and (len(rest) == 1 or len(rest) == 2 and "RB" in tags(rest[0])):
            predicate = rest[-1]
            # A separate gradable property has comparative and superlative
            # uses in the reference corpus. A nominal or participial
            # complement may itself change the classification.
            return "A" in possible(predicate) and (
                not ambiguity(predicate) & 2
                or "JJR" in tags(predicate + "er")
                and "JJS" in tags(predicate + "est")
                or "JJS" in tags(predicate + predicate[-1] + "est")
                and "JJ" in tags(predicate)
            )
        if verb == "has" and len(rest) >= 2:
            if rest[0] in {"a", "an"}:
                return _property(words[i + 2 :], strict=True)
            if rest[-1].endswith("s"):
                return _property(words[i + 1 :], strict=True)
        # Only a locative complement with an independently grounded
        # noun. A transitive predicate can retract a previous claim.
        if (
            len(rest) >= 3
            and (verb == "are" or "VBZ" in tags(verb))
            and rest[0] in {"on", "in", "inside", "under"}
            and rest[1] in {"a", "an", "the", "its"}
        ):
            return _property(words[i + 3 :], strict=False)
    return False


def open_assignment(values, owner, category):
    """Return None for other constructions, True if scope is unresolved."""
    if not owner or values[: len(owner)] != owner or values[len(owner) : len(owner) + 1] != ("is",):
        return None
    tail = values[len(owner) + 1 :]
    if tail and tail[0] in {"currently", "now", "still"}:
        tail = tail[1:]
    if tail and tail[0] in {"a", "an", "the"}:
        tail = tail[1:]
    n = len(category)
    if not category or len(tail) < n or not all(nominal_form(a, b) for a, b in zip(category, tail)):
        return None
    post = tail[n:]
    if "only" in post or {"in", "within", "as", "by"}.intersection(post[1:]):
        return True
    if post[:1] not in {("in",), ("within",), ("as",), ("by",)}:
        return False
    # A direct membership statement restricted to the current set
    # can survive an independently verified literal class assertion.
    # A story, representation or unbound location cannot.
    return not (len(post) == 3 and post[0] in {"in", "within"} and post[1] == "this" and not ambiguity(post[2]) & 6)


def naming(words, owner, category):
    """A present passive naming relation with one exact proper complement."""
    if not category or not owner or len(words) != 3 + len(category) + len(owner):
        return False
    if not all(w[:1].isupper() for w in owner):
        return False
    values = tuple(w.value for w in words)
    split = len(category) + 1
    return (
        values[0] in {"the", "this", "our"}
        and all(nominal_form(a, b) for a, b in zip(category, values[1:split], strict=True))
        and values[split] == "is"
        and (values[split + 1] == "called" or "name" in forms(values[split + 1]) and values[split + 1].endswith("ed"))
        and tuple(w.raw for w in words[split + 2 :]) == owner
    )
