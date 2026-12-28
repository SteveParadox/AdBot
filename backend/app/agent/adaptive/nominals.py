"""Conservative scope of referring expressions within a single observation."""

from .language import DETERMINER, tags
from .predicates import PREPOSITION, forms, finite, negative


def competing_predicate(tail):
    """A later verb permits a plural head or an embedded relative clause."""
    for i in range(3, len(tail)):
        w, previous = tail[i], tail[i - 1]
        if w in PREPOSITION or w in DETERMINER or previous in PREPOSITION | DETERMINER | {"each", "its", "this"}:
            continue
        if finite(w) or (
            i >= 4
            and tags(w)[:1] in (["VB"], ["VBP"])
            and ("NNS" in tags(tail[0]) or "NN" not in tags(w) or i + 1 < len(tail))
        ):
            return True
        if i + 1 == len(tail):
            continue
        if (
            w.endswith("s")
            and tail[i + 1] not in PREPOSITION
            and (not tags(w) and tags(previous) != ["JJ"] or "VBZ" in tags(w))
        ) or (tail[i + 1] not in PREPOSITION and ("VBP" in tags(w) or "VBD" in tags(w))):
            return True
    return False


def inflected_predicate(tail):
    """A third-person verb can share its spelling with a plural noun.

    Require an inflection and an overt complement after a singular
    subject. A noun followed by another predicate is still ambiguous.
    """
    if len(tail) < 3 or not tail[0].endswith("s") or tail[0] in {"is", "does", "was"}:
        return False
    if not ("VBZ" in tags(tail[0]) or any("VB" in tags(t) for t in forms(tail[0]))):
        return False
    if competing_predicate(tail):
        return False
    if tail[1] in DETERMINER:
        return True
    # A preposition after an apparent plural can attach to the noun.
    # A separate finite predicate would then have the whole phrase as subject.
    return (
        len(tail) >= 4
        and tail[1] in PREPOSITION - {"of", "for", "as"}
        and tail[2] in DETERMINER
        and not any(w in {"are", "were", "have"} for w in tail[3:])
    )


def nominal_form(requested, observed):
    """Only identity or a difference in number can establish the noun head."""
    if requested == observed:
        return True
    return any(
        plural.isalpha()
        and singular.isalpha()
        and (plural.endswith("s") or "NNS" in tags(plural))
        and singular in forms(plural)
        for plural, singular in ((requested, observed), (observed, requested))
    )


def participle_modifier(tail):
    """An -ing form can modify a later head instead of predicating the first.

    Require an explicit complement boundary for a non-finite modifier.
    Without one a two-noun compound remains a live alternative.
    """
    return len(tail) >= 3 and "VBG" in tags(tail[0]) and tail[1] in DETERMINER | {"this", "these", "their", "its"}


def predication(question, span):
    """A requested adjective can be predicated of an explicit instance.

    Require both words and their roles in one assertion. We neither
    substitute an approximate adjective nor infer properties from modifiers
    outside the subject. A complement or disjunction needs more analysis.
    """
    if (
        not question.target
        or question.node.negative
        or question.amounts
        or question.qualifiers
        or len(question.wanted) != 2
        or len(question.words) != 2
        or "JJ" not in tags(question.words[0].value)
    ):
        return None
    values = span.values
    if (
        len(values) not in {4, 5}
        or values[0] not in ("this", "these")
        or values[2].removesuffix("n't") not in ("is", "are")
        or not nominal_form(question.words[1].value, values[1])
        or not forms(values[-1]) & question.wanted[0][1]
        or negative(values[1])
        or negative(values[-1])
    ):
        return None
    denial = values[2].endswith("n't")
    if len(values) == 5:
        if values[3] != "not" or denial:
            return None
        denial = True
    return ("opposition" if denial else "support", "predication")


def subject_prefix(values, head, target):
    """Separate an exact complete nominal from other intervening predicates."""
    if not target or head < len(target):
        return values[:head]
    start = head - len(target)
    if all(not negative(v) and forms(v) & t for v, t in zip(values[start:head], target)):
        return values[:start]
    return values[:head]


def instance(prefix, after, entity, requested, head):
    """A noun as a direct object does not make a speaker an instance."""
    if not prefix:
        # Bare plural followed by a finite verb generally states a class
        # generalization, not a fact about this member.
        return not after or not finite(after[0]) and after[0] not in {"can", "could", "might", "may"}
    if prefix[: len(entity)] == entity:
        tail = prefix[len(entity) :]
        if not tail:
            return False
        if tail[0].removesuffix("n't") in {"is", "are"}:
            if tail[1:3] == ("no", "longer") and (len(tail) == 3 or len(tail) == 4 and tail[3] in DETERMINER):
                return not after
            if len(tail) == 3 and tail[1] in {"currently", "now", "still"} and tail[2] in {"a", "an", "the"}:
                return not after
            from .annotations import ambiguity

            return all(
                w in {"a", "an", "the", "not", "never"}
                or forms(w) & requested
                or tags(w) == ["JJ"]
                and not ambiguity(w) & 2
                and not ambiguity(head) & 1
                for w in tail[1:]
            )
        return False
    if prefix[-2:] in (("by", "this"), ("by", "these"), ("by", "our")):
        return (
            len(prefix) > 3
            and (prefix[-3].endswith("ed") or "VBN" in tags(prefix[-3]))
            and prefix[-4] in {"is", "are", "been"}
        )
    if prefix[0] in {"this", "these", "it", "we", "i"} and len(prefix) > 1:
        if prefix[1].removesuffix("n't") not in {"is", "are", "am"}:
            return False
        prefix = prefix[2:]
    return set(prefix) <= {"this", "these", "a", "an", "the", "our", "not", "never", "no", "neither", "non"}


def different_subject(values, entity, target):
    """A determiner or entity prefix is not the head of a longer noun phrase."""
    if not values:
        return False
    if values[0] in {"another", "other", "their", "his", "her"}:
        return True
    if entity and values[: len(entity)] == entity:
        pos = len(entity)
    elif values[0] in DETERMINER | {"this", "our"}:
        if set(values[1:3]) & {"another", "other"}:
            return True
        pos = next((i + 1 for i in range(1, min(4, len(values))) if forms(values[i]) & target), None)
        if pos is None:
            return False
    else:
        return False
    if pos + 1 >= len(values):
        return False
    noun = tags(values[pos])
    # A plural noun followed by another unambiguously plural noun cannot
    # serve as the subject of a third-person singular verb. Consider the
    # inflected verbal reading of the first token when its lemma allows it.
    if (
        noun[:1] == ["NNS"]
        and any("VB" in tags(t) for t in forms(values[pos]))
        and tags(values[pos + 1]) == ["NNS"]
        and (pos + 2 == len(values) or tags(values[pos + 2])[:1] == ["IN"])
    ):
        return False
    return bool(
        noun
        and noun[0] in {"NN", "NNP", "NNS"}
        and not any(n.startswith("VB") for n in noun)
        and (finite(values[pos + 1]) or values[pos + 1].endswith(("n't", "s")))
    )


def contextual_actor(values, entity, target):
    """May a new competing referent have taken over a description?"""
    if different_subject(values, entity, target):
        return False
    if values[: len(entity)] == entity or values[0] in {"we", "i", "it"}:
        return True
    if values[0] in DETERMINER | {"this", "our"} and any(forms(w) & target for w in values[1:4]):
        return True
    if len(values) > 1 and (finite(values[1]) or "is" in values or "are" in values):
        return False
    return None


def _adjunct(values, *, prenominal=False):
    """One fully contained adjunct without another claim or attachment."""
    return (
        not values
        or len(values) >= 3
        and (values[0] in {"with", "beside", "near"} or prenominal and values[0] == "for")
        and values[1] in {"a", "an", "the"}
        and all(v.isalpha() and not finite(v) and v not in PREPOSITION for v in values[2:])
    )


def _finite_tail(tail, delimited):
    if not tail or tail[0] != "has" and not inflected_predicate(tail):
        return False
    if delimited and tail[1:2] == ("with",):
        tail = tail[1:]
    return bool(
        len(tail) >= 3
        and (tail[1] in {"a", "an", "the"} or delimited and "CD" in tags(tail[1]))
        and not any(finite(word) or word in PREPOSITION for word in tail[2:])
        and not competing_predicate(tail)
    )


def _named_predicate(tail):
    """One overt present predicate and its complete direct object."""
    from .annotations import possible

    if (
        not 3 <= len(tail) <= 6
        or tail[1] not in {"a", "an", "the"}
        or any(finite(w) or w in PREPOSITION | DETERMINER or negative(w) for w in tail[2:])
    ):
        return False
    verb = tail[0]
    return (
        verb == "has"
        or inflected_predicate(tail)
        or verb.endswith("s")
        and verb not in {"is", "does"}
        and any("V" in possible(x) for x in forms(verb) - {verb})
        and not competing_predicate(tail)
    )


def _copular_type(values, start, width, same):
    from .annotations import ambiguity, attributive_noun

    if values[start : start + 2] not in {("is", "the"), ("is", "a"), ("is", "an")}:
        return False
    offset = start + 2
    # An adjacent modifier cannot displace the required head. Restrict
    # the reading to an explicitly named subject and a literal complement.
    unique = values[start : start + 3] == ("is", "the", "only")
    if not same(offset):
        if offset >= len(values) or not (unique or attributive_noun(values[offset])):
            return False
        offset += 1
        if not same(offset):
            return False
        # The same modifier can describe a composition or make a
        # different object a representation of the requested one.
        # Preserve that doubt when physical origin is unresolved.
        if not unique and ambiguity(values[offset + width - 1]) & 1:
            return False
    suffix = values[offset + width :]
    if not suffix:
        return True
    return suffix[0] == "with" and _adjunct(suffix)


def continuation(text):
    """One anaphoric elaboration with an overt nominal object.

    A new classification, qualification, actor or uncertain attachment
    still prevents combining an apposition with additional sentences.
    """
    from .annotations import nominal_note, possible
    from .language import tokenize

    words = tokenize(text)
    if words and words[-1].value == ".":
        words.pop()
    v = [word.value for word in words]
    if len(v) < 4:
        return False
    i = 1 if v[0] == "it" else 2 if v[0] == "its" and "P" in possible(v[1]) else 0
    return bool(
        i
        and v[i] == "has"
        and v[i + 1] in {"a", "an"}
        and len(v) - i <= 5
        and "C" in possible(v[-1])
        and (
            nominal_note(words[i + 2 :], incidental=True)
            or len(v) - i == 4
            and tags(v[-2])[:1] == ["JJ"]
            and "P" in possible(v[-1])
            and nominal_note(words[i + 2 :])
        )
    )


def named_instance(words, owner_words, category):
    """Resolve a named referent in either order before comma segmentation.

    Require exact spelling of the independently observed name, a bounded
    noun phrase and a single overt predicate. A list, a possessive and a
    relative clause with an unfilled argument cannot supply the binding.
    Callers must still validate passage provenance, scope and denial.
    """
    if not owner_words or not category or not all(w[:1].isupper() for w in owner_words):
        return False
    if not all(w.isalpha() or w == "," or w in category for w in (x.value for x in words)):
        return False
    raw = tuple(w.raw for w in words)
    v = tuple(w.value for w in words)
    if {"and", "or", "but", "as", "that", "which", "who", "if"} & set(v):
        return False
    size = len(owner_words)
    width = len(category)
    commas = [i for i, w in enumerate(v) if w == ","]

    def same(at):
        return at + width <= len(v) and all(nominal_form(a, b) for a, b in zip(category, v[at : at + width]))

    if not commas and raw[:size] == owner_words:
        from .language import AUXILIARY

        offset = size + 2
        if not same(offset) or v[offset + width - 1] in AUXILIARY:
            return _copular_type(v, size, width, same)
    if "only" in v:
        return False
    # The definite title may itself be the modifier immediately
    # preceding the complete class. Preserve its position and case.
    if not commas and v[0] in {"this", "our", "the"} and raw[1 : size + 1] == owner_words:
        return same(size + 1) and _named_predicate(v[1 + size + width :])
    if raw[:size] == owner_words and len(commas) == 2 and commas[0] == size:
        left, right = commas
        if v[left + 1] not in {"a", "an", "the", "our"} or not same(left + 2):
            return False
        end = left + 2 + width
        return end <= right and _adjunct(v[end:right]) and _finite_tail(v[right + 1 :], True)
    if len(commas) == 1:
        # An appositive may identify the object of a complete assertion.
        # Require an explicit finite clause before the name, not an
        # isolated title, subordinate, hypothetical or quoted fragment.
        split = commas[0]
        # An initial appositive has the same referent as an explicit
        # subject. A following bare or incomplete predicate cannot bind.
        if v[0] in {"a", "an"} and same(1) and split >= 1 + width and raw[split + 1 : split + 1 + size] == owner_words:
            adjunct = v[1 + width : split]
            return _adjunct(adjunct, prenominal=True) and _named_predicate(v[split + 1 + size :])
        start = split - size
        return (
            3 <= start <= 5
            and raw[start:split] == owner_words
            and v[0] in {"the", "a", "an", "our", "this"}
            and all(t.isalpha() and t not in PREPOSITION and not finite(t) for t in v[1 : start - 1])
            and "VBZ" in tags(v[start - 1])
            and v[start - 1] not in {"is", "does"}
            and v[split + 1 : split + 2] in (("a",), ("an",), ("the",))
            and same(split + 2)
            and _adjunct(v[split + 2 + width :])
        )
    if v[0] not in {"this", "our", "the"} or not same(1):
        return False
    left = 1 + width
    if not commas and raw[-size:] == owner_words and len(v) > left + size and v[-size - 1] == "is":
        return _adjunct(v[left : -size - 1])
    if commas and commas != [left, left + size + 1]:
        return False
    at = left + bool(commas)
    if raw[at : at + size] != owner_words:
        return False
    return _finite_tail(v[at + size + bool(commas) :], bool(commas))
