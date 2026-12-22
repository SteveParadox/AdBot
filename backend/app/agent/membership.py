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
    r"\b(?:possibly|maybe|might|could|allegedly|whether|proposed|(?:still |only )?a proposal|pending|concept|planned|soon|upcoming|"
    r"future|unavailable|excludes?|discontinued|formerly|reportedly|claimed|claims|rumou?red|if|unless|hypothetical)\b|"
    r"\b(?:used to|not only|not just|not necessarily|not sure|was once|listed as|no longer)\b|\?"
)
_RELATIVE = re.compile(
    r"\b(?:accessor(?:y|ies)|adapters?|attachments?|parts?|components?|replacements?|"
    r"cases?|covers?|cartridges?|refills?|kits?|extensions?|plugins?|integrations?|"
    r"templates?|frameworks?|builders?|connectors?|manuals?|tutorials?|guides?|reviews?|"
    r"straps?|batter(?:y|ies)|chargers?|brush(?:es)?|mounts?|installers?|holders?|portals?|director(?:y|ies)|indexes|workshops?|application forms?|suppliers?|sleeves?|training|repairs?|"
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
    r"available|and|in|from|made|serving|issued|documenting|serves|is not|comes with|works with|"
    r"also|handling|covering|including|measuring|providing|selling|supporting|featuring|operating|provides|offers)\b)"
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
_ROLE_BOUNDS = {"identity": 0.9312, "related": 0.9197, "modified": 0.8957}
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
    r"advertises?|used|uses?|compared|replacement|ready|compatible|style|inspired|explains?|learn|hiring|"
    r"avoids?|companion|seeking|training|practice|dummy|counterfeit|unlike|near|studies|equivalent|plus|"
    r"before|after|during|some|they|we|will|when|where|beyond|under|over|apply|get|how|meet|analysis|"
    r"versus|on|focus|orders?|requests?|requested|ordered|bought|rents?|looking|purchased|features?|"
    r"announces?|selects?|suggests?|appears?|seems?|seeks?|wants?|except|wanted|alleged|potential|either|"
    r"optional|among|alongside|including|without|around|about|beside|through|between|against|within|via|toward|across|throughout|regarding|unlike|connects?|compare|buy|view|discover|browse|selling|sell|find|choose|evaluates?|consider)\b"
)


def _roles(text, name, topic, *, aligned=False):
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
            if relative and relative[0] in {"supplies", "repairs", "covers", "cover", "support"} and after.strip() != relative[0]:
                relative = None
            ancillary = _RELATIVE.search(before) or re.search(r"\b(?:services|software|tools?) for ", before)
            if (ancillary and re.search(r"\b(?:for|of|to|with|about|on) (?:the |an? )?$", before)
                    or _MENTION.search(before) or _ROLE.fullmatch(before) and relative
                    or relative and not _SCOPE.search(before) and not _NEGATIVE.search(before)
                    and _MODIFIER.fullmatch(before[_ROLE.match(before).end():])):
                found.add("related")
            elif (_TAIL.match(after) or aligned and not _RELATIVE.search(after)
                  and re.match(r" (?:[a-z]{3,}(?:s|ing|ed))\b", after)):
                # A typed category and the corresponding nominal subject of
                # a descriptive predicate are two separate observations.
                prefix = _ROLE.match(before)
                modifiers = before[prefix.end():]
                if not modifiers:
                    found.add("identity")
                elif ((prefix[0] or len(modifiers.split()) <= 2 and " " in mention[0])
                      and _MODIFIER.fullmatch(modifiers)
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


def _excluded_only(text, subject, topic):
    """Scope an explicit absence to this type or a required attribute."""
    for part in _CLAUSE.split(text):
        for mention in topic.finditer(part):
            after = part[mention.end():].strip()
            if re.fullmatch(r"(?:(?:is|are) )?(?:not (?:included|provided|sold|offered|supplied)|sold separately)", after):
                return True
            if re.fullmatch(r"(?:we )?(?:offer|sell|provide|supply) no ", part[:mention.start()].lstrip()) and not after:
                return True
    words = subject.split()
    if len(words) < 2 or not _pattern(words[-1]).search(text) or topic.search(text):
        return False
    # A negated attribute on the same kind of item can invalidate an
    # otherwise plausible short description. Do not negate the whole noun
    # when only a more specific subtype has been denied.
    for word in words[:-1]:
        if (len(word) >= 4 and not _pattern(word).search(text)
                and re.search(r"\b(?:non |un)" + re.escape(word) + r" " + _pattern(words[-1]).pattern, text)):
            return True
    return False


def _function(text, name, subject):
    """Recognize action/object alternation in plain agent nouns.

    Only accept an offered function, never a request, a purpose of the
    customer, a modifier, or the function of another named product.
    """
    obj, _, agent = subject.rpartition(" ")
    if not obj or not agent.endswith(("er", "ers")) or re.search(
            r"\b(?:to|or|and|with|in|of|by|for)\b", obj):
        return False
    verb = agent.removesuffix("s")[:-2]
    if len(verb) < 4 or not verb.isalpha():
        return False
    if len(verb) >= 5 and verb[-1] == verb[-2] and verb[-1] not in "ls":
        verb = verb[:-1]
    if name and text.startswith(name + " "):
        text = text[len(name):].lstrip()
    if (_UNCERTAIN.search(text) or _NEGATIVE.search(text) or _RELATIVE.search(text)
            or re.search(r"\b(?:only|instead|versus|claims?|compares?|simulates?|like|except|but)\b", text)):
        return False
    predicate = re.escape(verb) + r"e?s "
    return bool(re.fullmatch(
        r"(?:(?:it|this (?:unit|device|machine|product)) )?" + predicate + r"(?:the )?"
        + _pattern(obj).pattern + r"(?: (?:with|at|using|into|in|on) [^.!?;]{1,100})?[.!]?", text,
    ))


def _inventory_frame(prefix, suffix):
    # A nominal subject may be a strict subset of the actual request.
    # Discard only grammatical inventory wording, never an unknown qualifier.
    return bool(re.fullmatch(
        r"(?:please )?(?:(?:i'm looking for|i (?:need|want|am looking for)|list|show|find|collect|select|give|"
        r"compile|return|provide|identify|gather|inventory|which|what|who|make|select|give) )?(?:me )?(?:all |every )?"
        r"(?:of )?(?:these |those |a |an |the )?(?:(?:complete |full |comprehensive )?(?:list|inventory|catalog) of )?"
        r"(?:(?:catalog )?(?:entries|records|items|ones|listings|products|openings|options|services) )?(?:(?:are|provide|offer|offers) )?(?:for )?",
        prefix + " " if prefix else "",
    ) and re.fullmatch(
        r"(?:(?:shown|listed|sold|available|described) (?:here|below)|(?:in|from|on|among) (?:this|the|these) "
        r"(?:available |same )?"
        r"(?:catalog|directory|entries|listings|list|collection|applications|products|records|options)|"
        r"here|below|for sale|please|itself|identify every qualifying entry)?", suffix,
    ))


# Distinguish a catalog category from a functional request. Scope words,
# quantities and operators must survive matching. Never discard a missing
# substantive requirement just because the category is an exact match.
_FRAME_WORDS = frozenset("""
    a an the that which who where of to for with is are as and at in by on
    it its my their your our these this all every each any me i please
    give list find identify locate collect show select return provide need
    entries listings products items shops services providers businesses
    companies stores technicians customers clients people
""".split())
_NEGATED_OFFER = re.compile(
    r"(?:^|[.,;!] |\bbut |\bwith |\band |\bthere (?:is|are) )(?:we |it |this (?:item|product|service) )?"
    r"(?:do not|does not|cannot|can't|never|no|not|without|is not|are not|"
    r"(?:we )?(?:offer|supply|sell|provide) no) (.+)"
)
_COMPLEX = re.compile(
    r"\b(?:and then|or|must|may|might|except|exclude|without|excluding|avoid|"
    r"no|not|non|under|over|less|more|after|before|until|unless|between|only|"
    r"cheapest|cheaper|best|compare|sort|per|every|each|all of)\b|[\d$%<>]"
)


def _content(text):
    from ..research.requirements import _stem

    return [_stem(word) for word in re.findall(r"\w+", text) if word not in _FRAME_WORDS]


def _qualified_clause(objective, subject, text):
    """Match the complete qualification, including negative operators.

    Metadata identifies the subject. One observed clause must supply all
    remaining terms in order. A companion, add-on or alternate plan cannot
    supply a missing condition. This is narrower than semantic entailment.
    """
    mention = _pattern(subject).search(objective)
    if not mention or not _inventory_frame(objective[:mention.start()].strip(), ""):
        return False
    tail = objective[mention.end():].strip(" .?!")
    scope = re.fullmatch(
        r"(?:(?:that|which|who) (?:let |allow |support )?|with |offering |providing |allowing )(.+)", tail,
    )
    if not scope or re.search(r"\b(?:or|unless|instead|excluding|except|before|after|under|over|than)\b|[\d$%<>]", tail):
        return False
    # Keep relational words such as 'to', 'from' and 'without'. Swapping
    # their roles can reverse an otherwise identical request.
    def sequence(value):
        from ..research.requirements import _stem
        return [_stem(w) for w in re.findall(r"\w+", value) if w not in {"a", "an", "the"}]

    expected = sequence(scope[1])
    if len(set(_content(scope[1]))) < 3 or len(expected) > 12:
        return False
    for part in _CLAUSE.split(text):
        phrase = part.strip()
        if not phrase:
            continue
        if (_SCOPE_REPORT.search(phrase) or re.search(
                r"\b(?:another|separate|different|previous|next|former|companion|add on|competitor|"
                r"premium|upgrade|beta|trial|example|advertised|promised|rumoured|pretend)\b", phrase)):
            continue
        tokens = sequence(phrase)
        # Restrict leading context to the actor, not a different product.
        if any(tokens == lead + expected for lead in ([], ["we"], ["it"], ["we", "offer"], sequence(subject))):
            others = text.replace(phrase, "", 1)
            if not (set(_content(others)) & set(_content(scope[1])) or _NEGATIVE.search(others)
                    or re.search(r"\b(?:however|except|instead|but|actually|unless|requires?)\b", others)):
                return True
    return False


def _context(item, objective, subject, text, aligned, positive):
    """Resolve a bounded, explicitly evidenced capability or its denial."""
    evidence = item.get("description", "")
    if aligned and _qualified_clause(objective, subject, text):
        return _result(item, "explicit_condition", "match", evidence)
    main = _EXCLUDES.split(objective, maxsplit=1)[0]
    tokens = _content(main)
    needed = set(tokens)
    if (len(needed) < 2 or len(tokens) > 12 or not text or _NEGATIVE.search(main)
            or re.search(r"\b(?:or|unless|instead|avoid)\b", main)):
        return _result(item, "constraint")
    # Scope a refusal to a whole requested action or at least two of its
    # substantive words, not an incidental negation of an unrelated option.
    affirmed = denied = False
    subject_words = set(_content(subject))
    common = needed & set(_content(text))
    affirmed_terms = set()
    for clause in _CLAUSE.split(text):
        clause = clause.strip()
        refusal = _NEGATED_OFFER.search(clause)
        if refusal:
            overlap = set(_content(refusal[1])) & needed
            # A denied necessary qualification can defeat an otherwise
            # plausible exact category. Qualify only unambiguous denials.
            first = _content(refusal[1])[:1]
            if ((len(overlap) >= 2 or aligned and first and first[0] in needed - subject_words
                 and len(first[0]) >= 4 and len(common) >= 2) and
                    (aligned or positive or needed <= overlap) and
                    not re.search(r"\b(?:if|when|outside|after|before|unless|only|except|during)\b", refusal[1])):
                denied = True
        elif not _NEGATIVE.search(clause):
            affirmed_terms.update(_content(clause))
            if needed <= set(_content(clause)):
                affirmed = True
    if denied:
        if (needed - subject_words and needed - subject_words <= affirmed_terms
                or re.search(r"\b(?:also|except|optional|alternatively|otherwise)\b", text)):
            return _result(item, "conflict")
        return _result(item, "conflict") if affirmed else _result(item, "denied_action", "nonmatch", evidence)
    if (not (aligned or positive) or _COMPLEX.search(objective) or _NEGATIVE.search(text)
            or _RELATIVE.search(text) or _SCOPE_REPORT.search(text) or _EXCLUDES.search(objective)):
        return _result(item, "constraint")
    # Exact subject metadata can establish the noun, never a missing
    # qualification. Demand an ordered predicate and object in one clause.
    if re.search(r"\b(?:and|at least|at most|exactly|just|here|around|near|within)\b", main):
        return _result(item, "constraint")
    predicate = re.split(r"\b(?:that|which|who)\b", main, maxsplit=1)[-1]
    required = _content(predicate)
    if len(required) < 2 or len(set(required)) < 2:
        return _result(item, "constraint")
    for part in _CLAUSE.split(text):
        words = _content(part)
        if (any(words[i:i+len(required)] == required for i in range(len(words)))
                and needed <= set(words) | subject_words
                and not re.search(r"\b(?:to|for) " + re.escape(predicate.strip()) + r"\b", part)):
            return _result(item, "capability", "match", evidence)
    return _result(item, "constraint")


_SCOPE_REPORT = re.compile(
    r"\b(?:only|instead|requires?|requested|compares?|other|training|wants?|previously|"
    r"competitors?|seeks?|looking for|learn|teaches?|discusses?|describes?|mentions?|"
    r"review|needs?|use with|compatible|for use|alternatives?|suggests?|asks?|"
    r"would|should|used to|wish|unlike|plans?|failed|lacks?|cannot|but)\b"
)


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
    if not subject or _NEGATIVE.search(subject) or re.search(r"\b(?:or|and)\b", subject):
        return _result(item)
    topic = _pattern(subject)
    evidence = fields["description"]
    aligned = label in _forms(subject)
    roles = _roles(text, name, topic, aligned=aligned)
    positive = bool(roles & {"identity", "modified"})
    if (positive and (roles & {"denial", "related"} or _contrary(text, subject))
            or "denial" in roles and aligned):
        return _result(item, "conflict")
    if "denial" in roles and _function(_CLAUSE.split(text, maxsplit=1)[0], name, subject):
        return _result(item, "conflict")
    if roles & {"denial", "related"}:
        return _result(item, "denial" if "denial" in roles else "related", "nonmatch", evidence)
    if not positive and not aligned and _excluded_only(text, subject, topic):
        return _result(item, "excluded_only", "nonmatch", evidence)
    if positive and (re.search(r"\b(?:not (?:included|available|supplied|provided|sold)|sold separately)\b", text)
                     or re.search(r"\bonly\b", text) and _RELATIVE.search(text)):
        return _result(item, "conflict")
    if not positive and not aligned and _deny_scope(text, subject):
        return _result(item, "denied_head", "nonmatch", evidence)
    if objective:
        mention = topic.search(objective)
        if not mention:
            return _context(item, objective, subject, text, aligned, positive)
        prefix = objective[:mention.start()].strip()
        suffix = objective[mention.end():requested.start() if requested else None].strip(" .,!?")
        if not _inventory_frame(prefix, suffix):
            return _context(item, objective, subject, text, aligned, positive)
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
    if _function(text, name, subject):
        return _result(item, "function", "match", evidence)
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
    result = _assess(dict(operation=operation, requested_label=target, subject=target.partition(" that ")[0], objective=target,
                        name=row["name"], description=description, label=label if label in quote else "",
                        tags=[value for value in row.get("topics", ()) if value in quote]))
    if not literal and result["prediction"] == "unknown" and _NEGATIVE.search(_phrase(description)):
        return _result(row, "conflict")
    return result


def membership_conflict(entity, row):
    return observed(entity, row)["method"] in {"conflict", "uncertain", "constraint"}
