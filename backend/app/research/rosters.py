"""Bind a question about every member of a literal, finite source list."""
from dataclasses import replace
import re

from .requirements import normalized, ordered_subject, terms

_INCOMPLETE = re.compile(
    r"\b(?:or|others?|and more|etc|including|includes?|examples?|unknown|additional|some|unspecified|partial|"
    r"unlisted|excluding|except|only|among|possibly|plus|remaining|more)\b"
)


def quantified(facet):
    actor = facet.subject_order
    return (len(actor) >= 3 and actor[0] in {"each", "every", "all"}
            and actor[1] in {"listed", "named", "specified", "provided"})


def _matches(label, requested):
    # Preserve modifiers, word order and category. Only the final noun
    # can differ by a regular singular/plural inflection.
    if not label or label[:-1] != requested[:-1]:
        return False
    singular = requested[-1]
    endings = {singular, singular + "s", singular + "es"}
    if singular.endswith("y"):
        endings.add(singular[:-1] + "ies")
    return label[-1] in endings


def expand(facet, excerpts, limit):
    """Return concrete property questions, an empty tuple on uncertainty, None over budget.

    The roster itself must be stated by an observed source. Neither the
    proposed answer nor the number of distinct prices defines its members.
    """
    if not quantified(facet):
        return (facet,)
    expected = facet.subject_order[1:]
    roster = None
    for parts in excerpts:
        for part in parts:
            label, sep, value = part.text.partition(":")
            if not sep or len(label) > 120 or not _matches(ordered_subject(label), expected):
                continue
            if part.negative or part.tentative or len(value) > 1600:
                return ()
            value = normalized(value).removesuffix(".")
            if _INCOMPLETE.search(value):
                return ()
            names = re.split(r",\s*(?:and )?| and |;\s*", value, maxsplit=limit)
            if len(names) > limit:
                return None
            if any(not re.fullmatch(r"[^\W_][\w '\-’]{0,79}", name) or not terms(name) for name in names):
                return ()
            current = frozenset(ordered_subject(name) for name in names)
            if len(current) != len(names) or roster is not None and current != roster:
                return ()
            roster = current
    return tuple(replace(facet, subject=terms(" ".join(name)), subject_order=name)
                 for name in sorted(roster or ()))
