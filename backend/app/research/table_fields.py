"""Proofs available only to an unchanged, rendered two-cell quotation.

The label and value are not generated facts. They must partition the exact
cited text. These checks never supply unobserved units or change that quote.
"""

from dataclasses import dataclass
import re

from .integrity import MONEY, NUMBER, quantities, rate_periods
from .ranking import TOKEN
from .requirements import normalized, terms


_SIGNATURE = re.compile(r"[\w.]+\([^()]{0,80}\)")
_BASIS = re.compile(
    r" \((?:(?:daily|weekly|monthly|quarterly|annual(?:ly)?|hourly|yearly)|per (?:hour|day|week|month|quarter|year|unit)|"
    r"(?:incl(?:uding)?|excl(?:uding)?)\.? (?:tax(?:es)?|vat))\)$", re.I)
_RESULT = re.compile(r"(?:return(?:s|ed)?(?: value)?|result|output|description|meaning)s?", re.I)
_STATE = re.compile(r"(?:state|status|condition|availability|quantity|count)", re.I)
_INSTANCE = terms("unit copy item piece")
_TOTAL = re.compile(r"(.+?)\s+\((\d+)\s+(?:available|left|remaining|in total)\)")
_MONEY = terms("cost price")
_CURRENCY = re.compile(r" \(([A-Z]{3})\)$")
_DOLLAR = {"USD", "CAD", "AUD"}
_SHOWN = terms("listed displayed shown stated reported")


@dataclass(frozen=True)
class TableField:
    label: str
    value: str
    owner: str
    header: str

    @classmethod
    def read(cls, row):
        if row.get("row") is not True or row.get("extraction_method") != "rendered_dom":
            return None
        parts = tuple(row.get(k, "") for k in ("table_label", "table_value", "table_owner"))
        if any(type(p) is not str or len(p) > 160 for p in parts):
            return None
        label, value, owner = parts
        if not label or not value or label + " " + value != row.get("quote"):
            return None
        title = (row.get("source_title") or "").strip()
        if owner and title and not re.match(re.escape(owner) + r"(?:$|\s*[-–—|·:»])", title):
            return None
        header = row.get("table_header", "")
        if type(header) is not str or len(header) > 160:
            return None
        return cls(*parts, header)

    def output(self, facet):
        """A signature/description row can name a callable by its documented result."""
        if not _SIGNATURE.fullmatch(self.label) or (self.header and not _RESULT.fullmatch(self.header)):
            return False
        # No extra predicates: accepting a mention in a longer description
        # could invert the association ("rejects", "tests for", etc.).
        return tuple(normalized(self.value).strip(" .").split()) == facet.order

    def price(self, facet):
        # Vertical property tables name the subject in the document.
        # Horizontal matrices name it in the first cell and declare the
        # quantity in the column heading. Never mix the two bindings.
        subject, label = (self.owner, self.label) if self.owner else (self.label, self.header)
        if not subject or not label or facet.subject != terms(subject):
            return False
        name = tuple(TOKEN.findall(normalized(subject).removeprefix("the ")))
        if facet.subject_order and name != facet.subject_order:
            return False
        money = list(quantities(self.value))
        if not NUMBER.fullmatch(self.value) or len(money) != 1:
            return False
        unit, _, period = money[0][0].partition("/")
        if unit not in MONEY or (period and period not in rate_periods(self.value)):
            return False
        # A cycle may be stated in either cell. Reject competing cycles,
        # unobserved requested intervals and price conversions.
        observed = rate_periods(label) | rate_periods(self.value)
        requested = rate_periods(" ".join(sorted(facet.predicate)))
        if len(observed) > 1 or requested and requested != observed:
            return False
        if currency := _CURRENCY.search(label):
            if currency[1] != unit and not (unit == "$" and currency[1] in _DOLLAR):
                return False
            label = label[:currency.start()]
        field = {k for k in terms(_BASIS.sub("", label)) if not rate_periods(k)}
        target = {k for k in facet.predicate - _SHOWN if not rate_periods(k)}
        return bool(field and field == target and field <= _MONEY)

    def instances(self, facet):
        """A count of the already named item under an explicit condition."""
        if (not self.owner or not facet.parent or facet.parent != terms(self.owner)
                or len(facet.predicate) != 1 or not facet.predicate <= _INSTANCE):
            return False
        if not _STATE.fullmatch(self.label):
            prefix = normalized(self.owner) + " "
            label = normalized(self.label)
            if not label.startswith(prefix) or terms(label[len(prefix):]) != facet.subject:
                return False
        match = _TOTAL.fullmatch(normalized(self.value))
        return bool(match and terms(match[1]) == facet.subject and facet.subject)

