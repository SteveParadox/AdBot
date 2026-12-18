"""Statement-scoped necessary conditions for factual support.

These are vetoes, not semantic entailment. An overlap never grants support on
its own. The separate verifier still has to inspect the source and claim.
"""

import re

from .integrity import NUMBER, PERIOD, _AMOUNT_START, counted_labels, qualifiers, quantities, rate_periods, same_measure_role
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
    "open": ("access", True),
    "closed": ("access", False),
}
DENIAL = re.compile(r"\b(?:false|untrue|incorrect|wrong)\s+(?:to\s+(?:say|claim)\s+)?that\b", re.I)
_DECLARED = re.compile(
    r"\b(is|are|was|were|remains?|stays?|as)\s+(?:(?:currently|still|now|not|no longer)\s+)*"
    r"(" + "|".join(OUTCOMES) + r")(?=$|[.!?,;]|\s+(?:to|for|at|on|in|and|during|until|from|by|as|"
    r"throughout|every|today|now|this|except|with|through|within|across)\b)", re.I,
)
_PROPERTY = re.compile(
    r"^(?:the\s+)?(?P<label>[\w-]+(?:\s+[\w-]+){0,3})\s+of\s+(?P<subject>[\w-]+(?:\s+[\w-]+){0,5})"
    r"\s+(?P<verb>is|was)\s+(?P<value>[^\W\d_]+(?:\s+[^\W\d_]+){0,2})[.!]?$", re.I)
_SEPARATOR = re.compile(r"(?<=[.!?;])\s+|\s+(?:but|whereas|although|however|while|yet)[, ]\s*", re.I)
_EXCLUSION = re.compile(r"\b(?:except(?:\s+for)?|excluding|outside|apart from|other than)\s+([^.;]+)", re.I)
_COMPARATIVE = re.compile(r"\b(?:than|versus|vs)\b", re.I)
_BINDING = re.compile(r"\b(\w+)\s+(in|at|from|to|within|near|across|outside)\s+(?:the\s+)?([A-Z][\w-]+)")
_FINITE = re.compile(r"\b(?:is|are|was|were|has|have|had|can|will)\b", re.I)
_COORDINATION = re.compile(r"\s+and\s+", re.I)
_OBJECT = re.compile(r"\b(?:for|to)\s+(?:the\s+)?([^\W\d_]{3,})\b", re.I)
_PRESENT = re.compile(r"\b(?:is|are|currently)\b", re.I)
_PAST = re.compile(r"\b(?:was|were)\b", re.I)
_STATUS = re.compile(r"\b(is|are|was|were)\s+(?:currently\s+)?([^\W\d_]+)\b", re.I)
_RELATIVE = re.compile(r"\b(?:this|next|last|previous|current|following) (?:hour|day|week|month|quarter|year)\b", re.I)
_LABEL = re.compile(r"\b([^\W\d_]+)\s+(?:is|was|are|were|of)\s+" + _AMOUNT_START, re.I)
_BREAKS = {"as", "at", "by", "for", "from", "in", "into", "is", "of", "on", "or",
           "per", "to", "was", "with", "and", "are", "were", "each", "every"}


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


def declared_status(text):
    """Only a predicate can answer a question about the state of a subject."""
    match = _DECLARED.search(text)
    if not match:
        return None
    if match[1].casefold() == "as" and not re.search(
            r"\b(?:list(?:s|ed)?|report(?:s|ed)?|mark(?:s|ed)?|record(?:s|ed)?|"
            r"describ(?:es?|ed)|identif(?:y|ies|ied)|designat(?:es?|ed))\s+(?:[\w-]+\s+){0,6}$",
            text[:match.start()], re.I):
        return None
    word = match[2].casefold()
    family, positive = OUTCOMES[word]
    return family, positive != bool(NEGATION.search(text) or re.search(r"\bno longer\b", text, re.I)), word


def canonical_status(text):
    """Align equivalent state predicates only for the counterevidence index."""
    match = _DECLARED.search(text)
    if not match or match[1].casefold() == "as":
        return text
    # Preserve the subject, audience, dates, conditions and past/present
    # distinction. Never alter the actual citation or claim.
    verb = "was" if match[1].casefold() in {"was", "were"} else "is"
    denial = " not" if re.search(r"\b(?:not|no longer)\b", match[0], re.I) else ""
    return f"{text[:match.start()]}{verb}{denial} {match[2]}{text[match.end():]}"


def property_value(text):
    """Conservative singular label and short, explicit literal value."""
    match = _PROPERTY.fullmatch(text.strip())
    if not match or NEGATION.search(text):
        return None
    key = tuple(match[k].casefold() for k in ("label", "subject", "verb"))
    value = tuple(tokens(match["value"]))
    return (key, value) if value else None


def _outcomes(text):
    for sentence in statements(text):
        states = [OUTCOMES[word] for word in tokens(sentence) if word in OUTCOMES]
        if len(states) == 1:
            family, positive = states[0]
            yield family, positive != bool(NEGATION.search(sentence))


def _metric_labels(text):
    return {match[1].casefold() for match in _LABEL.finditer(text)}


def _swapped_actor(words, names, other):
    """Detect explicit reversals of a named subject, predicate and object."""
    if len(names) < 2:
        return False
    reversals = {(b, verb, a) for a, verb, b in zip(words, words[1:], words[2:])
                 if a != b and a in names and b in names and verb not in names}
    return any(triple in reversals for triple in zip(other, other[1:], other[2:]))


def _substituted(words, other, missing, observed, values, snippet):
    """Check an otherwise identical frame, including a source introduction."""
    if len(words) < 2 or len(words) > len(other) or not missing:
        return False
    width = len(words)
    frames = [other] if width == len(other) else (
        other[start:start + width] for start in range(len(other) - width + 1)
        if other[start] == words[0] and other[start + width - 1] == words[-1]
    )
    for frame in frames:
        changed = [(a, b) for a, b in zip(words, frame) if a != b]
        if len(changed) != 1:
            continue
        a, b = changed[0]
        if a in missing and (len(words) == len(other) or (b in observed and b not in _BREAKS)):
            if not values or not same_measure_role(a, b, values & quantities(snippet)):
                return True
    return False


def _outdated(present, snippet):
    if not present or not _PAST.search(snippet):
        return False
    if PERIOD.search(snippet) and not _PRESENT.search(snippet):
        return True
    for verb, state in _STATUS.findall(snippet):
        if _PAST.fullmatch(verb) and state.casefold() in present:
            return True
    return False


def _statement_supported(claim, excerpts, subjects):
    words = tokens(claim)
    expected = anchors(claim)
    names = named(claim)
    states = set(_outcomes(claim))
    status = declared_status(claim)
    field = property_value(claim)
    scope = qualifiers(claim)
    values = quantities(claim)
    numeric = bool(values)
    intervals = rate_periods(claim) if numeric else set()
    present = {state.casefold() for verb, state in _STATUS.findall(claim) if _PRESENT.fullmatch(verb)}
    when = set(_RELATIVE.findall(claim.casefold()))
    counted = set(counted_labels(claim)) & expected if numeric else set()
    metrics = (_metric_labels(claim) & expected) - names if numeric else set()
    clauses = [anchors(clause) for clause in _COORDINATION.split(claim)] if _COORDINATION.search(claim) else []
    objects = {word.casefold() for word in _OBJECT.findall(claim)} & expected
    relations = [(verb.casefold(), prep, place.casefold()) for verb, prep, place in _BINDING.findall(claim)]
    if _COMPARATIVE.search(claim):
        # A complete literal witness retains its own qualifiers. Joining a
        # separate denied price to it would negate an unrelated statement.
        # Independently check all counterevidence before publication.
        if claim in excerpts:
            return True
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
        if DENIAL.search(snippet) and not DENIAL.search(claim):
            continue
        if status and (not (other := declared_status(snippet)) or status[:2] != other[:2]):
            continue
        if field and (observed_field := property_value(snippet)) and field[0] == observed_field[0]:
            if not set(field[1]) <= set(observed_field[1]):
                continue
        if re.search(r"\bfree\b", claim, re.I) and not re.search(
                r"\b(?:free|(?:no|without|zero)\s+(?:a\s+)?(?:fees?|charges?|cost))\b", snippet, re.I):
            continue
        observed = anchors(snippet)
        if not names <= observed or scope != qualifiers(snippet):
            continue
        if _outdated(present, snippet) or (when and not when <= set(_RELATIVE.findall(snippet.casefold()))):
            continue
        if numeric and intervals != rate_periods(snippet):
            continue
        if counted - observed:
            continue
        # An explicitly competing metric is suspicious. A measured unit
        # can still be described without naming a metric in both sources.
        if metrics - observed and (reported := (_metric_labels(snippet) & observed) - names):
            if any(not any(same_measure_role(label, other, values) for other in reported)
                   for label in metrics - observed):
                continue
        if any(clause and clause.isdisjoint(observed) for clause in clauses):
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
        if any((names | objects) & anchors(exclusion) for exclusion in _EXCLUSION.findall(snippet)):
            continue
        if relations:
            # A different place elsewhere in the same sentence cannot
            # replace an explicitly attached location.
            sites = [(verb.casefold(), prep, place.casefold()) for verb, prep, place in _BINDING.findall(snippet)]
            if any((verb, prep, place) not in sites and any((v, p) == (verb, prep) for v, p, _ in sites)
                   for verb, prep, place in relations):
                continue
        other = tokens(snippet)
        if _swapped_actor(words, names, other) or _substituted(words, other, expected - observed, observed, values, snippet):
            continue
        return True
    return False


def record_supported(text, quotes, record_subjects):
    """Resolve an omitted card subject without promoting its heading into a quoted fact.

    The publisher binds both fields of each record. Require a full leading
    subject and independent support from its own descriptive fragment. Keep
    quantities, compound claims and explicit subjects on the ordinary path.
    """
    if (not record_subjects or len(quotes) != len(record_subjects) or quantities(text)
            or len(list(statements(text))) != 1):
        return False
    for heading, quote in zip(record_subjects, quotes, strict=True):
        if (not heading or not text.casefold().startswith(heading.casefold() + " ")
                or not re.fullmatch(r"[\w -]{1,160}", heading)):
            continue
        # E.g. a description beginning with a third-person verb or "It".
        # Reject a different explicitly named actor in the first clause.
        if not re.match(r"^(?:It|[A-Za-z][a-z]{2,}s) [a-z]", quote):
            continue
        predicate = text[len(heading):].strip()
        first = next(statements(quote), "")
        if (not first or qualifiers(first) != qualifiers(text) or "?" in first
                or _FINITE.match(first.partition(" ")[2]) and not first.startswith("It ")):
            continue
        # A different proper name can itself end in s. Do not discard an
        # apparent actor to turn "Atlas runs ..." into "Iris runs ...".
        source = tokens(first)
        target = tokens(predicate)
        if (not first.startswith("It ") and len(source) > 1 and target
                and source[1] == target[0] and target[0].endswith("s")):
            continue
        details = (anchors(predicate) & anchors(first)) - _BREAKS
        if len(details) >= 2 and subject_supported(predicate, [first]):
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
    # Route choice does not authorize quoting a fragment as a stronger
    # claim. Keep action summaries flexible, but recheck literal excerpts
    # against the complete observed statement even on a general workflow.
    for part in statements(text):
        fragment = " ".join(part.split()).casefold().rstrip(".!?")
        if not fragment:
            continue
        literal = re.compile(r"(?<!\w)" + re.escape(fragment) + r"(?!\w)")
        contexts = [q for q in excerpts if literal.search(" ".join(q.split()).casefold())]
        if contexts and not any(qualifiers(part) == qualifiers(q) and ("?" not in q or "?" in part) for q in contexts):
            return False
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
