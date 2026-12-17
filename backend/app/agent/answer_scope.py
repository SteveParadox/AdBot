"""Necessary objective checks after claim support and before publication.

These tests can reject an unsupported answer. Neither literal topic coverage
nor the presence of a date is a verification signal by itself.
"""
import re
from unicodedata import normalize

from ..research.statements import statements
from .research import STOP, coverage, research_terms
from .routing import words


_TIME_QUESTION = re.compile(
    r"^(?:please )?(?:when (?:does|is|will|did|was|are|do|were|has|have) |"
    r"(?:on |at |in )?(?:what|which) (?:day|date|time|year|month) |"
    r"(?:tell me|find|give me|identify|provide|show)(?: the)? "
    r"(?:[\w'-]+ ){0,3}(?:day|date|time|year|month) (?:of|for) )", re.I,
)
_TIME = re.compile(
    r"\b(?:[12]\d{3}|[01]?\d[.:][0-5]\d|2[0-3]:[0-5]\d|\d{1,2}\s*[ap]\.?m\.?|"
    r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekdays?|weekends?|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?= \d)|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"tomorrow|today|yesterday|noon|midnight|daily|monthly|annually|weekly|"
    r"every (?:day|week|year|hour)|(?:next|this|last) (?:year|month|week))\b", re.I,
)
_TEMPORAL_STOP = STOP | frozenset(
    "when at find the day date time year month answer what provide identify give will did was were "
    "has have list cite tell me by sources source its this that happen take place".split()
)
_CONDITION = re.compile(r"\b(?:if|once|upon|after|before|during|whenever|when|until)\b", re.I)
_ABOUT = re.compile(r"\b(?:facts?|details?) (?:about|on|regarding) ([^,.;?!]{1,160})", re.I)


def _identity(text):
    return tuple(words(normalize("NFKC", text)))


def _terms(text):
    return {word.removesuffix("s") if len(word) > 4 and not word.endswith(("us", "is", "ss")) else word
            for word in _identity(text) if word not in STOP}


def _time_focus(text):
    focus = set()
    for word in _terms(text) - _TEMPORAL_STOP:
        # Preserve both the entity and the requested event. An unrelated
        # time on the same page, or the opposite event, cannot fill a gap.
        if len(word) > 5 and word.endswith(("ing", "ed")):
            word = word.removesuffix("ing").removesuffix("ed")
        focus.add(word.removesuffix("e") if len(word) >= 4 else word)
    return focus


_FORMAT_WORDS = STOP | frozenset(
    "detail specific result answer provide information requested relevant stated requirement verify "
    "must include identify explain determine report evidence cite source link supported visible "
    "public correct complete clear accurately separately available official factual objective".split()
)


def _topics(text):
    return research_terms(text) - _FORMAT_WORDS


def distinguishing_terms(spec, criterion):
    """Separate explicit objectives without converting a rubric to a query."""
    rules = spec.get("success_criteria", ())
    if len(rules) < 2 or criterion not in rules:
        return set()
    focus = _topics(criterion) & _topics(spec["objective"])
    if not focus:
        return set()
    others = [_topics(rule) for rule in rules if rule != criterion]
    peers = [topic for topic in others if topic - focus]
    return focus.difference(*peers) if peers else set()


def observed_coverage(spec, evidence, entities, criteria):
    """Limit even provisional branch progress to compatible passages."""
    progress = coverage(evidence, entities, criteria)
    quotes, topics = {row["id"]: row["quote"] for row in evidence}, {}
    for rule, candidates in progress["criteria"].items():
        focus = distinguishing_terms(spec, rule)
        if not focus:
            continue
        for key in candidates:
            if key not in topics:
                topics[key] = _topics(quotes[key])
        progress["criteria"][rule] = [key for key in candidates if focus & topics[key]]
    return progress


def requirement_supported(spec, criterion, citations, evidence, claims=None):
    """Veto substitution of one explicit research topic for another.

    Only use requirements with discriminating terms *also present in the
    original objective*. Formatting directions and paraphrased rubrics do not
    become extraction queries. Discovery hints never contribute proof.
    """
    distinct = distinguishing_terms(spec, criterion)
    if not distinct:
        return True
    relevant = {row["id"] for row in evidence if row["id"] in citations and distinct & _topics(row["quote"])}
    if not relevant:
        return False
    if claims is None:
        return True
    # Citing the right page for an unrelated sentence is still a gap.
    return any(relevant.intersection(claim["evidence_ids"]) and distinct & _topics(claim["text"]) for claim in claims)


def research_gaps(spec, checks, evidence, claims):
    """Recheck the original contract, not just the model-selected subset."""
    by_criterion = {check["criterion"]: check["evidence_ids"] for check in checks if check.get("met") is True}
    return [key for key in spec.get("success_criteria", ())
            if key not in by_criterion or not requirement_supported(spec, key, by_criterion[key], evidence, claims)]


def answers_question(objective, claims):
    """Check specific event-time questions against the answer, not the page."""
    question = " ".join(objective.split())
    if not _TIME_QUESTION.match(question):
        return True
    focus = _time_focus(question)
    # 'When' can also ask about a condition rather than a clock time.
    condition_allowed = question.lower().removeprefix("please ").startswith("when ")
    for claim in claims:
        for part in statements(claim["text"]):
            if not _TIME.search(part) and not (condition_allowed and _CONDITION.search(part)):
                continue
            if focus <= _time_focus(part):
                return True
    return False


def count_facts(objective, claims, evidence, supported):
    """Count distinct cited assertions. Rewording one observation adds no fact."""
    requested = _ABOUT.search(" ".join(objective.split()))
    subject = _terms(requested[1]) if requested else set()
    observations = {row["id"]: row for row in evidence if row.get("id") in supported and row.get("step_id")}
    if len(observations) != sum(row.get("id") in supported and bool(row.get("step_id")) for row in evidence):
        return 0
    accepted, used = set(), set()
    for claim in claims:
        refs = set(claim.get("evidence_ids", []))
        text = claim.get("text", "")
        identity = _identity(text)
        if not identity or identity in accepted or not refs or not refs <= observations.keys():
            continue
        # Use one best supporting assertion, never turn multiple citations
        # for one claim into several independent facts.
        terms = _terms(text)
        candidates = []
        for ref in sorted(refs):
            source = observations[ref]
            context = _terms(source.get("heading") or "")
            for part in statements(source.get("quote") or ""):
                evidence_terms = _terms(part)
                if not subject <= (evidence_terms | context):
                    continue
                overlap = (evidence_terms & terms) - subject
                if overlap:
                    candidates.append((len(overlap), _identity(part)))
        if candidates:
            _, key = max(candidates)
            if key not in used:
                used.add(key)
                accepted.add(identity)
    return len(accepted)
