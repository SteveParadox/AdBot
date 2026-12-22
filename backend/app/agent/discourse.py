"""Scope a caveat without rewriting a catalog description.

The broad conflict detector compares the first clause with all later prose.
Repeated words and a denial can belong to three distinct assertions. A
detached qualification can trigger a review of the *entire* description.
Nothing in this module establishes that a request has been satisfied.
"""
import re

from . import membership_signals as signals
from .evidence_roles import has_denial, retracted, secondary_role
from .membership_calibration import distribution, verdict


_SENTENCE = re.compile(r"(?<=[.!?;])\s+")
_REFERENCE = re.compile(
    r"\b(?:it|they|them|such|either|neither|both|same|previous|above)\b|"
    r"\b(?:that|this|those|these)(?=$|[,.!?:;]| (?:is|are|was|were|has|have|can|should|will|does|do)\b)"
)
_NOT_CURRENT = signals._pattern(
    r"retired|stopped|ceased|closed|ended|discontinued|used to|no longer|previously|formerly|on hold|"
    r"was|were|pending|under (?:development|discussion)|coming|to be (?:decided|confirmed|agreed)"
)
_INDEFINITE = re.compile(r"an? (?:[\w'’-]+ ){1,5}is ")
_RELATIVE = re.compile(r" (?:that|which|who|whose|i|my|we|our|you|your|they|their|he|his|she|her) ")
_OBJECT = re.compile(r"\b(?:about|at|for|from|of|to|with|[\w'’-]{2,}ed)$")
_PREDICATE = re.compile(r"[,;:]|(?:who|that|which|whose|to (?!the |an? |this |those |these ))\b")


def _roots(text):
    """Conservative overlap can keep an objection. It cannot prove a match."""
    return {re.sub(r"(?<=\w\w\w)(?:ing|ion|ed|e)$", "", word) for word in signals._terms(text)}


def _outside_name(sentence, item):
    """A title can repeat every requested attribute without asserting a role."""
    name = " ".join((item.get("name") or "").casefold().split())
    clause = " ".join(sentence.casefold().split())
    if name and name in clause:
        return re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", " ", clause)
    return clause


def other_actor(name, text, subject):
    """Separate an oblique title reference from statements about the offer.

    A name as subject or a role connected to the request can link the
    clauses. Repetition of an oblique mention does not establish a role.
    """
    if not name or len(name) > len(text):
        return ()
    name = " ".join(name.casefold().split())
    if len(name) < 3 or not signals._terms(name):
        return ()
    parts = _SENTENCE.split(text, maxsplit=8)
    if not 2 <= len(parts) <= 8:
        return ()
    title = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
    remaining = []
    for part in parts:
        clause = " ".join(part.casefold().split())
        if not (mention := title.search(clause)):
            remaining.append(part)
            continue
        lead, tail = clause[:mention.start()].strip(), clause[mention.end():].strip()
        if (not _OBJECT.search(lead) or not signals._terms(lead) or _PREDICATE.match(tail)
                or title.search(tail) or signals._COOFFER.search(clause)
                or _roots(subject) & _roots(lead + " " + tail)):
            return ()
    return tuple(remaining) if len(remaining) < len(parts) else ()


# These can identify a sales assertion when checking attribution. They
# supply no positive class evidence and do not change the model inputs.
_OFFER = re.compile(rf"{signals._CURRENT_OFFER.pattern}|\b(?:stock(?:s)?|carr(?:y|ies)|for (?:sale|hire|rent))\b", re.I)
_SUBJECT_REFERENCE = re.compile(r"^(?:it|they|this|that|these|those)\b", re.I)


def _direct_offers(name, offers):
    """Do not equate actions by different speakers just because both sell something."""
    actors = {"i", "we"}
    if name:
        actors.add(" ".join(name.casefold().split()))
    for part in offers:
        lead = part[:_OFFER.search(part).start()]
        if " ".join(lead.casefold().split()) in actors:
            yield part


def _content(text):
    return _roots(_OFFER.sub(" ", text))


def attributable_claims(name, text, subject):
    """Bound the amount of prose that can support a weak identity score.

    Look first for an explicit offer, including one expressed without the
    requested words. Keep sentences linked by direct references or common
    terms. Extra background may still *deny* a match in the full review.
    """
    parts = _SENTENCE.split(text)
    if len(parts) < 2:
        return ()
    offers = [part for part in parts if _OFFER.search(part)]
    if offers:
        # When the listing identifies its own activity, a different
        # speaker must share content or refer back to that claim. The
        # full description still supplies all counterevidence.
        primary = list(_direct_offers(name, offers)) or offers
        core = _roots(subject) | _content(" ".join(primary))
        relevant = tuple(part for part in parts if (
            part in primary or _content(part) & core or _SUBJECT_REFERENCE.match(part.lstrip())
        ))
        if len(relevant) < len(parts):
            return relevant
    return other_actor(name, text, subject)


def disputed_support(name, review, features, audience, category):
    """Can unrelated detail alone account for a provisional positive?"""
    if (review.confirmation_only or features["assertion"] or "detail_offering" in features
            or max(features["offering"], features["function"], features["role_entailment"]) >= 0):
        return False
    statements = attributable_claims(name, review.evidence, review.subject)
    if not statements:
        return False
    sought = _roots(review.subject)
    claims = tuple(part for part in statements if (
        _roots(part) & sought or _OFFER.search(part)
    )) or (max(statements, key=signals.detail_bound),)
    # Count every word here, even repeats and grammatical particles. If
    # this can explain the positive, the attribution is inconclusive.
    # Only the length feature varies. All full-text checks stay intact.
    scoped = " ".join(claims)
    bound = signals.detail(scoped) if _OFFER.search(scoped) else signals.detail_bound(scoped)
    if bound >= features["detail"]:
        return False
    adjusted = dict(features, detail=bound)
    return verdict(adjusted, distribution(adjusted), audience, category) != "match"


def _distinct_proposal(item, subject, reading, parts, requested):
    """Distinguish the future of an indefinite second object from the listing.

    A proposed activity can be a paraphrase of the user's goal. A positive
    review therefore needs an independent present statement naming the
    requested class. The full description and the current activity must
    pass separate checks, preserving all previous restrictions.
    """
    for part, start in ((parts[0], True), (parts[-1], False)):
        phrase = " ".join(part.casefold().split())
        head = _INDEFINITE.match(phrase)
        if not head or not signals._PROPOSED.match(phrase, head.end()):
            continue
        if (_roots(phrase) & requested or has_denial(phrase) or _REFERENCE.search(phrase)
                or signals._EXCLUSIVE.search(phrase)):
            return None
        full = item["description"]
        present = (full[len(part):] if start else full[:-len(part)]).strip()
        if not present or signals._PROPOSED.search(present) or signals._DATED.search(present):
            return None
        now = signals.read(dict(item, description=present), subject)
        if (now.needs_detail or now.pending or now.conflict or now.excluded_audience
                or now.features["scope_gap"] or reading.conflict or reading.secondary):
            return None
        sought = _roots(subject)
        statements = [(part, _roots(_outside_name(part, item))) for part in _SENTENCE.split(present)]
        statement, terms = max(statements, key=lambda x: len(x[1] & sought))
        negative_only = (
            now.secondary or now.excluded or has_denial(present) or bool(signals._IRREALIS.search(present))
            or bool(signals._CONTRARY.search(present)) or bool(secondary_role(present, subject))
            or not sought <= terms
        )
        # Pending scope already allows rejection in the standard path.
        # Do not spend another pair of checks to reach the same outcome.
        if negative_only and reading.pending:
            return None
        if negative_only and (relative := _RELATIVE.search(subject)):
            # A stated head with a missing relative clause can be the
            # right offer. Neither direction is justified by the gap.
            head = _roots(subject[:relative.start()])
            if head and head <= terms:
                return None
        return now, (statement if terms & sought else present), negative_only
    return None


def _disputed(text, subject):
    """Never remove a withdrawal, a condition on the offer or a restriction."""
    return bool(
        retracted(text) or has_denial(subject) or "?" in text or signals._REVERSAL.search(text)
        or signals._PREREQUISITE.search(text) or signals._conditional_identity(text, subject)
        or signals._INCOMPATIBLE.search(text) or _NOT_CURRENT.search(text)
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
    if (reading.unbounded_distance or reading.excluded
            or max(len(reading.audience), len(reading.requirement)) > 160):
        return None
    parts = _SENTENCE.split(description, maxsplit=8)
    if not 2 <= len(parts) <= 8 or _disputed(" ".join(description.casefold().split()), subject):
        return None
    sought = signals._terms(subject)
    requested = _roots(subject) | _roots(item.get("objective") or "")
    noun = signals._noun(subject)
    if not sought:
        return None
    if signals._PROPOSED.search(description):
        return _distinct_proposal(item, subject, reading, parts, requested)
    if reading.pending:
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
    adverse = set().union(*(_roots(clause) for clause in caveats))
    eligible = [
        (part, clause) for part, clause in statements
        if not signals._IRREALIS.search(clause) and not signals._DATED.search(clause)
    ]
    if not eligible:
        return None
    if adverse & requested:
        if (reading.conflict and not reading.needs_detail and not reading.secondary
                and any(has_denial(c) and _roots(subject) & _roots(c) for c in caveats)
                and all(not _roots(subject) & _roots(c) for _, c in statements)):
            return reading, eligible[0][0], True
        return None
    for original, clause in eligible:
        if noun.search(_outside_name(clause, item)) and not signals._MATERIAL.search(clause):
            return reading, original, False
    if not reading.secondary and not reading.needs_detail and not reading.features["scope_gap"]:
        relevant = max(eligible, key=lambda part: len(sought & signals._terms(_outside_name(part[1], item))))
        if (len(sought & signals._terms(_outside_name(relevant[1], item))) >= 2
                and not adverse & _roots(relevant[1])):
            return reading, relevant[0], False
    return None
