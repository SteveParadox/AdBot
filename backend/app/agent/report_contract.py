"""Compile a complete, bounded qualification request into read-only checks.

This is exact field selection, not an inference about category membership.
An unconsumed qualification excludes the task from the deterministic route.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import operator
import re
import unicodedata


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def literal_text(value):
    """Retain case and typographic distinctions in observed values and units."""
    return " ".join(unicodedata.normalize("NFC", value).split())


def label_key(value):
    """Allow ordinary title capitalization. Preserve short codes and mixed case."""
    return " ".join(
        word.lower() if len(word) >= 4 and word.isalpha() and word.istitle() else word
        for word in literal_text(value).split()
    )


_NAME = re.compile(r"[\w][\w '’-]{0,79}")
_UNSUPPORTED = re.compile(
    r"\b(?:all|every|or|except|unless|including|exclude|excluding|but|then|first|top|last|only|"
    r"before|after|sorted|sort|ranked|limit|most|least|send|submit|drafts?|write|download|apply|"
    r"must|avoid|ignore|not|never|none|any|where|requires?|password|secret|token)\b",
    re.I,
)
_REQUEST = re.compile(
    r"(?:please )?(?:collect|find|list|identify|gather|locate|return|show) (?:me )?"
    r"(?:(?:exactly|at least) )?([1-9][0-9]{0,2}) (?:distinct |unique )?(.{1,80}?)(?: where (.+))?", re.I,
)
_DRAFT = re.compile(r"(?:prepare|write|create|compose) (?:an? )?(?:personalized |personalised )?"
                    r"(?:outreach |e-?mail )?drafts?(?: for each (.{1,80}?))?"
                    r"(?: (?:about|regarding) (.{1,80}))?", re.I)
_PREDICATE = re.compile(
    r"(.{1,80}?) (is on or after|is on or before|is after|is before|is not|is at most|is at least|"
    r"equals|is|!=|=|<=|>=|<|>) (.{1,120})", re.I,
)
_PUBLIC_ADDRESS = re.compile(r"public (?:business |company )?e-?mail(?: address)?", re.I)
_SENSITIVE = re.compile(
    r"\b(?:private|personal|medical|national id|tax id|api key|password|credential|birth|phone|mobile|"
    r"passport|bank|credit card|home address|student id|social security)\b", re.I,
)
_CMP = {"<": operator.lt, ">": operator.gt, ">=": operator.ge, "<=": operator.le}
_TEMPORAL = {"is before": "<", "is after": ">", "is on or before": "<=", "is on or after": ">="}
_NUMERIC = {"is at least": ">=", "is at most": "<=", **{k: k for k in _CMP}}
_NEGATIVE = {"is not", "!="}
_MEASURE = re.compile(r"measure (.{1,80}) in ([a-zA-Zµμ°%]{1,12})", re.I | re.ASCII)
_LABEL = re.compile(r"([^\W\d_]+)(?: [0-9]{1,12})?")
_UNSURE = re.compile(
    r"(?:unknown|unconfirmed|uncertain|unsure|unverified|unavailable|unspecified|undetermined|"
    r"missing|maybe|possible|pending|partial|mixed|other|null|tbd|na|none)", re.I,
)


def _numeric(value):
    if not re.fullmatch(r"-?(?:0|[1-9]\d{0,15})(?:\.\d{1,10})?", value, flags=re.ASCII):
        raise ValueError("Expected an unambiguous decimal")
    return Decimal(value)


def _date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected an ISO calendar date")
    return date.fromisoformat(value)


def _quantity(value, unit):
    if unit is not None:
        value, separator, actual = literal_text(value).rpartition(" ")
        if not separator or actual != unit:
            raise ValueError("A measured value requires the declared unit")
    return _numeric(value)


def _different_label(actual, expected):
    # Negative membership needs a known alternative, not a partial sentence,
    # modifier or numbered variant of the prohibited label.
    candidate, excluded = _LABEL.fullmatch(actual), _LABEL.fullmatch(expected)
    if not candidate or not excluded or _UNSUPPORTED.search(actual) or _UNSURE.fullmatch(candidate[1]):
        return False
    left, right = normalized(candidate[1]), normalized(excluded[1])
    return left not in right and right not in left


@dataclass(frozen=True)
class Requirement:
    field: str
    comparison: str
    value: str | Decimal | date
    unit: str | None = None

    def met(self, actual):
        try:
            if isinstance(self.value, Decimal):
                observed = _quantity(actual, self.unit)
            elif isinstance(self.value, date):
                observed = _date(actual)
            elif self.comparison in _NEGATIVE:
                return _different_label(actual, self.value)
            else:
                return label_key(actual) == label_key(self.value)
            if self.comparison in _TEMPORAL:
                return _CMP[_TEMPORAL[self.comparison]](observed, self.value)
            if self.comparison in _NUMERIC:
                return _CMP[_NUMERIC[self.comparison]](observed, self.value)
            return observed != self.value if self.comparison in _NEGATIVE else observed == self.value
        except ValueError:
            return False


def _subject_keys(subject):
    """Recognize direct noun headings and regular singular forms, never synonyms."""
    name = normalized(subject)
    forms = {name}
    if name.endswith("s") and not name.endswith("ss"):
        forms.add(name[:-1])
    if name.endswith(("ses", "xes", "zes", "ches", "shes")):
        forms.add(name[:-2])
    if name.endswith("ies"):
        forms.add(name[:-3] + "y")
    return {stem + suffix for stem in forms for suffix in ("", " id", " identifier", " name")}


_IDENTIFIER = {"id", "identifier", "name", "title", "serial", "serial number", "record id"}
# Do not infer a record key from a location, time, state or measured
# attribute. A direct subject heading (e.g. "regions" → "Region") wins.
_ATTRIBUTE = re.compile(
    r"\b(?:date|day|time|year|schedule|duration|interval|period|location|address|region|district|zone|city|"
    r"country|state|status|type|category|amount|price|fee|cost|value|units?|quantity|count)$", re.I,
)


def _identity(subject, columns, requested, contact, topic, rules):
    anchors = _subject_keys(subject)
    direct = [name for name in columns if normalized(name) in anchors]
    named = direct or [name for name in columns if normalized(name) in _IDENTIFIER]
    if requested:
        if requested not in columns or (named and requested not in named):
            return None
        return requested, None
    if named:
        return (named[0], None) if len(named) == 1 else None
    # An unnamed entity can only be the remaining descriptive field. Require
    # all other residual candidates to prove they are measurements at capture.
    attributes = {contact, *(rule.field for rule in rules)}
    residual = [name for name in columns if name not in attributes and not _ATTRIBUTE.search(name)]
    if not residual or residual[0] == topic:
        return None
    return residual[0], tuple(name for name in residual[1:] if name != topic)


@dataclass(frozen=True)
class ReportContract:
    count: int
    subject: str
    columns: tuple[str, ...]
    filters: tuple[Requirement, ...]
    topic: str | None
    contact: str | None
    multiple_pages: bool
    recheck: bool
    identity: str
    residual: tuple[str, ...] | None
    multiple_sources: bool = False

    def supports_headings(self, headings):
        """An unprojected, stronger identity heading defeats a residual guess."""
        observed = set(map(normalized, headings))
        direct = _subject_keys(self.subject)
        if observed & direct and normalized(self.identity) not in direct:
            return False
        return self.residual is None or not observed & _IDENTIFIER

    def supports_identity(self, fields):
        if self.residual is None:
            return True
        # A scalar or an amount with a unit cannot identify an unnamed entity.
        if not fields[self.identity][:1].isalpha():
            return False
        for name in self.residual:
            try:
                _numeric(fields[name])
            except ValueError:
                return False
        return True


def compile_report(objective, options, has_dataset=False):
    """Accept explicit field lists, conjunctions and an optional unsent draft.

    All attributes used for decisions, including the resolved identity, must
    be returned so every qualification can be checked against its source.
    """
    if (has_dataset or options.get("output_format") not in {None, "answer"} or options.get("dataset_query")
            or options.get("approved_post_search") or len(objective) > 4000):
        return None
    clauses = []
    for text in [objective, *options.get("success_criteria", [])]:
        clean = " ".join(text.split())
        if not clean or len(clean) > 4000:
            return None
        for clause in re.split(r"\. +", clean.removesuffix(".")):
            if clause not in clauses:
                clauses.append(clause)
    first = _REQUEST.fullmatch(clauses[0]) if clauses else None
    if not first:
        return None
    number, subject, conditions = first.groups()
    multiple = re.search(r" (?:across|from) (?:multiple|(?:at least )?(?:2|two)|different|distinct|separate)"
                         r" (pages|sources)$", subject, re.I)
    if multiple:
        subject = subject[:multiple.start()]
    if (int(number) > 250 or not _NAME.fullmatch(subject) or _UNSUPPORTED.search(subject)
            or multiple and int(number) < 2 or _SENSITIVE.search(subject)
            or re.search(r"\b(?:across|from|independent|verified by|with|without|in|at)\b", subject, re.I)):
        return None
    columns, topic, recheck, requested = (), None, False, None
    drafting = explicit_report = False
    units = {}
    for clause in clauses[1:]:
        projection = re.fullmatch(r"(?:include|show|return) (?:(?:fields|columns): )?(.+)", clause, re.I)
        identity = re.fullmatch(r"identify by (.{1,80})", clause, re.I)
        measure = _MEASURE.fullmatch(clause)
        draft = _DRAFT.fullmatch(clause)
        if re.fullmatch(r"(?:prepare|create|return|produce) (?:a )?(?:structured )?report", clause, re.I):
            explicit_report = True
        elif projection and not columns:
            columns = tuple(re.split(r", (?:and )?| and ", projection[1], flags=re.I))
        elif draft and not drafting:
            if draft[1] and normalized(draft[1]) not in _subject_keys(subject) | {"row", "record"}:
                return None
            drafting = True
            topic = label_key(draft[2]) if draft[2] else None
        elif identity and requested is None:
            requested = label_key(identity[1])
        elif measure and label_key(measure[1]) not in units and not _UNSUPPORTED.search(measure[2]):
            units[label_key(measure[1])] = literal_text(measure[2])
        elif re.fullmatch(r"(?:recheck|check again)(?: once)? (?:and report (?:only )?(?:verified )?changes|"
                          r"for changes)", clause, re.I):
            recheck = True
        elif not re.fullmatch(r"(?:do not|never) send(?: (?:them|anything|the drafts))?", clause, re.I):
            return None
    names = {label_key(name): name for name in columns}
    if (not 2 <= len(columns) <= 12 or len(set(map(normalized, columns))) != len(columns)
            or requested is not None and requested not in names
            or any(not _NAME.fullmatch(name) or _SENSITIVE.search(name) or _UNSUPPORTED.search(name)
                   or (re.search(r"\be-?mail\b", name, re.I) and not _PUBLIC_ADDRESS.fullmatch(name))
                   for name in columns)):
        return None
    addresses = [name for name in columns if _PUBLIC_ADDRESS.fullmatch(name)]
    contact = addresses[0] if addresses else None
    if not conditions and not (drafting or explicit_report or recheck):
        return None
    if len(addresses) > 1 or topic is not None and (not contact or topic not in names or names[topic] == contact):
        return None
    rules = []
    for condition in re.split(r" and ", conditions, flags=re.I) if conditions else ():
        match = _PREDICATE.fullmatch(condition)
        if not match or len(rules) >= 12:
            return None
        label, comparison, literal = match.groups()
        column = names.get(label_key(label))
        if not column or column == contact:
            return None
        comparison = comparison.casefold()
        unit = units.get(label_key(label))
        try:
            if comparison in _TEMPORAL or (comparison not in _NUMERIC and re.fullmatch(r"\d{4}-\d\d-\d\d", literal)):
                if unit:
                    return None
                value = _date(literal)
            elif comparison in _NUMERIC or unit or literal[0].isdigit() or literal.startswith("-"):
                value = _numeric(literal)
            elif (_NAME.fullmatch(literal) and not _UNSUPPORTED.search(literal)
                  and not _SENSITIVE.search(literal)):
                if comparison in _NEGATIVE and (not _LABEL.fullmatch(literal) or _UNSURE.fullmatch(literal)):
                    return None
                value = literal_text(literal)
            else:
                return None
        except ValueError:
            return None
        rules.append(Requirement(column, comparison, value, unit))
    if set(units) != {label_key(rule.field) for rule in rules if rule.unit}:
        return None
    identity = _identity(subject, columns, names.get(requested), contact, names.get(topic), rules)
    if not identity or identity[0] in {contact, names.get(topic)}:
        return None
    if drafting and topic is None:
        # A draft may use a single unambiguous descriptive attribute. Never
        # guess between multiple topics or interpolate a qualification rule.
        attributes = [name for name in columns if name not in {identity[0], contact, *(rule.field for rule in rules)}
                      and not _ATTRIBUTE.search(name)]
        if not contact or identity[1] is not None or len(attributes) != 1:
            return None
        topic = label_key(attributes[0])
    return ReportContract(int(number), subject, columns, tuple(rules), names.get(topic), contact, bool(multiple),
                          recheck, *identity, bool(multiple and multiple[1].casefold() == "sources"))
