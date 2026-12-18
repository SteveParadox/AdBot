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
# The clause after a recipient or host can describe a separate actor.
# Keep this distinction even if that actor uses a different inflection or
# mentions only part of the request.
_DEPENDENT = re.compile(
    r"\b(?:(?:for|with|by) (?:(?:a|an|the|your|their) )?(?:"
    r"(?:separate|existing|external|third-party|another)|use (?:in|by|on|with))|"
    r"(?:that|which) [\w'-]+s into|"
    r"(?:for|by) (?:[\w'-]+ ){0,2}[\w'-]+(?<![sui])s (?:who|whose|that|(?:on )?[\w'-]+ing))\b"
)
_UNANSWERED = re.compile(
    r"(?:^|[.!?;] )(?:please )?(?:ask|inquire|enquire|contact|call|check) [^.!?;]{0,48}"
    r"\b(?:who|what|which|where|how|whether|about|if|to discuss)\b"
)
_CURRENT_OFFER = _pattern(r"offers?|includes?|provides?|sell(?:s)?|suppl(?:y|ies)")
_DATED = _pattern(
    r"(?:\w{3,}ed|was|were) (?:[\w'-]+ ){0,2}(?:in|during|until|before) [12]\d{3}"
)
_PROPOSED = _pattern(
    r"on (?:[\w'-]+ ){0,2}roadmap|proposed for|under consideration|set to launch|planned for"
)
_PRESENT = _pattern(r"now|at present|currently|current|today")
_DISTANCE = _pattern(r"(?:(?:kilo)?met(?:er|re)s?|miles?|km|mi|yds?|yards?)(?: away)? from")
_IRREALIS = _pattern(r"may|might|will|would|if|unless|could|planned|proposed|used to|pending")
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


def _availability(text, subject):
    """Identify present claims separately from proposals and past launches.

    A plan alone establishes neither verdict. A different current activity
    can justify rejection on the full evidence. A match needs independent
    support for the requested activity in a present statement.
    """
    proposed = bool(_PROPOSED.search(text))
    if not proposed and not _DATED.search(text):
        return "ordinary"
    terms, noun = _terms(subject), _noun(subject)
    present = False
    for clause in re.split(r"[.!?;]|\b(?:but|however|whereas)\b", text):
        if _DATED.search(clause):
            proposed |= bool(terms & _terms(clause))
        elif not (_PROPOSED.search(clause) or _IRREALIS.search(clause) or has_denial(clause)):
            # A repeated reference in a question or a dependent phrase
            # does not make the requested offering current.
            mention = noun.search(clause)
            if (mention and _OWN_OFFER.fullmatch(clause[:mention.start()].strip())
                    and not clause[mention.end():].strip()):
                return "ordinary"
            present |= bool(_CURRENT_OFFER.search(clause) or _PRESENT.search(clause))
    if not present:
        return "unresolved"
    return "pending" if proposed else "ordinary"


def recipient_missing(text, subject, audience):
    """An unsupported recipient cannot disprove an otherwise stated identity.

    Only the initial offer can establish the broader category here. Reject
    lexical overlap in an incidental clause, an exclusion or a different
    recipient claim. This check can only defer, never assert membership.
    """
    core = _terms(subject.partition(" for ")[0])
    audience_terms = _terms(audience)
    text = " ".join(text.casefold().split())
    if not core or not audience_terms or audience_terms & _terms(text) or has_denial(text):
        return False
    primary = re.split(r"[.!?;]|\b(?:about|by|from|for|on|of|to|using|with)\b", text, maxsplit=1)[0]
    return core <= _terms(primary)


def _other_actor(text, subject):
    """Does all the shared evidence concern a user or host of this item?"""
    if _DEPENDENT.search(subject):
        return False
    sought = _terms(subject)
    for match in _DEPENDENT.finditer(text):
        before = text[:match.start()]
        if not _terms(before) or sought & _terms(before):
            continue
        complement = text[match.end():]
        clause, *rest = re.split(r"[.!?;]|\b(?:but|also|however)\b", complement, maxsplit=1)
        if rest and sought & _terms(rest[0]):
            continue
        if len(sought & _terms(clause)) >= 2 or _noun(subject).search(clause):
            return True
    return False


def _needs_detail(text):
    for clue in _NEEDS_DETAIL.finditer(text):
        # A current offer can be delivered on demand. Do not infer a
        # present offer from an open question or an unfulfilled condition.
        if clue[0] in {"on request", "upon request"}:
            lead = re.split(r"[.!?;]", text[:clue.start()])[-1]
            if _CURRENT_OFFER.search(lead) and not _IRREALIS.search(lead) and not has_denial(lead):
                continue
        # A prediction about an uncertain event can itself be a present
        # capability. Uncertainty about deployment still vetoes the claim.
        if clue[0] in {"could", "might", "expected to"} and _EVENT.search(text[:clue.start()]):
            continue
        return True
    return False


def principal_offer(text, subject):
    """Challenge a reference that appears only in a dependent noun phrase.

    The subject of the first assertion can differ from what it is for.
    A purpose clause or a second independent offer can describe an actual
    function. Keep the whole text in those cases. A shorter phrase can
    only dispute an assessment made against the complete observation.
    """
    first, *rest = re.split(r"(?<=[.!?;])\s+", text, maxsplit=1)
    terms = _terms(subject)
    if rest and (_COOFFER.search(rest[0]) or terms & _terms(rest[0])):
        return ""
    link = re.search(r"\bfor (?:use (?:in|on|with) )?", first, re.I)
    if not link:
        return ""
    principal = re.sub(r",\s*[\w'-]+ed$", "", first[:link.start()].rstrip())
    dependent = first[link.end():].strip(" .;").casefold()
    if not _terms(principal) or terms & _terms(principal) or not terms & _terms(dependent):
        return ""
    if link[0].casefold() == "for " and (
        len(_forms(dependent)) < 2 or re.match(r"^[\w'-]+ing\b", dependent)
    ):
        return ""
    return principal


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
    # Shared pieces of unrelated hyphenated words are not repeated claims.
    repeated = (_terms(first) & _terms(second)) - {"item", "model", "one", "product", "service"}
    for part in (first, second):
        repeated &= {_stem(value) for value in re.findall(r"[\w'-]+", part)}
    reversed_claim = mention and mention.start() > len(first) and has_denial(first)
    if (mention and not secondary and repeated & _terms(mention[0])
            and has_denial(second) and _EXCLUSIVE.search(second)):
        return True
    if secondary and not direct and _NOT_SUPPLIED.search(second):
        # An accessory fitting a separate object and an explicit exclusion
        # of that object reinforce one another.
        return False
    return bool(reversed_claim or (denied and repeated and not _EXCLUSIVE.search(text)))


_CONDITION = re.compile(r"(?:^| )(without|near) (.+?)(?= (?:without|near|for) |[.!?;,]|$)")


def _requirements(objective, subject):
    """Extract conditions without shortening the subject used for inference."""
    # A relative pronoun must attach to this occurrence of the subject.
    # A new question can begin with the same word. Preserve sentence
    # boundaries here, while retaining standalone recipient fragments.
    span = re.search(rf"(?<!\w){re.escape(subject)}(?!\w)", objective) if subject else None
    suffix = objective[span.end():].lstrip(" ,") if span else ""
    relative = re.match(r"^(?:that|which|who) ([^.!?;\n]+)", suffix)
    fragment = suffix.lstrip(".!?; ")
    if fragment.startswith(("for ", "without ", "near ")):
        fragment = re.split(r"[.!?;,]", fragment, maxsplit=1)[0]
    else:
        fragment = ""
    audiences = []
    for phrase in (subject, fragment):
        value = (" " + phrase).partition(" for ")[2]
        if value:
            audiences.append(re.split(r" (?:without|near) ", value, maxsplit=1)[0])
    target = (subject + " " + fragment).strip()
    conditions = tuple((m[1], m[2].strip()) for m in _CONDITION.finditer(target))
    return tuple(dict.fromkeys(audiences)), relative[1] if relative else "", conditions


def _unbounded_distance(text, conditions):
    # A stated distance supplies no cutoff for a qualitative proximity
    # requirement. Withhold a positive while allowing independent exclusion.
    for relation, value in conditions:
        if relation == "near" and value and len(value) <= 160:
            location = _noun(value)
            if any(location.match(text[marker.end():].lstrip()) for marker in _DISTANCE.finditer(text)):
                return True
    return False


def _required(text, exception):
    # A declaration of necessity conflicts with an explicit omission.
    noun = _noun(re.sub(r"^(?:a|an|the|any) ", "", exception))
    for clause in re.split(r"[.!?;]", text):
        for match in noun.finditer(clause):
            before = clause[:match.start()].rstrip()
            if not has_denial(before) and (
                re.search(r"\b(?:requires?|only with)(?: (?:a|an|the))?$", before)
                or re.match(r"^(?: is| are)? (?:required|mandatory|compulsory)\b", clause[match.end():])
            ):
                return True
    return False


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
    conditions: tuple[tuple[str, str], ...]
    unbounded_distance: bool
    pending: bool
    features: dict[str, float]


def read(item, subject):
    text = " ".join((item.get("description") or "").casefold().split())
    objective = " ".join((item.get("objective") or "").casefold().split())
    subject = " ".join(subject.casefold().split())
    audiences, requirement, conditions = _requirements(objective, subject)
    seen = _terms(text)
    missing = [value for value in audiences if value in {"me", "us"} or _terms(value) - seen]
    audience = next(iter(missing or audiences), "")
    missing_scope = bool(requirement or missing or conditions)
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
        r"$|[.,;:!?]|\s+(?:for|with|that|which|and|or|from|by|to|in|as|including|combined|included|together|"
        r"works? with|connects? to|integrates? with|fits? (?:on|into))\b",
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
    if not direct and (missing_scope or _terms(subject) - seen) and _UNANSWERED.search(text):
        incomplete = True
    if len(conditions) + bool(requirement) + bool(audience) > 2 or any(
        not value or len(value) > 160 for _, value in conditions
    ):
        incomplete = True
    unbounded_distance = _unbounded_distance(text, conditions)
    availability = _availability(text, subject)
    incomplete = incomplete or availability == "unresolved"
    pending = availability == "pending"
    secondary = external or bool(not direct and not incomplete and (role or _other_actor(text, subject)))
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
        "scope_gap": float(missing_scope or pending),
        "denial": float(denial_signal),
        "limited_claim": float(limitation),
        "detail": math.log1p(min(12, (len(seen) + len(words(text))) / 2)),
        "promotional": float(weak),
    }
    excluded_audience = any(_excludes_audience(text, value) for value in audiences)
    for relation, value in conditions:
        if relation == "without" and len(value) <= 160 and _required(text, value):
            if "without " + value in text:
                conflict = True
            else:
                excluded = True
    return Reading(conflict, incomplete, secondary, excluded, excluded_audience, explicit, audience, requirement,
                   conditions, unbounded_distance, pending, features)
