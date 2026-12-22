"""Relationships in a listing are different from identity or functional support.

These guards describe *how* the requested item is mentioned. They do not name
any product class, supply synonyms, or infer a positive category.
"""
import re

from .routing import words


_LATER = r"(?:next|an upcoming|a future) [\w'-]+"
_PROJECT = re.compile(
    rf"(?:(?:an?|only the) (?P<passive>[\w'’-]+(?: [\w'’-]+){{0,4}}) is "
    rf"(?:being developed|(?:planned|proposed) for (?:{_LATER}|[\w'-]+))|"
    rf"we are (?:designing|developing) an? (?P<active>[\w'’-]+(?: [\w'’-]+){{0,4}}) for {_LATER})",
    re.I,
)


def project_object(sentence):
    """Read only an explicitly named development project, never a reference."""
    match = _PROJECT.fullmatch(sentence.strip(" ."))
    if match:
        name = match["passive"] or match["active"]
        if not re.search(r"\b(?:it|its|same|this|that|one|which|of|for|with|such|only|and|or|not)\b", name, re.I):
            return name
    return None


_RELATIONS = {
    "accessory": (
        r"accessor(?:y|ies)|spare|replacement|(?:cover|case|sleeve|part|attachment|adapter)s? for|"
        r"(?:compatible|for use|to use|works) with|(?:sold )?(?:designed )?to fit|requires (?:an? |your )?existing"
    ),
    "integration": (
        r"integrat(?:es?|ing) with|(?:integration|connector|plug-?in|add-?on|extension)s?(?: for| with)?|"
        r"(?:sync|import|export|connect)(?:s|ing)?\b[^.!?\n]{0,60}\b(?:from|to|with)\b"
    ),
    "creation": (
        r"(?:builds?|creates?|generates?|develops?|makes?) (?:other|your own|their own)\b|"
        r"(?:build|make|create|develop|design) your own|(?:sdk|toolkit|api) (?:for|to)|"
        r"(?:for|to) (?:build(?:ing)?|creat(?:e|ing)|develop(?:ing)?|design(?:ing)?)|"
        r"train(?:ing)? to become|(?:startup|starter) (?:package|kit)s?|(?:builder|generator|sdk|api)\b"
    ),
    "reference": (
        r"(?:book|article|podcast|report|course|tutorial|manual|review|news|comparison|guide)s? "
        r"(?:about|of|for|to choosing|to building|on|covering)|"
        r"mentions?|compared (?:to|with)|evaluated by|tips (?:from|about|for)|(?:history|reviews?) of"
    ),
}
_PATTERNS = {role: re.compile(rf"\b(?:{expression})\b", re.I) for role, expression in _RELATIONS.items()}
_STATUS = re.compile(
    r"\b(?:availability(?=\s*(?:$|[:.,!;?]|(?:is|remains|unknown|varies|pending)\b))|"
    r"(?:ask|check|call)(?: about| for| the)? availability|"
    r"opening hours|office hours|open on|will be announced|to be announced|coming soon|"
    r"no (?:further )?(?:description|information|details)|details (?:pending|unavailable|to follow)|"
    r"unreliable source|unconfirmed|rumou?red|out of stock|may be|might be|could be|"
    r"possibly|if available|pending confirmation|details pending|will soon be|aspiring)\b", re.I,
)
_NEGATIVE = re.compile(
    r"(?<!\w)(?:no(?: longer)?|not|never|cannot|won't|unsupported|discontinued|excludes?|without|non-)\b|n['’]t\b",
    re.I,
)
# Qualifiers about the assertion itself take precedence over its wording.
# These never establish either membership or nonmembership. A corrected
# listing needs an independently observed, unambiguous current statement.
_RETRACTION = re.compile(
    r"(?:^|[.!?;\n])\s*(?:correction|retraction|erratum|disclaimer)\s*(?:[:.,!]|[-—]\s)|"
    r"(?:^|[.!?;\n])\s*(?:(?:this|that|the|our) )?(?:listing|offer|item|product|service|entry) "
    r"(?:(?:is|was) (?:inactive|no longer (?:active|valid|current))|(?:has )?expired)\b|"
    r"\b(?:it|this|that|these|they) (?:is|are|remains?) (?:only|just|merely) "
    r"(?:an? )?(?:proposals?|plans?|concepts?|illustrations?|examples?)\b|"
    r"(?:^|[.!?;\n])\s*(?:the )?(?:revised|corrected|replacement|superseding) "
    r"(?:listing|offering|product|item|service|description|claim)(?: is\b|[:—])|"
    r"\b(?:unverified|unsubstantiated|"
    r"retracted|withdrawn|discontinued|no longer available|not (?:available|confirmed|verified|offered) yet|"
    r"not yet (?:available|confirmed|verified|offered)|"
    r"not (?:our|the actual) (?:offering|product|item|service)|(?:not|does not) exist yet|"
    r"(?:claim|assertion|statement|description|information|listing|that|this)"
    r" (?:is|was|proved|remains) (?:a |an |actually |expressly |entirely )?(?:incorrect|inaccurate|mistake|false|error|misleading)|"
    r"(?:for|as) (?:an? )?(?:illustration|example|illustrative purposes) only|"
    r"(?:refers to|shows) (?:the |an? )?(?:illustrated )?(?:example|illustration) only|"
    r"(?:actually|instead|in reality)[,: ]+(?:a|an|the) |"
    r"(?:for sale|item (?:sold|for sale)|offering)[ :]+[^.!?;\n]{1,100} only)\b", re.I,
)


# Attach a correction to a statement, not to a product that processes
# errors. This grammar accepts both active and passive withdrawals, including
# terse notes without an auxiliary ("earlier entry rescinded").
_REFERENT = r"(?:line|sentence|statement|description|claim|assertion|listing|entry|information|text|announcement)"
_DEICTIC = r"(?:the|this|that|our|my|its|above|original|prior|previous|earlier|preceding|last|initial|first)"
_REFERENCE = rf"(?:{_DEICTIC} ){{0,2}}{_REFERENT}"
ADVERSE_ASSERTION = (
    r"wrong|erroneous|incorrect|false|invalid|inaccurate|misleading|"
    r"rescinded|superseded|disavowed|disregarded|revoked|invalidated|void|ignored"
)
_WITHDRAWN = re.compile(
    rf"\b(?:(?=^{_REFERENT}\b|(?<=[.!?;:]\s){_REFERENT}\b|{_DEICTIC}\b|{_REFERENT} (?:is|was|has|had)\b)"
    rf"{_REFERENCE} "
    r"(?:(?:is|was|remains|proved|has (?:since )?been|had been|should be|must be|can be|to be) )?"
    r"(?:(?:now|since|formally|officially|entirely|actually) )?"
    r"(?:(?:dismissed|rejected|ruled|marked|declared|found|judged|proven)(?: as| to be)? )?"
    rf"(?:{ADVERSE_ASSERTION}|no longer (?:correct|valid|current)|"
    r"(?:made|issued|entered|posted|published|provided|included) (?:in error|by mistake))|"
    rf"(?:disregard|ignore|retract|rescind|disavow|withdraw|revoke)s? {_REFERENCE}|"
    rf"(?:dismissed|rejected|ruled|marked|declared|found|judged|proven) {_REFERENCE} "
    r"(?:(?:as|to be) )?(?:wrong|erroneous|incorrect|false|invalid|inaccurate|misleading)|"
    r"(?:it|they|this|these|this (?:offer|item|product|service|model)) "
    r"(?:is|are|was|were|has|have)(?: (?:all|now|since|been|officially)){0,4} (?:retired|rescinded|superseded)|"
    r"(?:page|listing|entry|description|text|claim) (?:describes?|refers? to|is about) "
    r"(?:another|a different|an unrelated) (?:[\w'-]+ ){0,2}[\w'’]+['’]s (?:offering|product|service|item))\b",
    re.I,
)


def retracted(text):
    return bool(_RETRACTION.search(text) or _WITHDRAWN.search(" ".join(text.split())))


def assertion_reference(text):
    return bool(re.fullmatch(_REFERENCE, text, re.I))


def relationship(text, subject):
    for role, pattern in _PATTERNS.items():
        match = pattern.search(text)
        if match and not pattern.search(subject):
            # A request for these roles is legitimate. The cue is a veto only
            # when the relationship is incidental to the requested class.
            cues = set(words(match[0])) - {"a", "an", "the", "of", "for", "to", "with", "your", "from"}
            if not cues or not cues <= set(words(subject)):
                return role
    return ""


# A looser cue such as "generator" suffices to defer a label-only decision
# in relationship(). It does not on its own establish that a description
# offers a different product. These stronger patterns inspect the relation.
_SECONDARY = {
    "accessory": (
        r"accessor(?:y|ies)|spare|replacement|(?:compatible|for use|works|used) with|(?:sold|supplied) separately|"
        r"requires? (?:an? |the )?(?:separate|existing)|third.party|another (?:application|company|provider)|"
        r"(?:cover|case|sleeve|part|attachment|adapter)s? for|(?:for|to|with) (?:an?|the|your) existing"
    ),
    "integration": (
        r"integrations?|add.ons?|connect(?:or|s)?|sync(?:s|hroniz\w*)?|(?:plug.in|plugin) (?:for|linking|to)"
    ),
    "creation": (
        r"(?:builds?|creates?|generates?|develops?|makes?) (?:other|your own|their own)\b|"
        r"for (?:\w+ ){0,3}(?:using|building|developing|creating|making|displaying|installing|setting up)|"
        r"train(?:ing)? (?:for|to|course)|build your own|start(?:up|er) (?:kits?|packages?)|"
        r"for (?:builders?|manufacturers?|developers?)|recruit(?:er|ment)|to hire"
    ),
    "reference": (
        r"comparison|comparing|reviews?(?: (?:of|about|on|for|covering)|(?=\s*[:—]))|"
        r"handbooks?|guides? (?:to|for)|tips? (?:on|for|from)|book about|article about|"
        r"archive of|how to|evaluated by|(?:study|studies) of|(?:course|tutorial|workshop)s? (?:on|to|about)|"
        r"(?:documents?|explains?|documenting|explaining) (?:how|whether)"
    ),
}
_SECONDARY_PATTERNS = {role: re.compile(rf"\b(?:{expr})\b", re.I) for role, expr in _SECONDARY.items()}


def secondary_role(text, subject):
    """Check whether a secondary role is incidental to this objective."""
    requested = {term.removesuffix("s") for term in words(subject.replace("-", ""))}
    for role, pattern in _SECONDARY_PATTERNS.items():
        if pattern.search(subject) or _PATTERNS[role].search(subject):
            continue
        for match in pattern.finditer(text):
            cue = words(match[0].replace("-", ""))[0].removesuffix("s")
            if cue in {"for", "with", "to", "using", "from"} or cue not in requested:
                return role
    return ""


def context_veto(note, subject):
    """A separate status or note may qualify a claim but never establish it."""
    if retracted(note):
        return True
    # Extra contents and compatibility can be features of the product.
    # A limitation to a secondary role describes a different offering.
    return bool(re.search(r"\b(?:only|solely|exclusively|merely|just)\b", note, re.I)
                and secondary_role(note, subject))


def status_only(text):
    return bool(_STATUS.search(text))


def has_denial(text):
    return bool(_NEGATIVE.search(text))


def denial_spans(text):
    """Locations of explicit negatives for clause-level scope checks."""
    return _NEGATIVE.finditer(text)


_SUPPLY = re.compile(
    r"^(?:it|this|we|they) (?:(?:only|solely|exclusively) )?"
    r"(?:offers?|sells?|provides?|supply|supplies)\b", re.I,
)


def incompatible_head(description, subject):
    """Detect a competing short identity differing in a requested modifier."""
    target = words(subject)
    observed = words(description.rstrip("."))
    while observed and observed[0] in {"a", "an", "the"}:
        observed.pop(0)
    if not target or not observed:
        return False
    limited = {"only", "solely", "instead", "exclusively"}.intersection(observed)
    if limited and _SUPPLY.match(description):
        return target[-1].removesuffix("s") not in {word.removesuffix("s") for word in observed}
    # A subject followed by a finite verb and a separate object is
    # a clause. Its last noun need not be a competing product name.
    if (not limited and len(observed) >= 3 and observed[1].endswith(("s", "ed"))
            and observed[2] in {"me", "us", "you", "him", "her", "it", "them", "the", "a", "an", "its"}):
        return False
    same_head = observed[-1].removesuffix("s") == target[-1].removesuffix("s")
    # A short alternative noun phrase can contradict a label even when
    # its head is entirely different from the requested class.
    declared = (re.fullmatch(r"\s*(?:a|an|the)\s+[\w '+#-]+\.?\s*", description, re.I)
                and not set(observed) & {"is", "are", "was", "were", "has", "have"})
    return bool((1 < len(observed) == len(target) and observed[:-1] != target[:-1] and same_head)
                or (declared and len(observed) <= 7 and not same_head))


# Availability and presentation alone say nothing about the function. A
# separate description of what the item does can contradict its category,
# even when it never uses an explicit negation or copula.
_PRESENTATION = re.compile(
    r"(?:(?:current|new|latest|standard|special|updated)\s+)?"
    r"(?:(?:edition|version|model|variant)\s+)?"
    r"(?:available|offered|sold|ships?|comes?)(?:\s+now)?"
    r"(?:\s+(?:in|with)\s+(?:\w+\s+){0,3}(?:sizes?|colou?rs?|variants?|editions?|finishes?|formats?))?[.!]?",
    re.I,
)


def label_needs_review(description: str, subject: str) -> bool:
    """An exact semantic label cannot outweigh separate functional evidence.

    Apply only to a category-only positive. Leave literal operations and
    explicit self-identification to their own evidence checks.
    """
    text = " ".join(description.split())
    if not text:
        return False
    if has_denial(text) or status_only(text) or relationship(text, subject) or "?" in text:
        return True
    if text.casefold().rstrip(".") == subject.casefold():
        return False
    return not _PRESENTATION.fullmatch(text)
