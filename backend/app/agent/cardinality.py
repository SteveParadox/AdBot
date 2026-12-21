"""Conservative English record cardinalities from the immutable user contract.

Do not infer a target from a page total, a proposed plan or a model response.
One row budget cannot verify two separately quantified classes.
"""
from dataclasses import dataclass
import re
from unicodedata import normalize

from ..research.integrity import UNITS
from ..research.periods import calendar_adjunct


_SMALL = {word: i for i, word in enumerate((
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split())}
_TENS = dict(twenty=20, thirty=30, forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90)
_UNIT = "(?:" + "|".join(word for word, n in _SMALL.items() if 0 < n < 10) + ")"
_SUB = "(?:" + "|".join(_TENS) + ")"
_SUB = rf"(?:{_SUB}(?:[ -]{_UNIT})?|{'|'.join(_SMALL)})"
_GROUP = rf"(?:(?:{_UNIT}|a) hundred(?: (?:and )?{_SUB})?|{_SUB})"
COUNT_PATTERN = rf"(?:\d{{1,3}}(?:,\d{{3}})+|\d{{1,12}}|{_GROUP} thousand(?: (?:and )?{_GROUP})?|{_GROUP})\b"
SOURCE_MODIFIERS = (
    r"(?:(?:independent|separate|different|distinct|reliable|credible|authoritative|"
    r"primary|official|verified|trusted|public|other) ){0,5}"
)
_REQUEST = re.compile(
    r"(?:\b(?P<verb>list|collect|identify|extract|return|show|gather|find|provide|give|locate|compile|include|"
    r"verify|retrieve|obtain|supply|enumerate|contain|contains|comprise|require|deliver|output|what are|which are)\s+|"
    r"(?P<also>\b(?:and|or|plus|but) |[,;] )|(?P<start>^))"
    r"(?:me )?(?:(?:a |the )?(?:list|names?|details?|addresses?|contact (?:information|details)) (?:of|for) )?"
    r"(?:(?:a|the|all) )?(?:(?:first|top|best|next) )?"
    r"(?:(?P<op>at least|no fewer than|a minimum of|minimum of|exactly|up to|at most|no more than|"
    r"a maximum of|maximum of|more than|fewer than|less than|between|from) )?"
    rf"(?P<value>{COUNT_PATTERN})(?!\.\d)"
)
_RANGE = re.compile(rf"(?: (and|to|through) | *[-–—] *)(?P<value>{COUNT_PATTERN})")
_SUFFIX = re.compile(r"(?: or (more|fewer|less)\b|\+)")
_ALTERNATE = re.compile(rf" (?:or|and) {COUNT_PATTERN}")
_ROW_ATTACHMENT = r"(?:with|having|including|containing)"
_DISTRIBUTED = re.compile(
    rf"\b(?:each {_ROW_ATTACHMENT}|per (?:\w+ )?|from|across) "
    rf"(?:(?:exactly|at least|at most) )?{COUNT_PATTERN} +{SOURCE_MODIFIERS}(\w+)"
)
_MEASURE = re.compile(
    r"(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?|percent|am|pm|km|kg|miles?|meters?|"
    r"dollars?|euros?|usd|gbp|eur|times?)\b"
)
_TERMINATOR = re.compile(
    r"\b(?:in|on|about|regarding|from|by|at|where|under|over|within|with|who|whose|that|which|and|but|or|plus|to|"
    r"for|across|based|located|including|excluding|using|near|per|each|every)\b|[.!?,;:]"
)
_GROUP_CUE = rf"(?:per|every|each(?! {_ROW_ATTACHMENT} ))"
_GROUP_PREFIX = re.compile(
    rf"(?:^|[.!?;] )(?:please )?(?:(?:for|in|from|within|at|on|across|by|near) )?{_GROUP_CUE} [^,.;!?:]{{1,100}}[,:]?$"
)
_GROUP_QUOTA = re.compile(rf"\b{_GROUP_CUE} (?=\w)")
_OUTPUT_START = re.compile(
    r"(?:, (?:and )?| and | then )(?=(?:include|show|return|provide|give|prepare|draft|compose|"
    r"write|create|cite|report|verify|display|supply|generate|output|identify) )"
)
_PRICE_BASIS = re.compile(
    r"(?:\b(?:priced|billed|charged|quoted|prices?|costs?|fees?|rates?)(?: (?:at|of|is))?(?: \d+(?:\.\d+)?)?"
    r"|[$£€]\d+(?:\.\d+)?)$"
)
_DENOMINATOR = re.compile(r"(?:unit|item|person|user|seat|gram|kilogram|litre|liter)s?\b")
# Keep countable nouns out of scalar predicates. Supplement the shared
# measurement grammar with named SI derived units. Scale words alone do
# not say what is being counted.
_SCALAR_UNIT = (
    rf"(?!(?:thousand|million|billion|trillion)\b)(?:{UNITS}|"
    r"(?:radian|steradian|newton|pascal|joule|coulomb|volt|farad|ohm|weber|tesla|"
    r"lumen|becquerel|gray|sievert|katal)s?|hertz|siemens|henr(?:y|ies)|lux)"
)
_AMOUNT_END = re.compile(rf"\d(?: *{_SCALAR_UNIT})?$")
_NEXT_CLAUSE = re.compile(
    r"(?:except|without|other than|not|avoid(?:ing)?|after|before|inclusive of|exclusive of|"
    r"(?:\w+ed|sold) (?:by|from))\b"
)
_PROPERTY = re.compile(
    r"(?:have|has|provides?|offers?) (?:at (?:least|most)|(?:less|more) than|exactly|under|above|"
    r"below|over|up to|no (?:more|less) than) "
    rf"(?:\d{{1,3}}(?:,\d{{3}}){{1,3}}|\d{{1,12}})(?:\.\d{{1,9}})? *{_SCALAR_UNIT} of \w"
)
_OUTPUT = re.compile(r"(?:(?:single|summary|final|combined|structured) )?(?:reports?|files?|tables?|"
                     r"summar(?:y|ies)|spreadsheets?|paragraphs?|drafts?|columns?|formats?|documents?)$")
_GENERIC = frozenset("things entries items results records rows matches examples".split())
_CLAIM = frozenset("fact facts detail details".split())
_ORIGIN = frozenset("source sources reference references citation citations".split())


def _number(raw):
    if raw[0].isdigit():
        return int(raw.replace(",", ""))
    total = group = 0
    for part in raw.replace("-", " ").split():
        if part == "thousand":
            total, group = group * 1000, 0
        elif part == "hundred":
            group *= 100
        elif part != "and":
            group += _TENS.get(part) or _SMALL.get(part, 1)
    return total + group


@dataclass(frozen=True)
class Bound:
    minimum: int
    maximum: int | None
    subject: str
    needs_review: bool


def _distributed(prefix, fragment):
    """Recognize group qualifiers on either side of the count, apart from outputs and pricing."""
    if _GROUP_PREFIX.search(prefix.rstrip()) or fragment.startswith(("per ", "each ")):
        return True
    scope = _OUTPUT_START.split(fragment, maxsplit=1)[0]
    # "Each day" imposes a quota even after another qualifier. "Each with
    # a receipt" attaches an output. Numeric subgroups are checked separately.
    for qualifier in _GROUP_QUOTA.finditer(scope):
        before, after = scope[:qualifier.start()].rstrip(), scope[qualifier.end():]
        if qualifier[0] == "each ":
            # In "€20 each excluding tax", each ends the unit price.
            # A following verb can instead bind a scalar to each row.
            # Keep looking for a genuine group after either construction.
            if ((_AMOUNT_END.search(before) and (_TERMINATOR.match(after) or _NEXT_CLAUSE.match(after)))
                    or _PROPERTY.match(after)):
                continue
        if qualifier[0] == "per ":
            if ((_PRICE_BASIS.search(before) or _MEASURE.fullmatch(before.rpartition(" ")[2]))
                    and (_DENOMINATOR.match(after) or _MEASURE.match(after))):
                # A second qualifier may still impose a quota on the same inventory.
                continue
        return True
    return False


def requested_bounds(instruction):
    """Yield each count and its original subject before combining obligations."""
    text = " ".join(normalize("NFKC", instruction).casefold().split())
    last = -1
    for hit in _REQUEST.finditer(text):
        if hit.start() < last or hit["also"] and last < 0:
            continue
        # A verb inside a measured row property is not a second command.
        if last >= 0 and text[:hit.start()].endswith("each ") and _PROPERTY.match(text, hit.start()):
            continue
        if not hit["verb"] and calendar_adjunct(text[hit.start():].lstrip(",; ")):
            continue
        op, value, pos = hit["op"], _number(hit["value"]), hit.end()
        interval = _RANGE.match(text, pos)
        suffix = _SUFFIX.match(text, pos)
        unresolved = False
        if interval and (interval[1] != "and" or op == "between"):
            low, high, pos = value, _number(interval["value"]), interval.end()
        elif alternate := _ALTERNATE.match(text, pos):
            # An unspecified allocation or a disjunction requires a
            # separate proof, even when a total would happen to match.
            low, high, pos, unresolved = value, None, alternate.end(), True
        else:
            if op in {"between", "from"}:
                unresolved = True
            if suffix:
                op, pos = ("at most" if suffix[1] in {"less", "fewer"} else "at least"), suffix.end()
            upper_only = op in {"up to", "at most", "no more than", "maximum of", "a maximum of",
                                "fewer than", "less than"}
            low = 1 if upper_only else value + int(op == "more than")
            high = value - int(op in {"less than", "fewer than"}) if upper_only or op == "exactly" else None
        tail = text[pos:]
        if tail and tail[0] not in " .,;!?:":
            continue
        tail = re.sub(r"^of (?:the |these |those |our |my )?", "", tail.lstrip())
        if _MEASURE.match(tail) or re.match(r"(?:[/%]|\b(?:is|was|equals|times)\b)", tail):
            continue
        subject = _TERMINATOR.split(tail, maxsplit=1)[0].strip()
        if hit["verb"] in {"what are", "which are"} and (not subject or subject.split()[-1] not in _CLAIM):
            continue
        # A calendar modifier before a singular noun is often a date.
        # Grouped digits, a comparison or an explicit plural indicate a count.
        if (not op and hit["value"].isdigit() and 1900 <= value <= 2199
                and not subject.endswith("s")):
            continue
        if not subject and not op and (not tail or last < 0):
            continue
        if last >= 0 and _OUTPUT.fullmatch(subject):
            continue
        fragment = re.split(r"\.(?!\d)|[;!?]", tail, maxsplit=1)[0]
        if _distributed(text[:hit.start()], fragment):
            unresolved = True
        for count in _DISTRIBUTED.finditer(fragment):
            if calendar_adjunct(fragment[count.start():]):
                continue
            if not _MEASURE.fullmatch(count[1]) and count[1] not in {"pages", *_ORIGIN}:
                unresolved = True
        last = pos
        yield Bound(max(1, low), high, subject, unresolved or value == 0 or hit["also"] == "or ")


def count_limits(count):
    """Interpret one isolated quantifier, including ranges and upper bounds."""
    item = next(requested_bounds(count + " items"), None)
    if not item:
        return 1, None, True
    return item.minimum, item.maximum, item.needs_review


def _obligations(instructions):
    bounds = [item for text in instructions for item in requested_bounds(text)]
    if not bounds:
        return []
    if len(bounds) > 1 or bounds[0].needs_review:
        # A range endpoint or a second measured attribute can resemble an
        # additional requested population. Remove only field predicates
        # validated by the complete contract, preserving every other clause.
        from .report_contract import compile_report

        report = compile_report(instructions[0], {"success_criteria": instructions[1:]})
        if report and report.inventory_clauses:
            bounds = [item for text in report.inventory_clauses for item in requested_bounds(text)]
    units = {item.subject.split()[-1] for item in bounds if item.subject}
    if units & _ORIGIN and units <= (_ORIGIN | _CLAIM):
        # Supporting citations answer a different question than an inventory
        # of named sources. The research verifier checks citation lineages.
        from ..research.requirements import citation_qualifier
        if citation_qualifier(instructions):
            return [item for item in bounds if not item.subject or item.subject.split()[-1] not in _ORIGIN]
    return bounds


def quantity_request(objective, criteria=()):
    """Intersect inventory bounds. Explicit factual topics have separate proofs."""
    lower, upper, review = 0, None, False
    subjects = set()
    instructions = tuple(dict.fromkeys((objective, *criteria)))
    for item in _obligations(instructions):
        noun = item.subject.split()[-1] if item.subject else ""
        if noun and noun not in _GENERIC:
            # Do not pool disjoint groups sharing a final noun. Only
            # remove modifiers that describe verification or counting.
            subjects.add(re.sub(r"^(?:(?:distinct|unique|qualifying|verified|eligible|listed) )+", "", item.subject))
        lower = max(lower, item.minimum)
        if item.maximum is not None:
            upper = min(upper, item.maximum) if upper is not None else item.maximum
        review |= item.needs_review
    if not lower:
        return None
    result = {"minimum": lower, "maximum": upper}
    if subjects and all(subject.split()[-1] in _CLAIM for subject in subjects):
        from ..research.requirements import fact_limits

        result["unit"] = "claims"
        groups = [item for item in fact_limits(instructions) if item.topic]
        if len(groups) > 1:
            result["minimum"] = max(lower, sum(item.minimum for item in groups))
            result["maximum"] = (sum(item.maximum for item in groups)
                                 if all(item.maximum is not None for item in groups) else None)
    if review or (len(subjects) > 1 and result.get("unit") != "claims"):
        result["unresolved_scope"] = True
    return result
