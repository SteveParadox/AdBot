"""Proofs available only to an unchanged, rendered two-cell quotation.

The label and value are not generated facts. They must partition the exact
cited text. These checks never supply unobserved units or change that quote.
"""

from dataclasses import dataclass
import re

from .integrity import MONEY, NUMBER, quantities
from .requirements import normalized, terms


_SIGNATURE = re.compile(r"[\w.]+\([^()]{0,80}\)")
_PARENTHESIS = re.compile(r" \([^\d()]{1,40}\)$")
_INSTANCE = terms("unit copy item piece")
_TOTAL = re.compile(r"(.+?)\s+\((\d+)\s+(?:available|left|remaining|in total)\)")
_MONEY = terms("cost price")


@dataclass(frozen=True)
class TableField:
    label: str
    value: str
    owner: str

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
        if owner and not re.match(re.escape(owner) + r"(?:$|\s*[-–—|·:»])", (row.get("source_title") or "").strip()):
            return None
        return cls(*parts)

    def output(self, facet):
        """A signature/description row can name a callable by its documented result."""
        if not _SIGNATURE.fullmatch(self.label):
            return False
        # No extra predicates: accepting a mention in a longer description
        # could invert the association ("rejects", "tests for", etc.).
        return tuple(normalized(self.value).strip(" .").split()) == facet.order

    def price(self, facet):
        if not self.owner or not facet.subject <= terms(self.owner):
            return False
        field = terms(_PARENTHESIS.sub("", self.label))
        if field != facet.predicate - terms("listed displayed shown stated reported") or field != (field & _MONEY):
            return False
        money = list(quantities(self.value))
        return bool(NUMBER.fullmatch(self.value) and len(money) == 1 and money[0][0] in MONEY)

    def instances(self, facet):
        """A count of the already named item under an explicit condition."""
        if (not self.owner or not facet.parent or not facet.parent <= terms(self.owner)
                or len(facet.predicate) != 1 or not facet.predicate <= _INSTANCE):
            return False
        match = _TOTAL.fullmatch(normalized(self.value))
        return bool(match and terms(match[1]) == facet.subject and facet.subject)

