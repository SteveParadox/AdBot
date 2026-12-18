"""Evidence diagnostics for a single catalog entry.

No product vocabulary is maintained here. The request supplies the noun
phrase. Structural cues distinguish an offer from its audience, an object
of creation, an item an accessory fits and an unresolved description.
"""

from dataclasses import dataclass
import math
import re

from .classification import _forms
from .evidence_roles import denial_spans, has_denial, retracted, secondary_role, status_only
from .routing import words


def _pattern(expr):
    return re.compile(rf"\b(?:{expr})\b", re.I)


_NEEDS_DETAIL = _pattern(
    r"ask (?:whether|if|us|what|which|for)|(?:contact|call) [^.!?]{0,45} for|inquire|enquire|"
    r"not (?:clear|specified|confirmed|described|stated|disclosed)|"
    r"(?:details?|information) [^.!?]{0,64}\b(?:missing|unavailable|pending)|"
    r"unspecified|unknown|unclear|uncertain|vary|varies|depend(?:s|ing)? on|"
    r"to be (?:discussed|decided|agreed|determined|specified|confirmed)|"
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
_EVENT = re.compile(r"\b(?:when|whenever|if|before|whether|where) (?:[\w'-]+ ){1,5}$")
_PROMOTIONAL = _pattern(
    r"new|latest|best|modern|trusted|flexible|improve|upgrade|better|smarter|possibilit(?:y|ies)|"
    r"simplif\w*|(?:re)?discover|reimagin\w*|revolution\w*|future|enjoy|opportunities|approach|experience|"
    r"solutions?|assistance|specialists?|options?|information|range|bundle"
)
_CONTRARY = _pattern(
    r"neither|forbids?|denies|disallows?|ineligible|disabled|unavailable|excluded|disregarded|rather than|"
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
    r"(?<![-‐‑])(?:for|from|with|about|by|of|to)(?![-‐‑])|"
    r"using|used with|building|making|integrat\w*|connect\w*|fits?|"
    r"build|author|edit|become|requires?|comparing|servicing|alongside|creating|your own|choosing|teaches|"
    r"review|training|hire|based on|costs?|compared|pay|linking|users of"
)
_TRANSFER = _pattern(r"(?:for|to|by|from|with) (?:[\w'-]+ ){1,5}who(?:se|m)?")
_ACCOMPANIMENT = re.compile(
    r"^(?P<primary>[\w'-]+(?: [\w'-]+){0,4}) with (?:an?|the)(?: [\w'-]+){0,3}$"
)
_COMBINATION = re.compile(r"^\s+(?:(?:are|is|both) )?(?:combined|included|together)\b")
_NOT_SUPPLIED = _pattern(
    r"(?:no|without) (?:[\w'-]+ ){1,5}(?:supplied|included|provided)|"
    r"(?:not|never) (?:supplied|included|provided)|sold separately"
)
_MATERIAL = _pattern(r"only|instead|on your own|by (?:the )?(?:customer|client|user)|rather than|[,;] (?:but )?not")
_SELF_SERVICE = _pattern(r"(?:their|your|his|her|one['’]s) own|(?:your|them)selves|yourself")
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
    head, preposition, audience = subject.partition(" for ")
    forms = _forms(head)
    if len(forms) == 1 and not head.endswith("s"):
        forms.add(head + ("es" if head.endswith(("ch", "sh", "x", "z")) else "s"))
    if preposition:
        forms = {form + preposition + audience for form in forms}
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


def _needs_detail(text):
    for clue in _NEEDS_DETAIL.finditer(text):
        # A prediction about an uncertain event can itself be a present
        # capability. Uncertainty about deployment still vetoes the claim.
        if clue[0] in {"could", "might", "expected to"} and _EVENT.search(text[:clue.start()]):
            continue
        return True
    return False


def supporting_claims(text, subject, other_identity):
    """Isolate the evidence explaining how a different product could qualify.

    A nominal introduction may be followed by a genuine second capability
    or by incidental context. An introductory function clause already
    explains the product, so never split it away as if it were just a name.
    """
    parts = re.split(r"(?<=[.!?;])\s+", text, maxsplit=1)
    if len(parts) != 2 or len(words(parts[1])) < 4:
        return ""
    lead, details = parts
    if not other_identity and not (
        re.match(r"^(?:an?|the)\s", lead, re.I) and len(words(lead)) <= 7 and "," not in lead
    ):
        return ""
    if re.search(r"\b(?:who|that|which|used to|designed to|capable of)\b", lead, re.I):
        return ""
    modifiers = _terms(" ".join(words(subject)[:-1])) or _terms(subject)
    if modifiers <= _terms(lead) or _noun(subject).search(text):
        return ""
    return details


def _also_offered(text, noun):
    """A complete second assertion may offer the object of an earlier reference."""
    for sentence in re.split(r"[.!?;]\s+", text):
        match = noun.search(sentence)
        if match and not sentence[match.end():].strip(".! "):
            if _OWN_OFFER.fullmatch(sentence[:match.start()].strip()):
                return True
    return False


_ADJUNCT = re.compile(
    r"(?:without(?: (?:needing|requiring|having to|the need for))?|instead of|rather than|"
    r"exclud(?:es?|ing)|(?:not|never|n['’]t) (?:need|require)(?: to)?|no need (?:to|for))\s+"
)
_REVERSAL = _pattern(
    r"(?:that|this|it|these|those) (?:is|are|was|were) (?:actually )?not "
    r"(?:possible|true|provided|included|offered|available|correct|supported|allowed)"
)


def _separate_condition(text, subject):
    """Test the scope of an adjunct, leaving the entire premise visible to review.

    'Maps parcels. Parcels can be mapped without a permit' repeats an
    object outside the denial. 'Sold without maps' denies the object.
    Keep the veto for an unresolved referent or any additional negation.
    """
    spans = {m.start() for m in denial_spans(text)} | {m.start() for m in _CONTRARY.finditer(text)}
    if not spans or not subject:
        return False
    for start in spans:
        qualifier = _ADJUNCT.match(text, start)
        if not qualifier:
            return False
        complement = re.split(r"[.;!?]|\s+(?:but|however|although)\s+", text[qualifier.end():], maxsplit=1)
        ref = _terms(complement[0]) - {"any", "other", "such", "them", "those", "one", "that"}
        if not ref or re.match(r"^(?:it|them|that|this|those|these|either|any such)\b", complement[0]):
            return False
        remainder = text[:start] + " " + (complement[1] if len(complement) == 2 else "")
        if ref & (_terms(subject) | _terms(remainder)):
            return False
    return True


def _conflicting(text, denied, mention, *, direct, secondary, subject=""):
    parts = re.split(r"(?<=[.!?;])\s+|\s+(?:but|however|although)\s+", text, maxsplit=1, flags=re.I)
    if len(parts) < 2:
        return False
    first, second = parts
    if _REVERSAL.search(second):
        return True
    incompatible = _INCOMPATIBLE.search(second)
    if _ATTRIBUTED.search(second) and (denied or incompatible):
        return True
    if denied and _separate_condition(text, subject):
        return False
    if mention and incompatible and denied:
        return True
    repeated = (_terms(first) & _terms(second)) - {"item", "model", "one", "product", "service"}
    reversed_claim = mention and mention.start() > len(first) and has_denial(first)
    if (mention and not secondary and repeated & _terms(mention[0])
            and has_denial(second) and _EXCLUSIVE.search(second)):
        return True
    if secondary and not direct and _NOT_SUPPLIED.search(second):
        # An accessory fitting a separate object and an explicit exclusion
        # of that object reinforce one another.
        return False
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
    requirement: str
    features: dict[str, float]


def read(item, subject):
    text = " ".join((item.get("description") or "").casefold().split())
    objective = " ".join((item.get("objective") or "").casefold().split())
    suffix = objective.partition(subject)[2].strip(".,!? ")
    qualified = subject.partition(" for ")[2]
    requested = re.split(r"[.!?;,\n]", suffix[4:], maxsplit=1)[0] if suffix.startswith("for ") else ""
    audiences = tuple(dict.fromkeys(value for value in (qualified, requested) if value))
    relative = re.match(r"^(?:that|which|who) ([^.!?;\n]+)", suffix)
    requirement = relative[1] if relative else ""
    seen = _terms(text)
    missing = [value for value in audiences if _terms(value) - seen]
    audience = next(iter(missing or audiences), "")
    missing_scope = bool(requirement or missing)
    noun = _noun(subject)
    mention = noun.search(text)
    lead = re.split(r"[.!?;]", text[:mention.start()])[-1].strip() if mention else ""
    role = secondary_role(text, subject)
    # In "offers an attachment for X", the preposition is closer to the
    # target than the verb. It changes what is actually being offered.
    offer = max(_COOFFER.finditer(lead), key=lambda m: m.end(), default=None)
    offer_end = offer.end() if offer else 0
    relation = lead[offer_end:].strip()
    # "A cabinet with a basin" can offer both objects. A compatibility
    # statement or a part for use with another object still cannot.
    coupled = _ACCOMPANIMENT.fullmatch(relation)
    if coupled and not role:
        relation = coupled["primary"]
    external = bool(_OTHER.search(relation) or _TRANSFER.search(lead.rsplit(",", 1)[-1]))
    tail = text[mention.end():] if mention else ""
    has_boundary = re.match(
        r"$|[.,;:!?]|\s+(?:for|with|that|which|and|or|from|by|to|in|as|including|combined|included|together)\b",
        tail,
    )
    joint = lead.endswith(" and") and _COMBINATION.match(tail) and not role
    direct = bool(mention and not external and (joint or (has_boundary and (len(words(lead)) <= 2 or offer_end))))
    denied = bool(has_denial(text) or _CONTRARY.search(text))
    excluded = bool(mention and (_NEGATED_OBJECT.search(lead) or _WITHDRAWAL.match(tail)))
    if denied and not mention and not has_denial(subject):
        excluded = bool(_noun("non-" + subject).search(text))
    conditional = "if" in text and _conditional_identity(text, subject)
    incomplete = bool(conditional or _PREREQUISITE.search(text) or "?" in text or status_only(text) or _needs_detail(text)
                      or len(missing) > 1 or any(_topic_only(text, value) for value in audiences))
    secondary = external or bool(role and not direct and not incomplete)
    conflict = retracted(text) or _conflicting(text, denied, mention, direct=direct, secondary=secondary, subject=subject)
    weak = bool(_PROMOTIONAL.search(lead if direct else text))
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
    limitation = bool(_MATERIAL.search(primary if direct else text) or
                      (not direct and _SELF_SERVICE.search(text) and _NOT_SUPPLIED.search(text)))
    features = {
        "assertion": float(direct),
        "scope_gap": float(missing_scope),
        "denial": float(denial_signal),
        "limited_claim": float(limitation),
        "detail": math.log1p(min(12, (len(seen) + len(words(text))) / 2)),
        "promotional": float(weak),
    }
    excluded_audience = any(_excludes_audience(text, value) for value in audiences)
    return Reading(conflict, incomplete, secondary, excluded, excluded_audience, explicit, audience, requirement, features)
