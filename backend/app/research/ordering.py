"""Evidence coverage for an explicitly named ordering request."""

from dataclasses import dataclass
import re

from .requirements import factual_text, terms


_RANK = re.compile(r"^(?:please )?(?:rank|order|prioriti[sz]e) (.+?)(?: (?:by|on|for|according to|based on) (.+))?$")
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_POSITION = re.compile(
    r"\b(?:rank(?:s|ed)?|plac(?:es?|ed)|comes?|is)\s+(?:in |at |number )?(?:#)?"
    r"(?P<order>" + "|".join(_ORDINALS) + r"|ahead|behind|[1-9]\d?(?:st|nd|rd|th)?)\b", re.I)


@dataclass(frozen=True)
class Order:
    subjects: tuple[frozenset, ...]
    basis: frozenset


def order_request(objective):
    match = _RANK.fullmatch(factual_text(objective).strip(" .!?"))
    if not match:
        return None
    names = re.split(r", *(?:and )?| (?:and|versus|vs\.?) ", match[1])
    if len(names) < 2:
        return None  # Open recommendation, with no named list.
    if len(names) > len(_ORDINALS):
        return Order((), frozenset())
    basis = re.sub(r"^(?:fit|suitability|usefulness|performance|ability) (?:for|to|in) ", "", match[2] or "")
    return Order(tuple(terms(name) for name in names), terms(basis))


def _position(text):
    if not (match := _POSITION.search(text)):
        return None
    order = match["order"].casefold()
    if value := re.match(r"\d+", order):
        return int(value[0])
    return _ORDINALS.index(order) + 1 if order in _ORDINALS else order


def _supported(subject, basis, position, citations, evidence):
    for key, _, passages in citations:
        row = evidence[key]
        heading = (terms(row.get("heading") or "") if row.get("extraction_method") == "rendered_dom"
                   else frozenset())
        for part in passages:
            if not (subject <= part.words or heading == subject):
                continue
            if not basis <= part.words or not part.words - subject:
                continue
            stated = _position(part.text)
            if not part.tentative and not part.negative and (stated is None or stated == position):
                return True
    return False


def ordered(request, pairs, evidence):
    """Each requested option needs selected evidence and an unambiguous position."""
    subjects, basis = request.subjects, request.basis
    if not subjects or not all(subjects) or len(set(subjects)) != len(subjects):
        return False
    ranks = {}
    for proposals, citations in pairs:
        for proposal in proposals:
            rank = _position(proposal.text)
            if not rank or proposal.negative or proposal.tentative or not basis <= proposal.words:
                continue
            named = [s for s in subjects if s <= proposal.words]
            if len(named) != 1:
                continue
            subject = named[0]
            if not _supported(subject, basis, rank, citations, evidence):
                continue
            if rank in {"ahead", "behind"}:
                # A two-option comparative can imply the other rank, but
                # never the other option's existence or supporting evidence.
                if len(subjects) != 2:
                    continue
                other = next(item for item in subjects if item != subject)
                if not _supported(other, frozenset(), None, citations, evidence):
                    continue
                rank = 1 if rank == "ahead" else 2
                if ranks.setdefault(other, 3 - rank) != 3 - rank:
                    return False
            if ranks.setdefault(subject, rank) != rank:
                return False
    return set(ranks.values()) == set(range(1, len(subjects) + 1))
