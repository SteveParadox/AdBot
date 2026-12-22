"""Scope a status to its assertion or object before judging the underlying prose.

A field can withdraw a claim or be incidental to it. It cannot prove membership.
Both HTML cards and structured captures use this rule. Return an original,
contiguous evidence span, never rewritten text or a join across omitted facts.
"""
from itertools import chain, pairwise
import re
from unicodedata import normalize

from .evidence_roles import ADVERSE_ASSERTION, assertion_reference, context_veto, retracted, secondary_role
from .routing import words


_ASSERTION = re.compile(
    r"(?:(?:item|product|service|listing|offer|primary|principal|main) )?"
    r"(?:claim|assertion|statement|description|entry|listing|information|offer(?:ing)?|"
    r"product|item|service|units?|it|they|this|that|these|those)"
)
# Use the same predicates as headings and values. A Boolean answer only
# changes polarity when the predicate itself has negative polarity.
_STATUS = r"status|validity|verification|accuracy|confirmation"
_AFFIRMED = r"verified|confirmed|accurate|correct|valid|active|current|included|supplied|provided|bundled|available|approved"
_REVERSED = (
    rf"{ADVERSE_ASSERTION}|withdrawn|retracted|retired|discontinued|cancell?ed|unverified|unconfirmed|"
    r"rejected|inactive|expired|unknown|uncertain|pending|unavailable|excluded|omitted|disputed|"
    r"(?:sold|supplied|offered|available|purchased) separately"
)
_FIELD = re.compile(
    rf"(?:(.+?) )??(?:(?:is|are|was|were) )?((?:no longer|not) )?({_STATUS}|{_AFFIRMED}|{_REVERSED})"
    r"(?: (?:with|in) (?:the |this |your )?(?:package|purchase|order|box|offer|bundle|price))?"
)
_BOOLEAN = {"true": True, "yes": True, "y": True, "1": True, "false": False, "no": False, "n": False, "0": False}
_POSITIVE = re.compile(rf"{_AFFIRMED}|not (?:{_REVERSED})")
_AFFIRMATIVE = re.compile(
    rf"(?:the |this |that )?{_ASSERTION.pattern} (?:is|was|has been) (?:{_POSITIVE.pattern})"
)
_NEGATIVE = re.compile(rf"{_REVERSED}|(?:no longer|not) (?:{_STATUS}|{_AFFIRMED})")
_STATEMENT = re.compile(
    rf"([\w '’]{{1,160}}?) (?:is|are|was|were|has been|have been) ({_NEGATIVE.pattern}|{_POSITIVE.pattern})"
)
_DETERMINERS = re.compile(
    r"^(?:(?:is|are|the|an?|this|that|our|actual|listed|requested|current|original|above|previous|prior|earlier) )+"
)
_ADDITIONAL = re.compile(
    r"(?:(?:we|they|it|this) )?(?:also|additionally) (?:suppl(?:y|ies)|provides?|offers?|sells?|includes?) "
    r"(?:(?:an?|the|optional|extra|spare) ){0,3}(?:accessor(?:y|ies)|attachments?|parts?|add ons?)"
)
_BOUNDARY = re.compile(r"(?<=[.!?;])\s+|\n+|\|\s*")
_CLAUSE = re.compile(r"\b(?:it|that|which|who|what|is|are|was|were|has|have|not|never|no|instead|but)\b")
_RESTRICTS = re.compile(r"\b(?:only|solely|exclusively|neither|nor|except|unless|without|whether)\b")
_EXCLUSIVE = re.compile(r"\b(?:only|solely|exclusively)\b")
_DENIES_OBJECT = re.compile(r"not (?:included|supplied|provided|bundled)|excluded|omitted")

# Require an explicit reference to incompatible accounts of the offer.
# A discussion of reconciliation or a dispute over a separate topic is
# insufficient. These references can withhold a decision, never prove one.
_REPORTS = r"(?:statements|accounts|descriptions|claims|assertions|versions|reports)"
_ACCOUNT = rf"(?:the|both|these|those|our|its) (?:two |current )?{_REPORTS}"
_DISPUTE_PREP = r"(?:about|on|over|as to|regarding|concerning|of)"
_DISPUTE_PREDICATE = (
    r"(?:contradict (?:each other|one another)|disagree|do not agree|(?:are|remain) (?:still )?"
    r"(?:inconsistent|in conflict|contradictory|unreconciled|incompatible)|(?:have yet to be|have not been) reconciled)"
)
_OPEN_DISPUTE = re.compile(
    rf"\b(?:{_ACCOUNT} (?:{_DISPUTE_PREP} (?P<owner>[^.!?;|]{{1,160}}?) )?{_DISPUTE_PREDICATE}|"
    rf"(?:has|have) (?:yet to reconcile|not reconciled) (?:the|these|our|those|both|its) (?:two )?{_REPORTS}|"
    r"(?:the|this|that) (?:discrepancy|contradiction|disagreement) (?:remains|is still) unresolved|"
    r"(?:neither \w+ has|no one has|nobody has|has not|have not) resolved (?:the|this|that) "
    r"(?:discrepancy|contradiction|disagreement))\b"
)
_TOPIC = re.compile(rf" {_DISPUTE_PREP} ([^.!?;|]+)")
_FRONTED = re.compile(rf"(?:^|[.!?;|] )(?:{_DISPUTE_PREP}) ([^,.!?;|]{{1,160}}), $")
_REFERS_BACK = re.compile(
    r"\b(?:such|that|this|the) (?:kind of |type of |form of )?(?:work|task|activity|operation|service|arrangement)\b|"
    r"\b(?:(?:this|that|the|our|its) (?:very |actual |advertised |same )?"
    r"(?:assertion|statement|claim|offer(?:ing)?|item|product|service|listing)|"
    r"them|it|do(?:es|ing)? so|(?:this|that|these|those|they) (?:is|are|was|were|can|will|remain|still)|"
    r"(?:whether|if) (?:they|we|you|i|he|she) (?:[\w'-]+ ){0,3}(?:do|does|can|will|any|one|some)$)\b"
)
# Contrast, obligation and attestation can change a qualifying property
# without repeating the head noun. A demonstrative after "whether" may
# refer to the listing even when followed by a lexical verb.
_UNSETTLED = re.compile(
    rf"\b(?:versus|vs|instead|rather than|mandatory|required|compulsory|"
    rf"(?:whether|if) (?:this|that|these|those)|{_STATUS}|certification|eligibility)\b"
)
_NO_DISPUTE = re.compile(
    rf"{_ACCOUNT} do not (?:contradict (?:each other|one another)|disagree)[.!;]?"
)


def _disputes(text):
    for match in _OPEN_DISPUTE.finditer(text):
        prior = _FRONTED.search(text, max(0, match.start() - 180), match.start())
        post = _TOPIC.match(text, match.end())
        topic = " ".join(filter(None, (prior and prior[1], match["owner"], post and post[1])))
        yield topic, prior.start() if prior else match.start(), post.end() if post else match.end()


def _relevant(topic, subject, name):
    """A shortened reference can veto a decision. It cannot establish one."""
    if not topic or _REFERS_BACK.search(topic) or _UNSETTLED.search(topic):
        return True
    from .membership_signals import _stem, _terms

    shared = _terms(topic) & _terms(subject)
    if shared:
        # Prefer the head of the requested phrase to a lone modifier of
        # another noun. A shortened object or several shared roots retain
        # the adverse evidence even without the complete phrase.
        nouns = re.split(r"\b(?:for|near|with|without|in|that|which)\b", subject, 1, flags=re.I)[0]
        head = words(nouns)
        if len(shared) > 1 or not head or _stem(head[-1]) in shared or _stem(words(topic)[-1]) in shared:
            return True
    named = " ".join((name or "").casefold().split())
    return bool(named and re.search(rf"(?<!\w){re.escape(named)}(?!\w)", topic))


def disputed_claim(text, subject, predicate):
    """Retain unexplained contradictions outside a resolved or unrelated report."""
    for clause in re.split(r"(?<=[.!?;])\s+", text):
        if agreement_only(clause):
            continue
        spans = [(start, end) for topic, start, end in _disputes(clause)
                 if not _relevant(topic, subject, "")]
        for match in predicate.finditer(clause):
            if not any(start <= match.start() and match.end() <= end for start, end in spans):
                return True
    return False


def independent_status(clause, subject, name):
    """Accept only a separate account of a short, unrelated nominal topic."""
    text = clause.strip(" .!;")
    return any(start == 0 and end == len(text) and not _relevant(topic, subject, name)
               and re.fullmatch(r"[\w'’-]+(?: [\w'’-]+){0,5}", topic)
               and not _CLAUSE.search(topic) and not _RESTRICTS.search(topic)
               for topic, start, end in _disputes(text))


def agreement_only(clause):
    """A complete negation of a dispute is not a denial of the product."""
    return bool(_NO_DISPUTE.fullmatch(clause.strip()))


def _normalized(value):
    text = normalize("NFKC", value).casefold()
    return " ".join(re.sub(r"[-_‐‑–—]", " ", text).split()).strip(" .!?:;")


def _field(header, value, subject, name):
    """True means separate metadata, False means conflict, None means ordinary prose."""
    key, atom = _normalized(header), _normalized(value)
    note = key in {"note", "notes", "remark", "remarks", "comment", "comments"}
    # A confirmation may refer to the heading. Independently inspect the
    # value for its own restrictions. Either part can veto the assertion.
    heading = _answer(key, atom, subject, name) if key and not note else None
    if heading is False:
        return False
    if (not key or note) and _ADDITIONAL.fullmatch(atom):
        return True
    if statement := _STATEMENT.fullmatch(atom):
        return _statement(statement, subject, name, prose=not key)
    return False if note and context_veto(value, subject) else heading


def _statement(statement, subject, name, *, prose):
    from .classification import same_label

    owner = _DETERMINERS.sub("", statement[1])
    if owner.startswith("no "):
        # Negation belongs to the noun. Preserve unrelated negative
        # information for the ordinary scope assessment.
        target = owner.removeprefix("no ")
        if (_ASSERTION.fullmatch(target) or same_label(target, _normalized(name))
                or same_label(target.rpartition(" ")[2], _normalized(subject).rpartition(" ")[2])):
            return False
        return None
    if _RESTRICTS.search(owner) or (not _ASSERTION.fullmatch(owner) and _CLAUSE.search(owner)):
        return False
    return _answer(statement[1] + " status", statement[2], subject, name, prose=prose)


def _answer(key, atom, subject, name, *, prose=False):
    from .classification import same_label

    flag = _BOOLEAN.get(atom)
    key = _DETERMINERS.sub("", key)
    # Parse either "status of X" or "X status", retaining the full object.
    key = re.sub(r"^(status|validity|verification|accuracy|confirmation) (?:of|for) (.+)$", r"\2 \1", key)
    match = _FIELD.fullmatch(key)
    if match:
        target, negated, predicate = match.groups()
        target = _DETERMINERS.sub("", target or "").removesuffix(" itself")
        reversed_field = bool(negated) != bool(re.fullmatch(_REVERSED, predicate))
        # "No X supplied" and "X not supplied" have equal polarity.
        # Determine it before deciding whether X is a different object.
        if target.startswith("no "):
            target = _DETERMINERS.sub("", target.removeprefix("no "))
            reversed_field = not reversed_field
        if _EXCLUSIVE.search(target):
            owner = _DETERMINERS.sub("", _EXCLUSIVE.sub("", target).strip())
            if not owner or reversed_field or flag is None:
                return False
            # Only a restriction to a *different* object disputes this
            # offer. A denied restriction cannot establish membership.
            return flag is False or same_label(owner, _normalized(subject)) or owner == _normalized(name)
        if _RESTRICTS.search(target) or (_CLAUSE.search(target) and not _ASSERTION.fullmatch(target)):
            return False
    elif _ASSERTION.fullmatch(key) or key == "correction":
        target, reversed_field = key, False
    elif _EXCLUSIVE.search(key) and secondary_role(key, subject):
        return flag is False
    else:
        return None
    if flag is None and (_POSITIVE.fullmatch(atom) or _AFFIRMATIVE.fullmatch(atom)):
        flag = True
    if flag is None and _NEGATIVE.fullmatch(atom):
        flag = False
        reversed_field = False
    if flag is None:
        # A validity or inclusion question requires a definite answer.
        # Plain status and description columns also contain ordinary prose.
        if match and (match[3] != "status" or _ASSERTION.fullmatch(target)):
            return False
        return None
    if target and target != "correction" and not (_ASSERTION.fullmatch(target) or assertion_reference(target)):
        # A shortened reference to the requested object remains relevant.
        # It can veto, but never establish, membership. A distinct object's
        # own status cannot invalidate this one.
        requested = _normalized(subject)
        named = _normalized(name)
        if (target != named and not same_label(target, requested)
                and not same_label(target.rpartition(" ")[2], requested.rpartition(" ")[2])):
            # Without a field heading this is an assertion about a
            # capability, potentially a paraphrase of the requirement.
            # Leave it attached for the ordinary assessment.
            if prose:
                return None
            if not _CLAUSE.search(target) and re.fullmatch(r"[a-z'’]+(?: [a-z'’]+){0,5}", target):
                return True
    return flag != reversed_field


def qualified_text(text, subject, *, header="", name=""):
    """Veto adverse fields anywhere, leaving only independently citable prose.

    Table headings are separately observed. A card can print the same pair
    inline. Check every bounded field, even after a full-length claim.
    """
    normalized = " ".join(text.casefold().split())
    for topic, start, end in _disputes(normalized):
        if _relevant(topic, subject, name):
            return None
        # A disputed attribute of an individually identified object
        # need not repeat the name or modifier. Extra status sentences
        # cannot resolve it. Check each assertion on either side.
        from .membership_signals import _noun
        noun = _noun(subject)
        for clause in re.split(r"[.!?;|]", normalized[:start] + "." + normalized[end:]):
            clause = clause.strip()
            hit = noun.search(clause)
            if hit and (not clause[:hit.start()] and hit.end() == len(clause)
                        or re.search(r"\b(?:an?|the) $", clause[:hit.start()])):
                return None
    if header:
        effect = _field(header, text, subject, name)
        if effect is not None:
            return "" if effect else None
    if not re.search(r"[:=：]|\b(?:also|additionally|is|are|was|were|been)\b", text, re.I):
        return text
    if not header and (statement := _STATEMENT.fullmatch(_normalized(text))) and _DENIES_OBJECT.fullmatch(statement[2]):
        # A whole sentence denying the requested object is evidence in
        # its own right. A second, contradictory clause still vetoes it.
        from .classification import same_label

        if same_label(_DETERMINERS.sub("", statement[1]), _normalized(subject)):
            return text
    start = 0
    first = last = None
    for end in chain(_BOUNDARY.finditer(text), (None,)):
        stop = end.start() if end else len(text)
        clause = text[start:stop]
        fields = re.split(r"[:=：]", clause)
        if len(fields) == 1:
            fields.insert(0, "")
        effects = [_field(key, value, subject, name) for key, value in pairwise(fields)]
        if False in effects:
            return None
        if effects != [True] and clause.strip():
            first = start if first is None else first
            last = stop
        start = end.end() if end else stop
    return "" if first is None else text[first:last]


def evidence_view(row, subject):
    """Check both the entire card and the selected passage before any vote."""
    quote = row["quote"]
    description = row.get("description", "")
    observed = qualified_text(quote, subject, name=row["name"])
    prose = observed if quote == description else qualified_text(description, subject, name=row["name"])
    if observed is None or prose is None or (description and not prose) or retracted(observed):
        return None
    if observed == quote and prose == description:
        return row
    return dict(row, quote=observed, description=prose)
