"""Conservative scope of referring expressions within a single observation."""

from .language import DETERMINER, tags
from .predicates import PREPOSITION, forms, finite, negative


def inflected_predicate(tail):
    """A third-person verb can share its spelling with a plural noun.

    Require an inflection and an overt complement after a singular
    subject. A noun followed by another predicate is still ambiguous.
    """
    if len(tail) < 3 or not tail[0].endswith("s") or tail[0] in {"is", "does", "was"}:
        return False
    if not ("VBZ" in tags(tail[0]) or any("VB" in tags(t) for t in forms(tail[0]))):
        return False
    return tail[1] in DETERMINER or tail[1] in PREPOSITION and tail[2] in DETERMINER and len(tail) >= 4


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


def instance(prefix, after, entity, requested):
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
            return all(
                w in {"a", "an", "the", "not", "never"} or tags(w) == ["JJ"] or forms(w) & requested for w in tail[1:]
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
