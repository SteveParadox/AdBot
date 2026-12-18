"""Scope a caveat without rewriting a catalog description.

The broad conflict detector compares the first clause with all later prose.
Repeated words and a denial can belong to three distinct assertions. A
detached qualification can trigger a review of the *entire* description.
Nothing in this module establishes that a request has been satisfied.
"""
import re

from . import membership_signals as signals
from .evidence_roles import has_denial, retracted


_SENTENCE = re.compile(r"(?<=[.!?;])\s+")
_REFERENCE = re.compile(
    r"\b(?:it|they|them|such|either|neither|both|same|previous|above)\b|"
    r"\b(?:that|this|those|these)(?=$|[,.!?:;]| (?:is|are|was|were|has|have|can|should|will|does|do)\b)"
)
_OUTDATED = signals._pattern(
    r"retired|stopped|ceased|closed|ended|discontinued|used to|no longer|previously|formerly"
)


def _disputed(text, subject):
    """Never remove a withdrawal, a condition on the offer or a restriction."""
    return bool(
        retracted(text) or has_denial(subject) or "?" in text or signals._REVERSAL.search(text)
        or signals._PREREQUISITE.search(text) or signals._conditional_identity(text, subject)
        or signals._INCOMPATIBLE.search(text) or signals._PROPOSED.search(text) or _OUTDATED.search(text)
    )


def _limits(clause, reading):
    return bool(
        reading.secondary or reading.needs_detail or reading.conflict
        or signals._CONTRARY.search(clause) or has_denial(clause)
    )


def independent_statement(item, subject, reading):
    """Return an independent statement and whether it can only support exclusion.

    Preserve the source wording so the existing auxiliary check can dispute
    whole-description support. Never let a fragment supply a missing fact.
    """
    description = item["description"]
    if (reading.pending or reading.unbounded_distance or reading.excluded
            or max(len(reading.audience), len(reading.requirement)) > 160):
        return None
    parts = _SENTENCE.split(description, maxsplit=8)
    if not 2 <= len(parts) <= 8 or _disputed(description.casefold(), subject):
        return None
    sought = signals._terms(subject)
    requested = sought | signals._terms(reading.audience) | signals._terms(reading.requirement)
    for _, condition in reading.conditions:
        requested |= signals._terms(condition)
    noun = signals._noun(subject)
    if not sought:
        return None
    statements, caveats = [], []
    for part in parts:
        clause = " ".join(part.casefold().split())
        current = signals.read({"description": part}, subject)
        if current.conflict or current.excluded:
            return None
        if _limits(clause, current):
            # An unbound reference may qualify the original offer. An
            # attribution may be a competing account of the same service.
            if (_REFERENCE.search(clause) or signals._ATTRIBUTED.search(clause)
                    or signals._EXCLUSIVE.search(clause)):
                return None
            caveats.append(clause)
        else:
            statements.append((part, clause))
    if not caveats or not statements:
        return None
    adverse = set().union(*(signals._terms(clause) for clause in caveats))
    eligible = [
        (part, clause) for part, clause in statements
        if not signals._IRREALIS.search(clause) and not signals._DATED.search(clause)
    ]
    if not eligible:
        return None
    if adverse & requested:
        if (not reading.needs_detail and any(has_denial(c) for c in caveats)
                and all(not sought & signals._terms(c) for _, c in statements)):
            return eligible[0][0], True
        return None
    for original, clause in eligible:
        if noun.search(clause) and not signals._MATERIAL.search(clause):
            return original, False
    if not reading.needs_detail and not reading.features["scope_gap"]:
        relevant = max(eligible, key=lambda part: len(sought & signals._terms(part[1])))
        if (len(sought & signals._terms(relevant[1])) >= 2
                and not adverse & signals._terms(relevant[1])):
            return relevant[0], False
    return None
