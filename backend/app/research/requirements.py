"""Recover explicit factual obligations from the immutable request.

This limited English grammar supplies vetoes for otherwise positive verdicts.
Discovery hints, model-proposed plans and page text are never instructions.
"""
from dataclasses import dataclass
import re
from unicodedata import normalize

from ..agent.cardinality import COUNT_PATTERN, quantity_request
from .ranking import TOKEN


_BOUND = (
    r"(?:(?:at least|no fewer than|(?:a )?minimum of|exactly|up to|at most|no more than|"
    r"(?:a )?maximum of|more than|fewer than|less than|between|from) )?"
    rf"{COUNT_PATTERN}(?:(?: and | to | through | *[-–—] *){COUNT_PATTERN}| or more| or fewer|\+)?"
)
_SOURCE = re.compile(
    r"\b(?:(?:and )?(?:use|using|cite|with|from|across|consult|based on|according to|provide|"
    r"include|supported by|refer to) )?"
    rf"(?:(?P<count>{_BOUND}|multiple|several) )?"
    r"(?P<modifiers>(?:(?:independent|separate|different|distinct|reliable|credible|authoritative|"
    r"primary|official|verified|trusted|public|other) ){0,5})(?P<unit>sources?|references?|citations?)\b",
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
_LEAD = re.compile(
    r"^(?:please )?(?:(?:verify|confirm|determine|tell me|find|give me|show|identify|provide|report)"
    r"(?: the)? )?"
)
_QUESTION = r"(?:what|which|where|who|when|how (?:many|much|long))"
_SPLIT = re.compile(
    rf"(?<=[.!?;])\s+|(?:, ?| (?:and|also|as well as|then) )(?=(?:and )?{_QUESTION}\b)"
    r"| (?:and |and then |then )(?=(?:export|save|download|format|output)\b)"
)
_AUX = r"(?:is|are|do|does|did|was|were|will|have|has|can)"
_REFERENCE = re.compile(r"\b(?:it|its|their|they|there)\b")
_TEMPORAL = re.compile(r"\b(?:day|date|time|year|month)s?\b")
_WIDE = re.compile(r"\b(?:best|better|good|recommend(?:ed)?|suitable|top|compare|comparison|versus|vs)\b")


def normalized(value):
    return " ".join(normalize("NFKC", value).casefold().split())


def _stem(word):
    # English inflections for matching questions and observed predicates.
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) >= 4 and word.endswith("s") and not word.endswith(("us", "is", "ss")):
        word = word[:-1]
    if len(word) >= 6 and word.endswith(("ed", "ing")):
        word = word.removesuffix("ing").removesuffix("ed")
    return word.removesuffix("e") if len(word) >= 4 else word


def terms(text):
    return frozenset(_stem(word) for word in TOKEN.findall(normalized(text)) if word not in _STOP)


def _clean(text):
    """Detach citation instructions without deleting the subject of a question."""
    def remove(match):
        if match["count"] or match["modifiers"] or match[0] != match["unit"] or match["unit"].endswith("s"):
            return " "
        return match[0]
    text = re.sub(r"\b(?:and )?(?:cite (?:the )?source|with source evidence)\b", "", normalized(text))
    text = _SOURCE.sub(remove, text)
    return " ".join(text.split())


def _limits(count, unit):
    if count in {"multiple", "several"}:
        return (2 if count == "multiple" else 3), None, False
    bounds = quantity_request("list " + count + " " + unit)
    if not bounds:
        return 1, None, True
    return bounds["minimum"], bounds["maximum"], bool(bounds.get("unresolved_scope"))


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
            result = _combine(result, "", _limits(count, "sources"))
    return result


def fact_limits(instructions):
    """Keep separately quantified topics apart. Repeated rubrics intersect."""
    topics = {}
    for instruction in instructions:
        text = _clean(instruction)
        bounds = list(_FACT.finditer(text))
        for index, request in enumerate(bounds):
            end = bounds[index+1].start() if index+1 < len(bounds) else len(text)
            rest = re.split(r"[.!?;]|, (?:and )?| (?:and )?(?:cite|using|include|provide|with citations)\b",
                            text[request.end():end], 1)[0].strip()
            match = _TOPIC.match(re.sub(r" (?:and|or|plus)$", "", rest))
            topic = match[1] if match else ""
            limits = _limits(request["count"], "facts")
            topics[topic] = _combine(topics.get(topic), topic, limits)
    return list(topics.values())


@dataclass(frozen=True)
class Facet:
    subject: frozenset[str]
    predicate: frozenset[str]
    temporal: bool = False
    conditional: bool = False
    numeric: bool = False


def _facet(subject, label, question):
    when = question == "when"
    temporal = when or bool(_TEMPORAL.search(label))
    if temporal:
        label = _TEMPORAL.sub("", label)
    return Facet(subject, terms(label), temporal, when, question in {"how many", "how much"})


def _parse(clause, previous):
    text = _LEAD.sub("", clause).strip(" .!?,;")
    lead = re.match(rf"^({_QUESTION})\b *", text)
    question = lead[1] if lead else ""
    if _WIDE.search(text) or _FACT.search(text) or (not lead and text == clause.strip(" .!?,;")):
        return []
    body = re.sub(rf"^(?:{_AUX} )?(?:the )?", "", text[lead.end():] if lead else text)
    if not body or body.startswith(("that ", "whether ")):
        return []
    # Explicit shared subject. Require each coordinated attribute.
    pair = re.match(r"(.+?) (?:of|for) (.+)$", body)
    if pair and question not in {"where", "when"}:
        subject = terms(pair[2]) or previous
        fields = re.split(r" and |, (?:and )?", pair[1])
        return [_facet(subject, label, question) for label in fields]
    if _REFERENCE.search(body) and previous:
        return [_facet(previous, body, question)]
    if not lead:
        return []
    if question in {"what", "who", "which"}:
        verb = re.match(r"^(?P<verb>\w+(?:s|ed)) (?:the )?(?P<subject>.+)", body)
        if verb and not re.match(rf"^{question} {_AUX} ", text):
            return [_facet(terms(verb["subject"]), verb["verb"], question)]
    if (question in {"where", "when", "how much", "how long"} or
            re.match(rf"^{question} (?:do|does|did) ", text) or _TEMPORAL.search(body)):
        remaining = re.sub(rf"\b{_AUX}\b", "", body)
        entity, _, event = remaining.rpartition(" ")
        event = " ".join([event, *_TEMPORAL.findall(entity)])
        return [_facet(terms(_TEMPORAL.sub("", entity)), event, question)]
    return [_facet(terms(body), "", question)]


def facets(instruction, *, context=()):
    """Carry an explicit antecedent into coordinated questions, including split criteria."""
    subject = next((item.subject for item in context if item.subject), frozenset())
    result = []
    for part in _SPLIT.split(_clean(instruction)):
        for facet in _parse(part.removeprefix("and "), subject):
            if facet.subject or facet.predicate or facet.temporal:
                result.append(facet)
                subject = facet.subject or subject
    return list(dict.fromkeys(result))
