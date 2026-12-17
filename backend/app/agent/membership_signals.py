"""Evidence diagnostics for a single catalog entry.

No product vocabulary is maintained here. The request supplies the noun
phrase. Structural cues distinguish an offer from its audience, an object
of creation, an item an accessory fits and an unresolved description.
"""

from dataclasses import dataclass
import math
import re

from .classification import _forms
from .evidence_roles import has_denial, retracted, secondary_role, status_only
from .routing import words


def _pattern(expr):
    return re.compile(rf"\b(?:{expr})\b", re.I)


_NEEDS_DETAIL = _pattern(
    r"ask (?:whether|if|us)|(?:contact|call) [^.!?]{0,45} for|inquire|enquire|not (?:clear|specified|confirmed|described)|"
    r"unspecified|unknown|unclear|uncertain|vary|varies|depend(?:s|ing)? on|to be (?:discussed|decided)|"
    r"could|might|may be|plans? to|expected to|soon|in (?:the )?future|when available|pending|(?:up)?on request|"
    r"would be|subject to (?:approval|completion|conversion)|"
    r"under development|upcoming|pre-?order|(?:starts?|begins?|opens?|launch(?:es)?|available|due) next"
)
# The capability itself may depend on unverified work even when the
# description never names the class. Distinguish this from a present
# capability triggered by an event ("sounds if the level is low").
_PREREQUISITE = _pattern(
    r"(?:subject to|pending|(?:up)?on) (?:approval|authori[sz]ation|completion|funding|conversion|modification)|"
    r"(?:if|after|when|once|unless|provided(?: that)?|subject to) [^.!?;]{0,96}\b"
    r"(?:planned|proposed|future|pending|upcoming|(?:is|are|be|been|gets?) "
    r"(?:completed?|approved|commissioned|funded|secured|converted|upgraded|installed|modified|authori[sz]ed))"
)
_PROMOTIONAL = _pattern(
    r"new|latest|best|modern|trusted|flexible|improve|upgrade|better|smarter|possibilit(?:y|ies)|"
    r"simplif\w*|(?:re)?discover|reimagin\w*|revolution\w*|future|enjoy|opportunities|approach|experience|"
    r"solutions?|assistance|specialists?|options?|information|range|bundle"
)
_CONTRARY = _pattern(
    r"neither|forbids?|denies|disallows?|ineligible|disabled|unavailable|disregarded|rather than|"
    r"instead|without|not permitted|exclusive(?:ly)?|roadmap|except|nowhere|restricted to"
)
_ATTRIBUTED = _pattern(
    r"states?|says?|described|claims?|same|policy|sheet|specifications?|description|accompanying|"
    r"mandates?|forbids?|mandatory|denies|contract|notice|according to|explicitly|requirement"
)
_INCOMPATIBLE = _pattern(r"mandatory|restricted|permanently|conflicts?|instead|incompatible")
_EXCLUSIVE = _pattern(r"only|solely|exclusively|exclusive|restricted to|limited to|reserved for")
_COOFFER = _pattern(
    r"combin(?:es?|ed)(?: [^.!?;]{1,80} with)?|includes?|including|additional|also|plus|built.in|as well as|"
    r"along with|together with|"
    r"for sale|for rent|set of|collection of|selection of|pair of|choice of|range of|variety of|"
    r"supply|supplies|provides?|offering|offers?|sells?|we (?:have|make|supply|sell)"
)
_OTHER = _pattern(
    r"for|from|using|used with|with|about|by|of|to|building|making|integrat\w*|connect\w*|fits?|"
    r"build|author|edit|become|requires?|comparing|servicing|alongside|creating|your own|choosing|teaches|"
    r"review|training|hire|based on|costs?|compared|pay|linking|users of"
)
_MATERIAL = _pattern(r"only|instead|on your own|by (?:the )?(?:customer|client|user)|rather than|[,;] (?:but )?not")
_NEGATED_OBJECT = re.compile(
    r"\b(?:not|no|without|excludes?|excluding|instead of|rather than|no longer|"
    r"(?:never|not|\w+n['’]t) (?:include|offer|supply|provide|sell))"
    r"(?: (?:an?|the|any|actual|our|such)){0,2}$"
)
_WITHDRAWAL = re.compile(
    r"^(?: is| are)? (?:excluded|unavailable|discontinued|"
    r"(?:not|no longer) (?:included|offered|available|provided|supplied|sold))\b"
)
_SCOPE_PREFIX = re.compile(
    r"\b(?:except(?: for)?|excluding|excludes?|no|not (?:intended |available |open )?(?:for|to)|"
    r"closed to|ineligible for|unavailable to|unavailable for)(?: (?:any|the|all))?$"
)
_SCOPE_SUFFIX = re.compile(
    r"^(?:(?:is|are|will be) )?(?:ineligible|excluded|not (?:eligible|allowed|accepted|permitted|covered)|"
    r"may not apply|cannot apply|need not apply)\b"
)
_OWN_OFFER = re.compile(
    r"^(?:we|this(?: (?:product|service|package))?) (?:also |additionally )?"
    r"(?:offers?|sells?|provides?|supply|supplies|includes?)(?: (?:an?|the))?$"
)
_CONNECTIVE = frozenset(
    "a an the as on with for in of which that and or is are be was were has have we to by from at their "
    "your our this its they us it can".split()
)


def _stem(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        return word[:-1]
    return word


def _terms(text):
    return {_stem(w) for w in words(text) if w not in _CONNECTIVE}


def _noun(subject):
    """Accept a grammatical singular/plural change, never a substring."""
    forms = _forms(subject)
    if len(forms) == 1 and not subject.endswith("s"):
        forms.add(subject + ("es" if subject.endswith(("ch", "sh", "x", "z")) else "s"))
    targets = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    return re.compile(rf"(?<![\w+#-])(?:{targets})(?![\w+#-])", re.I)


def _excludes_audience(text, audience):
    if not audience or len(audience) > 160:
        return False
    if _noun("non-" + audience).search(text):
        return True
    for mention in _noun(audience).finditer(text):
        if (_SCOPE_PREFIX.search(text[:mention.start()].rstrip())
                or _SCOPE_SUFFIX.match(text[mention.end():].lstrip())):
            return True
    return False


def _topic_only(text, audience):
    """Discussing a group does not by itself make them eligible recipients."""
    if not audience or len(audience) > 160:
        return False
    references = list(_noun(audience).finditer(text))
    return bool(references and all(re.search(
        r"\b(?:about|concerning|regarding|pertaining to|"
        r"(?:study|studies|history|analysis|portrayals?|investigation|documentation|research|accounts?) (?:on|of|into))"
        r"(?: the)?\s*$", text[:hit.start()],
    ) for hit in references))


def _conditional_identity(text, subject):
    """A condition on the identity differs from an operating condition.

    Compare only the noun phrase ending immediately before the condition.
    An inflected internal head in a qualified request can change number.
    This relaxed comparison can only withhold a decision.
    """
    tokens = [_stem(word) for word in words(subject)]
    if not tokens:
        return False
    for clause in re.split(r"[.!?;]", text):
        for condition in re.finditer(r"\b(?:only )?if\b", clause):
            before = words(clause[:condition.start()])
            if [_stem(word) for word in before[-len(tokens):]] == tokens:
                return True
    return False


def _also_offered(text, noun):
    """A complete second assertion may offer the object of an earlier reference."""
    for sentence in re.split(r"[.!?;]\s+", text):
        match = noun.search(sentence)
        if match and not sentence[match.end():].strip(".! "):
            if _OWN_OFFER.fullmatch(sentence[:match.start()].strip()):
                return True
    return False


def _conflicting(text, denied, mention):
    parts = re.split(r"(?<=[.!?;])\s+|\s+(?:but|however|although)\s+", text, maxsplit=1, flags=re.I)
    if len(parts) < 2:
        return False
    first, second = parts
    incompatible = _INCOMPATIBLE.search(second)
    if (_ATTRIBUTED.search(second) and (denied or incompatible)) or (mention and incompatible and denied):
        return True
    repeated = (_terms(first) & _terms(second)) - {"item", "model", "one", "product", "service"}
    reversed_claim = mention and mention.start() > len(first) and has_denial(first)
    return bool(reversed_claim or (denied and repeated and not _EXCLUSIVE.search(text)))


@dataclass(frozen=True)
class Reading:
    conflict: bool
    needs_detail: bool
    secondary: bool
    excluded: bool
    excluded_audience: bool
    explicit_offer: bool
    audience: str
    features: dict[str, float]


def read(item, subject):
    text = " ".join((item.get("description") or "").casefold().split())
    objective = " ".join((item.get("objective") or "").casefold().split())
    suffix = objective.partition(subject)[2].strip(".,!? ")
    audience = re.split(r"[.!?;,\n]", suffix[4:], maxsplit=1)[0] if suffix.startswith("for ") else ""
    seen = _terms(text)
    missing_scope = bool(_terms(audience) - seen)
    noun = _noun(subject)
    mention = noun.search(text)
    lead = re.split(r"[.!?;]", text[:mention.start()])[-1].strip() if mention else ""
    role = secondary_role(text, subject)
    # In "offers an attachment for X", the preposition is closer to the
    # target than the verb. It changes what is actually being offered.
    offer = max(_COOFFER.finditer(lead), key=lambda m: m.end(), default=None)
    offer_end = offer.end() if offer else 0
    external = bool(_OTHER.search(lead[offer_end:]))
    tail = text[mention.end():] if mention else ""
    has_boundary = re.match(r"$|[.,;:!?]|\s+(?:for|with|that|which|and|or|from|by|to|in|as|including)\b", tail)
    direct = bool(mention and has_boundary and not external and (len(words(lead)) <= 2 or offer_end))
    denied = bool(has_denial(text) or _CONTRARY.search(text))
    excluded = bool(mention and (_NEGATED_OBJECT.search(lead) or _WITHDRAWAL.match(tail)))
    if denied and not mention and not has_denial(subject):
        excluded = bool(_noun("non-" + subject).search(text))
    conditional = "if" in text and _conditional_identity(text, subject)
    incomplete = bool(conditional or _PREREQUISITE.search(text) or "?" in text or status_only(text) or _NEEDS_DETAIL.search(text)
                      or _topic_only(text, audience or subject.partition(" for ")[2]))
    conflict = retracted(text) or _conflicting(text, denied, mention)
    secondary = external or bool(role and not direct and not incomplete)
    weak = bool(_PROMOTIONAL.search(text))
    explicit = bool(direct and offer and not denied and not role and
                    lead[:offer.start()].strip() in {"", "a", "an", "we", "this", "the"} and
                    lead[offer_end:].strip(": ") in {"", "a", "an", "the"} and not tail.strip(".! "))
    if mention and not denied and not incomplete and _also_offered(text, noun):
        secondary = False
        explicit = True
    primary = re.split(r"(?<=[.!?;])\s+", text, maxsplit=1)[0]
    # A denial of an unrelated feature in a different sentence cannot
    # automatically disqualify a direct, affirmative identification.
    denial_signal = bool(denied and (not direct or has_denial(primary)))
    limitation = bool(_MATERIAL.search(primary if direct else text))
    features = {
        "assertion": float(direct),
        "scope_gap": float(missing_scope),
        "denial": float(denial_signal),
        "limited_claim": float(limitation),
        "detail": math.log1p(min(12, (len(seen) + len(words(text))) / 2)),
        "promotional": float(weak),
    }
    excluded_audience = _excludes_audience(text, audience or subject.partition(" for ")[2])
    return Reading(conflict, incomplete, secondary, excluded, excluded_audience, explicit, audience, features)
