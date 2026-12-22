"""Recover explicit factual obligations from the immutable request.

This limited English grammar supplies vetoes for otherwise positive verdicts.
Discovery hints, model-proposed plans and page text are never instructions.
"""
from dataclasses import dataclass, replace
import re
from unicodedata import normalize

from ..agent.cardinality import COUNT_PATTERN, SOURCE_MODIFIERS, count_limits
from .integrity import NUMBER, _FREQUENCY, quantities
from .periods import observation_window, question_clauses
from .ranking import TOKEN
from .statements import OUTCOMES


_BOUND = (
    r"(?:(?:at least|no fewer than|(?:a )?minimum of|exactly|up to|at most|no more than|"
    r"(?:a )?maximum of|more than|fewer than|less than|between|from) )?"
    rf"{COUNT_PATTERN}(?:(?: and | to | through | *[-–—] *){COUNT_PATTERN}| or more| or fewer|\+)?"
)
_SOURCE = re.compile(
    r"\b(?:(?:and )?(?:use|using|cite|with|from|across|consult|based on|according to|provide|"
    r"include|supported by|refer to) )?"
    rf"(?:(?P<count>{_BOUND}|multiple|several) )?"
    rf"(?P<modifiers>{SOURCE_MODIFIERS})(?P<unit>sources?|references?|citations?)\b",
    re.I,
)
_FACT = re.compile(
    rf"\b(?P<count>{_BOUND}) (?:(?:distinct|different|independent|unique|key|verified|important|"
    r"supported|separate|interesting|specific|relevant|additional) ){0,4}(?:facts?|details?)\b",
    re.I,
)
_TOPIC = re.compile(r"^(?:about|on|regarding|concerning|for|of) (.+)")
_STOP = frozenset((
    "a an the me it its their our your my there of to from for and or in on with into by at about than as "
    "are be was were been is has have had does do did can will would should could shall that which "
    "this these those where who what when how if s"
).split())
_CITATION_TRAILER = re.compile(
    r"(?:^|(?<=[?.!]) )(?:please )?(?:cite (?:sources?|references?|(?:the|your|this|that|an?) [\w-]+)"
    r"|(?:include|provide|give) (?:an? |the |your )?(?:citations?|sources?|references?))[.!]?$", re.I,
)
_ATTRIBUTE = r"(?:include|specify|state|mention|supply|give(?: me)?|show|provide|report)"
_SUPPLEMENT = re.compile(rf"^(?:please )?{_ATTRIBUTE} (.+)")
_FOLLOW_UP = re.compile(
    rf"(?<=\?) (?:please |also ){{0,2}}{_ATTRIBUTE} (?:the|its|their|whether|if|why|when|where)"
    r"(?: (?!and\b|or\b|then\b|to\b)[\w-]+){1,6}[.!]?$", re.I,
)
_INQUIRY = (rf"(?:verify|confirm|determine|check|tell me|find(?: out)?|{_ATTRIBUTE}|identify|"
            r"calculate|review|examine|investigate|look up|retrieve|return(?! to\b)|quote|"
            r"i(?: (?:need|want|would like)|['’]d like) to (?:know|find out|learn))")
_LEAD = re.compile(rf"^(?:please )?(?:{_INQUIRY}(?: the)? )?")
_DIMENSION = {"tall": "height", "high": "height", "wide": "width", "deep": "depth"}
_QUESTION = rf"(?:what|which|where|who|when|how (?:many|much|long|soon|{'|'.join(_DIMENSION)}))"
_AUX = r"(?:is|are|do|does|did|was|were|will|have|has|can)"
_SPLIT = re.compile(
    rf"(?<=[.!?;])\s+|(?:,? (?:and )?(?:then|next|afterwards|finally) |, )(?=(?:please )?{_INQUIRY} )"
    rf"|(?:, ?| (?:and|also|as well as|then) )(?=(?:and )?(?:{_QUESTION}|why|{_AUX})\b)"
    rf"|(?:, *(?:and )?| and )(?=(?:also |please ){{0,2}}{_ATTRIBUTE} )"
    r"| (?:and |and then |then )(?=(?:export|save|download|format|output)\b)"
)
_REFERENCE = re.compile(r"\b(?:it|its|their|they|there)\b")
_TEMPORAL = re.compile(r"\b(?:day|date|time|year|month)s?\b")
_WIDE = re.compile(r"\b(?:best|better|good|recommend(?:ed)?|suitable|top|compare|comparison|versus|vs)\b")
_COMPARE = re.compile(r"\b(?:compare|comparison|differences? between|versus|vs|differ from|stack up against)\b", re.I)
_BINARY = re.compile(
    rf"^(?:(?P<aux>{_AUX})|(?:check|verify|confirm|determine|find out|tell me|{_ATTRIBUTE}) "
    r"(?:whether|if|that)) (?P<body>.+)"
)
_DESCRIPTION = re.compile(r"^(?:describe|outline|summari[sz]e|explain|tell me (?:more )?about|research) (.+)")
_SUMMARY = r"(?:(?:main|key|core|general|brief|notable|important) )?(?:overview|summary|description|features?|characteristics?|details?|facts?|information)"
_ACTIVITY = r"(?:operations?|functions?|activities|capabilities|purpose)"
_ANTECEDENT = re.compile(r"^(?:it|its|they|their|that|this|these|those)\b")
_OUTPUT = re.compile(r"^(?:an? )?(?:prompts?|template|draft|example|report|summary|response|answer|evidence|links?)\b")
_RULE = re.compile(r"^(.+) (?:polic(?:y|ies)|rules?|terms?|conditions?|restrictions?)$")
_INTERVAL = dict(reversed([(unit, adjective) for adjective, unit in _FREQUENCY.items()]))
_RATE_POSITION = re.compile(rf"\bper ({'|'.join(_INTERVAL)})\b")
_PRICE_WORD = re.compile(r"\b(?:price|cost)s?\b")
_INITIALS = re.compile(r"(?<![\w.])((?:[^\W\d_]\.){1,8}[^\W\d_])\.(?=\s|$|[?!])")
_DETERMINER = re.compile(r"^(?:the|an?|my|your|our|their) ")
_DELIVERABLE = re.compile(r"\b(?:lists?|catalogs?|sets?|collections?|reports?|examples?|templates?|"
                          r"drafts?|summaries|tables?|records?|datasets?|forms?|pages?|screens?|tabs?|carts?)\b")


def question_text(objective):
    """Detach one closed citation phrase for routing and question parsing only.

    Retain counted requirements, conjunctions and additional operations. All
    policy, permission and source-count checks use the original objective.
    """
    return _CITATION_TRAILER.sub("", " ".join(objective.split()))


def leading_question(text):
    """Identify the route of a question with one short read-only supplement."""
    return _FOLLOW_UP.sub("", text)


def normalized(value):
    return " ".join(normalize("NFKC", value).casefold().split())


def join_initials(text):
    """Keep dotted initials together without swallowing a subsequent request."""
    def replace(match):
        following = text[match.end():match.end() + 60].lstrip()
        if re.match(rf"(?:please |{_INQUIRY} |{_QUESTION} |why )", following, re.I):
            return match[0]
        return match[1]

    return _INITIALS.sub(replace, text)


def ordered_subject(text):
    """Unstemmed identity, including meaningful symbols and model numbers."""
    label = normalized(text).replace("’", "'").strip('"“”')
    return tuple(_DETERMINER.sub("", join_initials(label)).split())


def _stem(word):
    # English inflections for matching questions and observed predicates.
    if len(word) > 4 and word.endswith(("ies", "ied")):
        return word[:-3] + "y"
    if len(word) >= 4 and word.endswith("s") and not word.endswith(("us", "is", "ss")):
        word = word[:-1]
    if len(word) >= 6 and word.endswith(("ed", "ing")):
        word = word.removesuffix("ing").removesuffix("ed")
    return word.removesuffix("e") if len(word) >= 4 else word


def terms(text):
    return frozenset(_stem(word) for word in TOKEN.findall(normalized(text)) if word not in _STOP)


def proposition(words):
    """Keep the order of actors in a closed question, independent of polarity."""
    return tuple(_stem(word) for word in words if word not in _STOP and word not in {"not", "never"})


def factual_text(text):
    """Detach citation instructions without deleting the subject of a question."""
    def remove(match):
        if match["count"] or match["modifiers"] or match[0] != match["unit"] or match["unit"].endswith("s"):
            return " "
        return match[0]
    text = re.sub(r"^(?:please )?(?:(?:can|could|will|would) you (?:please )?)?", "", normalized(question_text(text)))
    text = re.sub(r"\b(?:and )?(?:cite (?:the )?source|with source evidence)\b", "", text)
    text = _SOURCE.sub(remove, text)
    return " ".join(text.split())


@dataclass(frozen=True)
class Limit:
    topic: str
    minimum: int
    maximum: int | None
    unresolved: bool


def _combine(before, topic, limits):
    low, high, ambiguous = limits
    if before:
        low = max(low, before.minimum)
        if before.maximum is not None:
            high = min(high, before.maximum) if high is not None else before.maximum
        ambiguous |= before.unresolved
    return Limit(topic, low, high, ambiguous or high is not None and high < low)


def source_limit(instructions):
    result = None
    for text in instructions:
        for request in _SOURCE.finditer(normalized(text)):
            count = request["count"]
            if not count:
                if request["unit"].endswith("s") and re.search(
                        r"\b(?:independent|different|distinct|separate)\b", request["modifiers"]):
                    count = "multiple"
                else:
                    continue
            if count in {"multiple", "several"}:
                limits = (2 if count == "multiple" else 3), None, False
            else:
                limits = count_limits(count)
            result = _combine(result, "", limits)
    return result


def citation_qualifier(instructions):
    """A later question cannot turn an initial source inventory into a citation hint."""
    if not source_limit(instructions):
        return False
    text = normalized(instructions[0])
    first = next((hit.start() for hit in _SOURCE.finditer(text) if hit["count"]), len(text))
    prefix = text[:first]
    if re.fullmatch(r"(?:an? |the )?(?:list|inventory|collection|set|table) of", _LEAD.sub("", prefix).strip()):
        return False
    return bool(facets(prefix) or _FACT.search(prefix))


def fact_limits(instructions):
    """Keep separately quantified topics apart. Repeated rubrics intersect."""
    topics = {}
    for instruction in instructions:
        text = factual_text(instruction)
        bounds = list(_FACT.finditer(text))
        for index, request in enumerate(bounds):
            end = bounds[index+1].start() if index+1 < len(bounds) else len(text)
            rest = re.split(r"[.!?;]|, (?:and )?| (?:and )?(?:cite|using|include|provide|with citations)\b",
                            text[request.end():end], 1)[0].strip()
            match = _TOPIC.match(re.sub(r" (?:and|or|plus)$", "", rest))
            topic = match[1].removeprefix("the ") if match else ""
            limits = count_limits(request["count"])
            topics[topic] = _combine(topics.get(topic), topic, limits)
    return list(topics.values())


@dataclass(frozen=True)
class Facet:
    subject: frozenset[str]
    predicate: frozenset[str]
    temporal: bool = False
    conditional: bool = False
    numeric: bool = False
    kind: str = "detail"
    order: tuple[str, ...] = ()
    auxiliary: str = ""
    amounts: frozenset = frozenset()
    status: tuple = ()
    parent: frozenset[str] = frozenset()
    subject_order: tuple[str, ...] = ()
    property_order: tuple[str, ...] = ()
    period: str | None = ""


def _facet(subject, label, question, auxiliary=""):
    if question in {"what", "which", ""}:
        if rule := _RULE.fullmatch(label):
            return Facet(subject, terms(rule[1]), kind="policy")
        if re.fullmatch(_SUMMARY, label):
            return Facet(subject, frozenset())
        if re.fullmatch(_ACTIVITY, label):
            return Facet(subject, frozenset(), kind="activity")
        if label == "definition":
            return Facet(subject, frozenset(), kind="definition")
    when = question in {"when", "how soon"}
    precision = _TEMPORAL.search(label)
    temporal = when or bool(_TEMPORAL.search(label))
    if temporal:
        label = _TEMPORAL.sub("", label)
    kind = {"where": "location", "how many": "count"}.get(question, "detail")
    if precision and question in {"what", "which", ""}:
        kind = precision[0].removesuffix("s")
    return Facet(subject, terms(label), temporal, when, question in {"how many", "how much"},
                 kind=kind, auxiliary=auxiliary, property_order=ordered_subject(label) if kind == "detail" else ())


def _scope(phrase, previous, kind="detail", auxiliary=""):
    subject = terms(phrase)
    ref = _ANTECEDENT.match(phrase)
    if ref:
        subject = terms(phrase[ref.end():]) | previous
    order = ()
    amounts = frozenset()
    status = ()
    if kind == "proposition":
        words = TOKEN.findall(phrase)
        order = proposition(words)
        subject -= {"not", "never"}
        states = [word for word in words if word in OUTCOMES]
        if auxiliary in {"is", "are", "was", "were"} and len(states) == 1:
            status = (*OUTCOMES[states[0]], states[0])
            subject -= terms(states[0])
        if NUMBER.search(phrase):
            amounts = frozenset(quantities(phrase))
    if not subject or (ref and not previous) or (kind == "proposition" and not status and len(subject) < 2):
        return Facet(frozenset(), frozenset(), kind="unresolved")
    return Facet(subject, frozenset(), kind=kind, order=order, auxiliary=auxiliary, amounts=amounts, status=status)


def _broad(clause, previous):
    """Recover subjects in requests that do not name a single answer field."""
    text = clause.strip(" .!?,;").removeprefix("please ")
    if text.startswith("do not "):
        return []  # An instruction limiting behavior is not a factual claim.
    if match := _BINARY.match(text):
        auxiliary = match["aux"]
        if not auxiliary and (embedded := re.search(r"\b(is|are|was|were|will|can)\b", match["body"])):
            auxiliary = embedded[1]
        return [_scope(match["body"], previous, "proposition", auxiliary or "")]
    if re.fullmatch(r"(?:explain|provide|give) (?:the )?(?:evidence|reasons?|basis|justification) "
                    r"(?:for|behind) (?:the )?(?:ranking|order|recommendation)", text):
        return [Facet(frozenset(), frozenset(), kind="reason")]
    if match := re.fullmatch(r"(?:research |identify |find )?which (?:function|method|routine|operator) "
                             r"(returns|computes|produces|calculates) (?:the |an? )?(.+)", text):
        return [Facet(terms(match[2]), terms(match[1]), kind="output", order=tuple(match[2].split()))]
    if match := re.fullmatch(rf"(?:research |identify |find )?which \w+ ((?!{_AUX}\b)\w+(?:s|ed) .+)", text):
        # The answer supplies the name. The stated operation and object
        # must appear in the selected assertion and its own evidence.
        return [_scope(match[1], previous)]
    if match := re.fullmatch(rf"(?:(?:explain|tell me|determine|{_ATTRIBUTE}) )?why(?: (.*))?", text):
        return [_scope(match[1] or "", previous, "reason")]
    if match := re.fullmatch(r"(?:explain )?how (?:(?:does|do) )?(.+) (?:work|operate|function)s?", text):
        return [_scope(match[1], previous, "activity")]
    if match := re.fullmatch(r"what (?:can|does) (.+) do", text):
        return [_scope(match[1], previous, "activity")]
    if match := re.fullmatch(rf"what (?:is|are) (.+)['’]s {_SUMMARY}", text):
        return [_scope(match[1], previous)]
    if previous and (supplement := _SUPPLEMENT.fullmatch(text)):
        # "What is the price of X? Include the weight and color." All
        # three answers must be about X. A named owner is parsed below.
        body = re.sub(rf"^(?:an? |the )?{_SUMMARY} (?:of|on|about) (?=(?:its|their) )", "", supplement[1])
        if (not _OUTPUT.match(body) and not re.search(r"\b(?:of|for|at|whether|if)\b", body)
                and not re.match(rf"(?:{_QUESTION}|why|{_AUX})\b", body)):
            return [_facet(previous, re.sub(r"^(?:the|its|their) ", "", field), "")
                    for field in re.split(r" and |, (?:and )?", body)]
    description = _DESCRIPTION.match(text)
    phrase = description[1] if description else _LEAD.sub("", text)
    phrase = re.sub(r"^(?:a|an|the) ", "", phrase)
    if match := re.fullmatch(rf"(?:{_ACTIVITY} of (.+)|(.+)['’]s {_ACTIVITY})", phrase):
        return [_scope(match[1] or match[2], previous, "activity")]
    if match := re.fullmatch(rf"{_SUMMARY} (?:of|on|about|for) (.+)", phrase):
        phrase = match[1]
    elif not description:
        return []
    return [_scope(part, previous) for part in re.split(r", *(?:and )?| (?:and|as well as) ", phrase)]


def _parse(clause, previous):
    if broad := _broad(clause, previous):
        return broad
    text = _LEAD.sub("", clause).strip(" .!?,;")
    lead = re.match(rf"^({_QUESTION})\b *", text)
    question = lead[1] if lead else ""
    if _WIDE.search(text):
        return []
    if not lead and text == clause.strip(" .!?,;"):
        # A syntactically explicit question with no recognized answer
        # field still needs grounded topical evidence.
        return [_scope(text, previous)] if clause.endswith("?") else []
    body = re.sub(rf"^(?:{_AUX} )?(?:the )?", "", text[lead.end():] if lead else text)
    if not body or body.startswith(("that ", "whether ")):
        return [_scope("", previous)] if clause.endswith("?") else []
    # Keep an explicit rate on the price, whether it follows the property
    # or its owner. Never turn the denominator into an event or a name.
    interval = ""
    if _PRICE_WORD.search(body) and (rate := _RATE_POSITION.search(body)):
        if not _RATE_POSITION.search(body, rate.end()):
            interval = _INTERVAL[rate[1]] + " "
            body = " ".join((body[:rate.start()] + body[rate.end():]).split())
    if question == "how much" and (measure := re.fullmatch(r"(.+) (cost|weigh)s?", body)):
        attribute = "weight" if measure[2] == "weigh" else interval + "cost"
        return [_with_name(_facet(terms(measure[1]), attribute, question), measure[1])]
    if question.startswith("how ") and question[4:] in _DIMENSION:
        return [_with_name(_facet(terms(body), _DIMENSION[question[4:]], question), body)]
    # Explicit shared subject. Require each coordinated attribute.
    if question in {"what", "which"}:
        event = re.fullmatch(rf"(year|month|date|time|day(?: of (?:the )?week)?) ({_AUX}) (.+) (\w+)", body)
        if event:
            field = _facet(terms(event[3]), event[4] + " " + event[1].split()[0], question, event[2])
            return [_with_name(field, event[3])]
    if question == "how many":
        count = re.match(r"(.+?) (?:do|does|did|are|is|were|was) (.+)$", body)
        if count:
            return [Facet(terms(count[2]) or previous, terms(count[1]), numeric=True, kind="count", parent=previous)]
    pair = re.match(r"(.+?) (?:of|for|at) (.+)$", body)
    possessive = re.fullmatch(r"(.+)['’]s (.+)", body) if not pair else None
    if (pair or possessive) and question not in {"where", "when"}:
        actor, properties = (pair[2], pair[1]) if pair else possessive.groups()
        subject = terms(actor) or previous
        fields = re.split(r" and |, (?:and )?", properties)
        requested = []
        for label in fields:
            if interval and _PRICE_WORD.search(label):
                label = interval + label
            field = _facet(subject, label, question)
            requested.append(field if _REFERENCE.search(_DETERMINER.sub("", actor)) else _with_name(field, actor))
        return requested
    if _REFERENCE.search(body) and previous:
        return [_facet(previous, body, question)]
    if not lead:
        return [] if _OUTPUT.match(body) else [_scope(body, previous)]
    if question in {"what", "who", "which"}:
        verb = re.match(r"^(?P<verb>\w+(?:s|ed)) (?:the )?(?P<subject>.+)", body)
        if verb and not re.match(rf"^{question} {_AUX} ", text):
            return [_facet(terms(verb["subject"]), verb["verb"], question)]
    if (question in {"where", "when", "how much", "how long", "how soon"} or
            re.match(rf"^{question} (?:do|does|did) ", text) or _TEMPORAL.search(body)):
        remaining = re.sub(rf"\b{_AUX}\b", "", body)
        entity, _, event = remaining.rpartition(" ")
        event = " ".join([event, *_TEMPORAL.findall(entity)])
        auxiliary = re.match(rf"^{question} ({_AUX})\b", text)
        entity = _TEMPORAL.sub("", entity).strip()
        field = _facet(terms(entity), event, question, auxiliary[1] if auxiliary else "")
        return [_with_name(field, entity) if field.temporal else field]
    return [_facet(terms(body), "", question)]


def _with_name(facet, phrase):
    return replace(facet, subject_order=ordered_subject(phrase))


def answer_required(instruction):
    """Require concrete requested facts even inside action-oriented work.

    A workflow can mix navigation, factual lookups and output instructions.
    Collection and output checks remain with their typed validators.
    """
    if re.search(r"\?(?:\s|$)", instruction):
        return True
    for part in _SPLIT.split(factual_text(instruction)):
        clause = re.sub(r"^(?:and )?(?:please )?(?:also )?", "", part)
        if re.match(rf"^(?:{_QUESTION}|why) ", clause):
            return True
        if not re.match(rf"^{_INQUIRY} ", clause):
            continue
        label = re.split(r" (?:of|for|at) ", _LEAD.sub("", clause), maxsplit=1)[0]
        if _DELIVERABLE.search(label) and not re.search(r"['’]s ", label):
            continue
        if any(f.subject and (f.predicate or f.temporal) for f in _parse(clause, frozenset())):
            return True
    return False


def facets(instruction, *, context=()):
    """Carry an explicit antecedent into coordinated questions, including split criteria."""
    subject = next((item.subject for item in context if item.subject), frozenset())
    result = []
    parts = question_clauses(_SPLIT.split(join_initials(factual_text(instruction))))
    for index, part in enumerate(parts):
        part = re.sub(r"^(?:and )?(?:please )?(?:also )?", "", part)
        if _CITATION_TRAILER.fullmatch(part):
            continue
        if _FACT.search(part):
            # Counts have their own grader. A single quantified topic can
            # also be the subject of the next clause's "its" or "their".
            topics = fact_limits([part])
            subject = terms(topics[0].topic) if len(topics) == 1 else frozenset()
            continue
        # In "when and where ...?" the two questions share the entire
        # event, including its subject, tense and predicate. Require both.
        if part in {"when", "where"} and index + 1 < len(parts):
            second, _, event = parts[index + 1].partition(" ")
            if second in {"when", "where"} and event:
                part = f"{part} {event}"
        period, clause = observation_window(part)
        if period is None:
            result.append(Facet(frozenset(), frozenset(), kind="unresolved"))
            continue
        tense = re.match(rf"^{_QUESTION} ({_AUX})\b", _LEAD.sub("", clause))
        parsed = _parse(clause, subject)
        if period != "" and not any(f.subject_order and f.kind == "detail" for f in parsed):
            # Keep the event, count and comparison parsers' own temporal
            # constraints. Only a named detail binds a measurement window.
            parsed = _parse(part, subject) if not part.endswith(clause) else parsed
        for facet in parsed:
            if facet.kind == "detail" and facet.subject_order:
                facet = replace(facet, period=period, auxiliary=tense[1] if tense else facet.auxiliary)
            if facet.subject or facet.predicate or facet.temporal or facet.kind in {"unresolved", "reason"}:
                result.append(facet)
                subject = facet.subject or subject
    return list(dict.fromkeys(result))


def comparison_facets(objective, criteria):
    """Use the existing discovery parser for the literal comparison matrix."""
    if not _COMPARE.search(objective):
        return []
    from ..agent.research import comparison_dimensions, comparison_entities

    requested = factual_text(objective).strip(" .")
    subjects = [terms(name) for name in comparison_entities(requested)]
    fields = comparison_dimensions(requested, criteria)
    if len(set(subjects)) < 2 or not all(subjects):
        return [Facet(frozenset(), frozenset(), kind="unresolved")]
    return [_facet(subject, field, "") for subject in subjects for field in fields or [""]]
