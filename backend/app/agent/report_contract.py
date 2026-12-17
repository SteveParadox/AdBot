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


_NAME = re.compile(r"[\w][\w '’-]{0,79}")
_UNSUPPORTED = re.compile(
    r"\b(?:all|every|or|except|unless|including|exclude|excluding|but|then|first|top|last|only|"
    r"before|after|sorted|sort|ranked|limit|most|least|send|submit|drafts?|write|download|apply|"
    r"must|avoid|ignore|not|never|none|any|where|requires?|password|secret|token)\b",
    re.I,
)
_REQUEST = re.compile(
    r"(?:please )?(?:collect|find|list|identify|gather|locate|return|show) (?:me )?"
    r"(?:(?:exactly|at least) )?([1-9][0-9]{0,2}) (?:distinct |unique )?(.{1,80}?) where (.+)", re.I,
)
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


def _numeric(value):
    if not re.fullmatch(r"-?(?:0|[1-9]\d{0,15})(?:\.\d{1,10})?", value, flags=re.ASCII):
        raise ValueError("Expected an unambiguous decimal")
    return Decimal(value)


def _date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected an ISO calendar date")
    return date.fromisoformat(value)


@dataclass(frozen=True)
class Requirement:
    field: str
    comparison: str
    value: str | Decimal | date

    def met(self, actual):
        try:
            if self.comparison in _TEMPORAL:
                return _CMP[_TEMPORAL[self.comparison]](_date(actual), self.value)
            if self.comparison in _NUMERIC:
                return _CMP[_NUMERIC[self.comparison]](_numeric(actual), self.value)
        except ValueError:
            return False
        # A free-form disclaimer cannot prove the negative of a categorical
        # property. Limit negative comparisons to simple, known labels.
        if self.comparison in {"is not", "!="}:
            return bool(_NAME.fullmatch(actual) and not _UNSUPPORTED.search(actual)
                        and normalized(actual) != self.value)
        return normalized(actual) == self.value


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

    @property
    def identity(self):
        return self.columns[0]


def compile_report(objective, options, has_dataset=False):
    """Accept explicit field lists, conjunctions and an optional unsent draft.

    The first named field is the identity. All attributes used for decisions
    must be returned, so every qualification can be checked against its source.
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
    multiple = re.search(r" (?:across|from) (?:multiple|at least two|different) (?:pages|sources)$", subject, re.I)
    if multiple:
        subject = subject[:multiple.start()]
    if (int(number) > 250 or not _NAME.fullmatch(subject) or _UNSUPPORTED.search(subject)
            or multiple and int(number) < 2 or _SENSITIVE.search(subject)
            or re.search(r"\b(?:across|from|independent|verified by|with|without|in|at)\b", subject, re.I)):
        return None
    columns, topic, recheck = (), None, False
    for clause in clauses[1:]:
        projection = re.fullmatch(r"(?:include|show|return) (.+)", clause, re.I)
        draft = re.fullmatch(r"(?:prepare|write|create) (?:personalized |personalised )?"
                             r"(?:outreach |email )?drafts (?:about|regarding) (.{1,80})", clause, re.I)
        if projection and not columns:
            columns = tuple(re.split(r", (?:and )?| and ", projection[1], flags=re.I))
        elif draft and topic is None:
            topic = normalized(draft[1])
        elif re.fullmatch(r"(?:recheck|check again) once (?:and report (?:verified )?changes|for changes)", clause, re.I):
            recheck = True
        elif not re.fullmatch(r"(?:do not|never) send(?: (?:them|anything|the drafts))?", clause, re.I):
            return None
    names = {normalized(name): name for name in columns}
    if (not 2 <= len(columns) <= 12 or len(names) != len(columns)
            or any(not _NAME.fullmatch(name) or _SENSITIVE.search(name) or _UNSUPPORTED.search(name)
                   or (re.search(r"\be-?mail\b", name, re.I) and not _PUBLIC_ADDRESS.fullmatch(name))
                   for name in columns)):
        return None
    addresses = [name for name in columns if _PUBLIC_ADDRESS.fullmatch(name)]
    contact = addresses[0] if addresses else None
    if (len(addresses) > 1 or contact == columns[0] or topic is not None and (
            not contact or topic not in names or names[topic] in {columns[0], contact})):
        return None
    rules = []
    for condition in re.split(r" and ", conditions, flags=re.I):
        match = _PREDICATE.fullmatch(condition)
        if not match or len(rules) >= 12:
            return None
        label, comparison, literal = match.groups()
        column = names.get(normalized(label))
        if not column or column == contact:
            return None
        comparison = comparison.casefold()
        try:
            if comparison in _TEMPORAL:
                value = _date(literal)
            elif comparison in _NUMERIC:
                value = _numeric(literal)
            elif (_NAME.fullmatch(literal) and not _UNSUPPORTED.search(literal)
                  and not _SENSITIVE.search(literal)):
                value = normalized(literal)
            else:
                return None
        except ValueError:
            return None
        rules.append(Requirement(column, comparison, value))
    return ReportContract(int(number), subject, columns, tuple(rules), names.get(topic), contact, bool(multiple), recheck)
