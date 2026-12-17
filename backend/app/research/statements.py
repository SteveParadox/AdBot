"""Statement-scoped necessary conditions for factual support.

These are vetoes, not semantic entailment. An overlap never grants support on
its own. The separate verifier still has to inspect the source and claim.
"""

import re

from .integrity import NUMBER, qualifiers, quantities, rate_periods, same_measure_role
from .ranking import tokens


NEGATION = re.compile(r"\bnot\b(?!\s+(?:only|less|more|necessarily)\b)", re.I)
OUTCOMES = {
    "passed": ("test", True),
    "failed": ("test", False),
    "approved": ("approval", True),
    "rejected": ("approval", False),
    "enabled": ("enabled", True),
    "disabled": ("enabled", False),
    "available": ("available", True),
    "unavailable": ("available", False),
    "valid": ("validity", True),
    "invalid": ("validity", False),
    "eligible": ("eligibility", True),
    "ineligible": ("eligibility", False),
    "licensed": ("licence", True),
    "unlicensed": ("licence", False),
}
_SEPARATOR = re.compile(r"(?<=[.!?;])\s+|\s+(?:but|whereas|although|however|while|yet)[, ]\s*", re.I)
_EXCLUSION = re.compile(r"\b(?:except(?:\s+for)?|excluding|outside|apart from|other than)\s+([^.;]+)", re.I)
_COMPARATIVE = re.compile(r"\b(?:than|versus|vs)\b", re.I)
_BINDING = re.compile(r"\b(\w+)\s+(in|at|from|to|within|near|across|outside)\s+(?:the\s+)?([A-Z][\w-]+)")
_FINITE = re.compile(r"\b(?:is|are|was|were|has|have|had|can|will)\b", re.I)
_COORDINATION = re.compile(r"\s+and\s+", re.I)
_OBJECT = re.compile(r"\b(?:for|to)\s+(?:the\s+)?([^\W\d_]{3,})\b", re.I)


def statements(text):
    for part in _SEPARATOR.split(text):
        if part.strip():
            part = re.sub(r"n['’]t\b", " not", part.strip(), flags=re.I)
            # Keep coordinated subjects and quantities together. Split
            # clauses with their own verbs so that both need support.
            clauses = iter(_COORDINATION.split(part))
            clause = next(clauses)
            for following in clauses:
                if _FINITE.search(clause) and _FINITE.search(following):
                    yield clause
                    clause = following
                else:
                    clause += " and " + following
            yield clause


def anchors(text):
    return {w for w in tokens(NUMBER.sub(" ", text)) if len(w) > 2 and w.isalpha()}


def named(text):
    return {word.casefold() for word in re.findall(r"\b[A-Z][\w-]+", text)} & anchors(text)


def _outcomes(text):
    for sentence in statements(text):
        states = [OUTCOMES[word] for word in tokens(sentence) if word in OUTCOMES]
        if len(states) == 1:
            family, positive = states[0]
            yield family, positive != bool(NEGATION.search(sentence))


def _statement_supported(claim, excerpts, subjects):
    words = tokens(claim)
    expected = anchors(claim)
    names = named(claim)
    states = set(_outcomes(claim))
    scope = qualifiers(claim)
    values = quantities(claim)
    numeric = bool(values)
    intervals = rate_periods(claim) if numeric else set()
    objects = {word.casefold() for word in _OBJECT.findall(claim)} & expected
    relations = [(verb.casefold(), prep, place.casefold()) for verb, prep, place in _BINDING.findall(claim)]
    if _COMPARATIVE.search(claim):
        # A comparison can require two different passages. Ordered values
        # are checked separately by comparison_number_supported. A website
        # comparison has already checked the observed heading for each side.
        excerpts = [" ".join(excerpts)]
        names -= named(" ".join(subjects))
    for snippet in excerpts:
        if "?" in snippet and "?" not in claim:
            continue
        if snippet == claim:
            return True
        observed = anchors(snippet)
        if not names <= observed or scope != qualifiers(snippet):
            continue
        if numeric and intervals != rate_periods(snippet):
            continue
        # A shared name alone is insufficient to support an asserted
        # predicate. A number has its own separate attribution test.
        if len(expected & observed) < min(1 if numeric else 2, len(expected)):
            continue
        if not expected and not numeric and not set(words).intersection(tokens(snippet)):
            continue
        if objects - observed and _OBJECT.search(snippet):
            continue
        if states and not states <= set(_outcomes(snippet)):
            continue
        if any(names & anchors(exclusion) for exclusion in _EXCLUSION.findall(snippet)):
            continue
        if relations:
            # A different place elsewhere in the same sentence cannot
            # replace an explicitly attached location.
            sites = [(verb.casefold(), prep, place.casefold()) for verb, prep, place in _BINDING.findall(snippet)]
            if any((verb, prep, place) not in sites and any((v, p) == (verb, prep) for v, p, _ in sites)
                   for verb, prep, place in relations):
                continue
        # A frame with a single substituted content word can preserve
        # subject and predicate while changing the object of the claim.
        other = tokens(snippet)
        if len(words) == len(other) and len(words) >= 2:
            changed = [(a, b) for a, b in zip(words, other) if a != b]
            if len(changed) == 1 and changed[0][0] in expected - observed:
                if not numeric or not same_measure_role(*changed[0], values & quantities(snippet)):
                    continue
        return True
    return False


def subject_supported(text, quotes, *, factual=True, subjects=()):
    """Reject subject swaps, unsupported assertions and omitted qualifications."""
    expected = set(_outcomes(text))
    if expected:
        observed_states = {state for quote in quotes for state in _outcomes(quote)}
        if any((family, not value) in observed_states and (family, value) not in observed_states
               for family, value in expected):
            return False
    excerpts = [part for quote in quotes for part in statements(quote)]
    if factual:
        parts = list(statements(text))
        return bool(parts) and all(_statement_supported(part, excerpts, subjects) for part in parts)
    # Non-factual action summaries can refer to a verified state using
    # different wording. Preserve the original direct subject-swap check.
    missing = named(text) - anchors(" ".join(quotes))
    if missing:
        words = tokens(text)
        for snippet in excerpts:
            other = tokens(snippet)
            if len(words) == len(other) and len(words) > 1:
                changed = [a for a, b in zip(words, other) if a != b]
                if len(changed) == 1 and changed[0] in missing:
                    return False
    return True
