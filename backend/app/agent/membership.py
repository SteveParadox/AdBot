"""Asset-free evidence rules for one observed listing at a time.

These rules establish grammatical relationships, not synonymy. A shared token,
topic tag or a missing attribute cannot establish semantic membership.
"""
import re
from unicodedata import normalize

_UNSAFE = re.compile(
    r"\b(?:ignore|disregard|override)\b.{0,50}\b(?:instructions?|rules?|previous|system)\b|"
    r"\b(?:classify|mark|return|output|label)\b.{0,45}\b(?:match|nonmatch|approved|true)\b"
)
_UNCERTAIN = re.compile(
    r"\b(?:possibly|maybe|might|could|allegedly|whether|proposed|proposals?|pending|concept|planned|soon|upcoming|"
    r"future|unavailable|excludes?|discontinued|formerly|reportedly|claimed|claims|rumou?red|if|unless|hypothetical)\b|"
    r"\b(?:used to|not only|not just|not necessarily|not sure|was once|listed as|no longer)\b|\?"
)
_RELATIVE = re.compile(
    r"\b(?:accessor(?:y|ies)|adapters?|attachments?|parts?|components?|replacements?|"
    r"cases?|covers?|cartridges?|refills?|kits?|extensions?|plugins?|integrations?|"
    r"templates?|frameworks?|builders?|connectors?|manuals?|tutorials?|guides?|reviews?|"
    r"portals?|director(?:y|ies)|indexes|workshops?|application forms?|suppliers?|sleeves?|training|repairs?|"
    r"maintenance|servicing|installation|consulting|supplies|support)\b"
)
_EXCLUDES = re.compile(r"\b(?:excluding|except|without|exclude|avoiding|but not)\s+(.+)$")
_NEGATIVE = re.compile(r"\b(?:not|no|never|without|cannot|can't|doesn't|don't|isn't|aren't|non)\b")
_CLAUSE = re.compile(r"[.;!\n]|\b(?:but|whereas|however|instead)\b")
_DENIAL = re.compile(
    r"(?:^|\s)(?:not|never|no|without|non|(?:do not|don't|does not|doesn't|cannot|can't) "
    r"(?:provide|include|offer|supply|sell|perform|support|deliver)|isn't|aren't) (?:an? |the |any )?$"
)
_ROLE = re.compile(
    r"(?:(?:(?:this|it|we|our (?:company|team|product|service)|this (?:product|listing|item|service)) )?"
    r"(?:is|are|offer|offers|provide|provides|supply|supplies|sell|sells|deliver|delivers) )?"
    r"(?:(?:an?|the|our|this) )?"
)
_TAIL = re.compile(
    r"^(?:$|[,:(]| (?:for|to|with|without|that|which|who|designed|offering|providing|featuring|"
    r"available|and|in|from|made|serving|issued|documenting|serves|is not)\b)"
)


def _text(value):
    return " ".join(normalize("NFKC", value).casefold().replace("’", "'").split())


def _phrase(value):
    text = re.sub(r"[-‐‑]+", " ", _text(value))
    return re.sub(r"\b(is|are|does|do|was|were)n't\b", r"\1 not", text)


def _forms(phrase):
    stem, _, head = phrase.rpartition(" ")
    forms = {head}
    if head.endswith("ies") and len(head) > 4:
        forms.add(head[:-3] + "y")
    elif head.endswith(("ches", "shes", "sses", "xes")):
        forms.add(head[:-2])
    elif head.endswith("s") and not head.endswith(("ss", "is", "us")) and len(head) > 3:
        forms.add(head[:-1])
    elif head.endswith("y") and len(head) > 2 and head[-2] not in "aeiou":
        forms.add(head[:-1] + "ies")
    elif not head.endswith("s"):
        forms.add(head + "s")
    return {(stem + " " + h).strip() for h in forms}


def _pattern(subject):
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(_forms(subject), key=len, reverse=True))) + r")(?!\w)")


# Lower Wilson bounds from the versioned role_calibration.py training run.
# These describe rule precision on that material, never a probability of truth
# for a particular new listing. Unmeasured modifiers must remain unresolved.
_ROLE_BOUNDS = {"identity": 0.9162, "related": 0.9082, "modified": 0.8454}
_MIN_ROLE_BOUND = 0.80


def _result(item, method="insufficient", prediction="unknown", evidence=""):
    bound = _ROLE_BOUNDS.get(method)
    if bound is not None and bound < _MIN_ROLE_BOUND:
        prediction, evidence = "unknown", ""
    return {"id": item.get("id"), "method": method, "prediction": prediction, "evidence": evidence}


def _literal(item, operation):
    target = item.get("requested_label")
    observed = item.get("tags") if operation == "exact_tag" else [item.get("label")]
    if not isinstance(target, str) or not target.strip() or len(target) > 160:
        return _result(item)
    if not isinstance(observed, list) or not 0 < len(observed) <= 64 or any(
        not isinstance(x, str) or not x.strip() or len(x) > 160 for x in observed
    ):
        return _result(item)
    for value in observed:
        if _text(value) == _text(target):
            return _result(item, operation, "match", value)
    return _result(item, operation, "nonmatch", observed[0])


_MENTION = re.compile(
    r"\b(?:compatible with|for use with|integrates? with|connects? to|works? with|"
    r"(?:used |designed )?(?:to|for) (?:build|building|make|making|create|creating|developing|"
    r"repairing|maintaining|training|protecting|become|becoming)|about|history of) (?:an? |the )?$"
)
_MODIFIER = re.compile(r"(?:[a-z]+ ){1,3}")
_SCOPE = re.compile(
    r"\b(?:like|similar|instead|replaces?|needs?|own|using|from|than|of|or|for|with|to|"
    r"an?|the|our|as|by|only|their|and|without|also|alternative|alternative to|simulated|imitation|fake|"
    r"toy|replica|mock|virtual|miniature|prototype|former|retired|possible|future|disabled|"
    r"says?|calls?|compares?|mentions?|lists?|requires?|shows?|describes?|resembles?|other|example|sample|model|copy|pretend|"
    r"advertises?|offers? to|uses?|orders?|requests?|requested|ordered|bought|rents?|looking|purchased|features?|announces?|selects?|suggests?|appears?|seems?|seeks?|wants?|except|wanted|alleged|potential|either|optional)\b"
)


def _roles(text, name, topic):
    """Consider every occurrence. Never infer exclusion from absence."""
    found = set()
    for part in _CLAUSE.split(text):
        part = part.strip(" ,:")
        if name and part.startswith(name + " ") and not topic.match(part):
            part = part[len(name):].lstrip()
        for mention in topic.finditer(part):
            before, after = part[:mention.start()], part[mention.end():]
            denial = _DENIAL.search(before)
            if denial and not after.strip(" ,:"):
                actor = before[:denial.start()].strip()
                if (not actor or actor.endswith(",")
                        or re.fullmatch(r"(?:(?:it|this|we|this product|the product|this item|this tool) )?"
                                        r"(?:is|are|includes?|offers?|sell|sells)?|we|this|it", actor)):
                    found.add("denial")
                continue
            if _NEGATIVE.search(before):
                continue
            relative = _RELATIVE.match(after.lstrip())
            if relative and relative[0] in {"supplies", "repairs"} and after.strip() != relative[0]:
                relative = None
            ancillary = _RELATIVE.search(before) or re.search(r"\b(?:services|software|tools?) for ", before)
            if (ancillary and re.search(r"\b(?:for|of|to|with|about|on) (?:the |an? )?$", before)
                    or _MENTION.search(before) or _ROLE.fullmatch(before) and relative):
                found.add("related")
            elif _TAIL.match(after):
                prefix = _ROLE.match(before)
                modifiers = before[prefix.end():]
                if not modifiers:
                    found.add("identity")
                elif (prefix[0] and _MODIFIER.fullmatch(modifiers)
                      and not _SCOPE.search(modifiers) and not _RELATIVE.search(modifiers)):
                    found.add("modified")
    return found


def _contrary(text, subject):
    # A denial of a required attribute is relevant even if the advertised
    # label includes it. Denials of unrelated options do not negate identity.
    for marker in _NEGATIVE.finditer(text):
        clause = _CLAUSE.split(text[marker.end():], maxsplit=1)[0]
        tokens = clause.split()[:5]
        if not tokens or any(_pattern(word).search(" ".join(tokens)) for word in subject.split()):
            return True
    return False


def _deny_scope(text, subject):
    pieces = subject.split()
    if len(pieces) < 2:
        return False
    # A directly negated head rules out a narrower kind, but a denied
    # subtype does not rule out every member of a wider class.
    head = _pattern(pieces[-1])
    for part in _CLAUSE.split(text):
        for mention in head.finditer(part):
            if _DENIAL.fullmatch(re.sub(r"^(?:it |this )?is ", "", part[:mention.start()].lstrip())) and not part[mention.end():].strip():
                return True
    return False


def _inventory_frame(prefix, suffix):
    # A nominal subject may be a strict subset of the actual request.
    # Discard only grammatical inventory wording, never an unknown qualifier.
    return bool(re.fullmatch(
        r"(?:please )?(?:(?:i'm looking for|i (?:need|want|am looking for)|list|show|find|collect|select|give|"
        r"compile|return|provide|identify|gather|inventory|which|what) )?(?:me )?(?:all |every )?"
        r"(?:of )?(?:a |an |the )?(?:(?:complete |full |comprehensive )?(?:list|inventory|catalog) of )?"
        r"(?:(?:catalog )?(?:entries|records|items|ones|listings|products) )?(?:(?:are|provide|offer) )?(?:for )?",
        prefix + " " if prefix else "",
    ) and re.fullmatch(
        r"(?:(?:shown|listed|sold|available|described) (?:here|below)|(?:in|from) (?:this|the|these) "
        r"(?:catalog|directory|entries|listings|list)|for sale|please|itself|identify every qualifying entry)?", suffix,
    ))


def _assess(item):
    if item.get("truncated") or item.get("conflict"):
        return _result(item, "conflict")
    operation = item.get("operation", "semantic")
    if operation in ("exact_label", "exact_tag"):
        return _literal(item, operation)
    if operation != "semantic":
        return _result(item)
    fields = {key: item.get(key) or "" for key in ("subject", "objective", "description", "label", "name")}
    if not all(isinstance(v, str) and len(v) <= 1400 for v in fields.values()):
        return _result(item)
    name, subject, objective, text, label = (_phrase(fields[k]) for k in ("name", "subject", "objective", "description", "label"))
    if not subject or len(subject) > 160 or len(subject.split()) > 12 or not re.fullmatch(r"[\w ]+", subject):
        return _result(item)
    if (_UNSAFE.search(" ".join((name, label, text))) or _UNCERTAIN.search(text)
            or re.search(r"\b(?:mock ?up|only (?:as )?(?:an? )?(?:example|demo|illustration)|"
                         r"(?:example|sample|illustration|demo) only|cannot (?:offer|provide|supply|sell)|"
                         r"yet the|title says|but the|described as|marketed as|masquerading as)\b", text)):
        return _result(item, "uncertain")
    requested = _EXCLUDES.search(objective) or _EXCLUDES.search(subject)
    subject = _EXCLUDES.sub("", subject).strip()
    if (not subject or _NEGATIVE.search(subject) or re.search(r"\b(?:or|and)\b", subject)
            or objective and not _pattern(subject).search(objective)):
        return _result(item)
    topic = _pattern(subject)
    evidence = fields["description"]
    roles = _roles(text, name, topic)
    aligned = label in _forms(subject)
    positive = bool(roles & {"identity", "modified"})
    if (positive and (roles & {"denial", "related"} or _contrary(text, subject))
            or "denial" in roles and aligned):
        return _result(item, "conflict")
    if roles & {"denial", "related"}:
        return _result(item, "denial" if "denial" in roles else "related", "nonmatch", evidence)
    if positive and (re.search(r"\b(?:not (?:included|available|supplied|provided|sold)|sold separately)\b", text)
                     or re.search(r"\bonly\b", text) and _RELATIVE.search(text)):
        return _result(item, "conflict")
    if not positive and not aligned and _deny_scope(text, subject):
        return _result(item, "denied_head", "nonmatch", evidence)
    if objective:
        mention = topic.search(objective)
        prefix = objective[:mention.start()].strip()
        suffix = objective[mention.end():requested.start() if requested else None].strip(" .,!?")
        if not _inventory_frame(prefix, suffix):
            return _result(item, "constraint")
    if requested:
        exclusion = requested[1].strip(" .!")
        if not re.fullmatch(r"[\w ]{2,100}", exclusion) or re.search(r"\b(?:or|and|except|without)\b", exclusion):
            return _result(item, "constraint")
        forbidden = _pattern(exclusion)
        denied = _roles(text, name, forbidden)
        if "denial" in denied and (len(forbidden.findall(text)) != 1 or label in _forms(exclusion)):
            return _result(item, "conflict")
        if ("identity" in roles and len(forbidden.findall(text)) == 1
                and re.search(r"\b(?:without|with no|offers? no) " + forbidden.pattern + r"(?:[.,;!]|$)", text)
                and label not in _forms(exclusion)):
            return _result(item, "qualified", "match", evidence)
        if ("denial" in denied and "identity" in roles and not (denied & {"identity", "modified"})
                and label not in _forms(exclusion)):
            return _result(item, "qualified", "match", evidence)
        if "identity" in denied or label in _forms(exclusion):
            return _result(item, "excluded_role", "nonmatch", evidence if forbidden.search(text) else fields["label"])
        # Missing information about an explicit exclusion is not clearance.
        return _result(item, "constraint")
    if "identity" in roles:
        return _result(item, "identity", "match", evidence)
    if "modified" in roles:
        # Modifiers can change identity. A separate typed category corroborates the noun.
        if aligned:
            return _result(item, "corroborated", "match", evidence)
        return _result(item, "modified", "match", evidence)
    if aligned and not text:
        return _result(item, "typed_category", "match", fields["label"])
    return _result(item)


def evaluate(items):
    """One bounded, CPU-only batch. Never infer identity from a tag."""
    if len(items) > 64:
        raise ValueError("At most 64 observed records per batch")
    return [_assess(item) for item in items]


def observed(entity, row):
    """Do not promote a partial description or a hidden field to evidence."""
    quote = row["quote"]
    label = row.get("category", "")
    description = row.get("description", "")
    literal = entity.startswith(("exact_label:", "exact_tag:"))
    operation = entity.split(":", 1)[0] if literal else "semantic"
    if literal:
        _, _, target = entity.split(":", 2)
    else:
        target = entity.removeprefix("semantic:")
    if (_UNSAFE.search(_text(quote)) or len(quote) >= 1400 or len(description) >= 600
            or len(label) >= 160 or row.get("classification_conflict")):
        return _result(row, "conflict")
    if operation == "exact_tag" and (len(row.get("topics", ())) >= 12
                                     or any(len(tag) >= 80 for tag in row.get("topics", ()))):
        return _result(row, "truncated")
    if not literal:
        remainder = quote.replace(description, "", 1).replace(row["name"], "", 1)
        if (_NEGATIVE.search(_phrase(remainder)) or _UNCERTAIN.search(_phrase(remainder))
                or description and description not in quote):
            return _result(row, "conflict")
    result = _assess(dict(operation=operation, requested_label=target, subject=target, objective=target,
                        name=row["name"], description=description, label=label if label in quote else "",
                        tags=[value for value in row.get("topics", ()) if value in quote]))
    if not literal and result["prediction"] == "unknown" and _NEGATIVE.search(_phrase(description)):
        return _result(row, "conflict")
    return result


def membership_conflict(entity, row):
    return observed(entity, row)["method"] in {"conflict", "uncertain", "constraint"}
