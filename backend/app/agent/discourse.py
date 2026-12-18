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
    r"\b(?:it|that|this|they|those|these|them|one|such|either|neither|both|same|previous|above)\b"
)


def _disputed(text, subject):
    """Never remove a withdrawal, a condition on the offer or a restriction."""
    return bool(
        retracted(text) or has_denial(subject) or "?" in text or signals._REVERSAL.search(text)
        or signals._PREREQUISITE.search(text) or signals._conditional_identity(text, subject)
        or signals._INCOMPATIBLE.search(text) or signals._PROPOSED.search(text)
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
    requested = sought | signals._terms(item.get("objective") or "")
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
                    or signals._EXCLUSIVE.search(clause) or signals._IRREALIS.search(clause)):
                return None
            caveats.append(clause)
        else:
            statements.append((part, clause))
    if not caveats or not statements:
        return None
    adverse = set().union(*(signals._terms(clause) for clause in caveats))
    if adverse & requested:
        return None
    for original, clause in statements:
        if noun.search(clause) and not signals._IRREALIS.search(clause):
            return original, False
    return None
