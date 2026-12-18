"""Bind explicit manufacturer and property clauses to observed fields on a single item."""
from dataclasses import dataclass
from decimal import Decimal
import operator
import re

from .shopping import _CURRENCY_WORD, currency_code, norm, requirements


SELLERS = {"seller", "shop", "vendor", "store", "retailer", "merchant", "supplier", "dealer", "distributor"}
_MERCHANT = rf"(?:{'|'.join(sorted(SELLERS))})"
_BRAND = r"(?:brands?|manufacturers?|makers?)"
_LABEL = r"([\w&'-]+(?: [\w&'-]+){0,4}?)"
_END = (r"(?=$|[.!?,;]|\s+(?:and|or|priced?|costs?|each|below|above|over|under|up|at|for|with|from|"
        r"in|that|excluding|sold|offered|listed|supplied|available)\b)")
_SPECIFIED = re.compile(rf"\b(?:from|by|of) (?:the )?{_LABEL} {_BRAND}{_END}")
_BY = r"(?:manufactured|made|produced) by"
_MAKER = re.compile(rf"\b(?:{_BY}|from (?:the )?{_BRAND}|brand[:=]) {_LABEL}{_END}")
_SELLER = re.compile(
    rf"\b(?:(?:sold|offered|listed|supplied) by|from (?:the )?{_MERCHANT}) {_LABEL}{_END}")
_EXCLUDE = re.compile(
    rf"\b(?:except(?: for)?|excluding|exclude|other than|not(?= {_BY} )) "
    rf"(?:the )?(?:(?:products?|models?|items?) )?(?:(?:{_BY}|from) (?:the )?)?(?:{_BRAND} )?{_LABEL}"
    rf"(?: (?:{_BRAND}|models?|products?|items?))?{_END}")
_SEPARATE = {"different", "distinct", "separate", "unique"}
_DISTINCT = rf"(?:{'|'.join(sorted(_SEPARATE))})"
_DIFFERENT = re.compile(rf"\b{_DISTINCT} {_BRAND}\b")
_DECIMAL = r"(?:\d{1,3}(?:,\d{3})+|\d{1,12})(?:\.\d{1,9})?"
_UNIT = r"(?:[a-zA-Zµ°]{1,20}|%)"
_VALUE = re.compile(rf"(?P<number>{_DECIMAL})\s*(?P<unit>{_UNIT})")
_OPERATIONS = {"at least": operator.ge, "at most": operator.le, "less than": operator.lt,
               "more than": operator.gt, "under": operator.lt, "above": operator.gt,
               "below": operator.lt, "over": operator.gt, "exactly": operator.eq,
               "up to": operator.le, "no more than": operator.le, "no less than": operator.ge}
_MEASURE = re.compile(
    r"\b(?:with|having|(?:that |which )?(?:each )?(?:have|has|provides?|offers?)) "
    r"(?:(?:a|an|the) )?(?:([\w-]+(?: [\w-]+){0,3}?) (?:of |is )?)?"
    rf"({'|'.join(_OPERATIONS)}) ({_DECIMAL})\s*({_UNIT})(?!\w)"
    rf"(?: of {_LABEL}{_END})?", re.I)
_NON_PROPERTY = re.compile(
    r"(?:sources?|references?|facts?|results?|retailers?|vendors?|sellers?|offers?|products?|items?|"
    r"independent|different|distinct|separate|each|per|in|for|and)\b", re.I)


def identity(value):
    return re.sub(r"[\W_]", "", norm(value))


def _unit(unit):
    # Preserve case-sensitive unit symbols. Only fold ordinary plural words.
    if len(unit) > 3 and not unit.isupper():
        return unit.casefold().removesuffix("s")
    return unit


def _check(requirement, observed, satisfied):
    return {"requirement": requirement, "observed": observed,
            "status": "unknown" if satisfied is None else "met" if satisfied else "not_met"}


@dataclass(frozen=True)
class Measurement:
    label: str
    comparison: str
    value: Decimal
    unit: str

    def describe(self):
        label = f"{self.label} of " if self.label else ""
        return f"with {label}{self.comparison} {self.value:f} {self.unit}"

    def check(self, product):
        candidates = []
        for key, raw in product["specifications"].items():
            if self.label and norm(key) != self.label:
                continue
            measured = _VALUE.fullmatch(raw.strip())
            if measured and _unit(measured["unit"]) == self.unit:
                candidates.append((raw, Decimal(measured["number"].replace(",", ""))))
            elif self.label:
                return _check(self.describe(), raw, None)
        if len(candidates) != 1:
            return _check(self.describe(), None, None)
        observed, value = candidates[0]
        return _check(self.describe(), observed, _OPERATIONS[self.comparison](value, self.value))


@dataclass(frozen=True)
class ItemRules:
    brand: str
    exclusions: tuple[str, ...]
    separate_brands: bool
    measurements: tuple[Measurement, ...]
    unresolved: bool
    seller: str = ""

    def describe(self):
        if self.brand:
            yield f"from the {self.brand} brand"
        if self.seller:
            yield f"sold by {self.seller}"
        for excluded in self.exclusions:
            yield f"excluding {excluded} models"
        if self.separate_brands:
            yield "from different brands"
        for measurement in self.measurements:
            yield measurement.describe()

    def matches_seller(self, product):
        return not self.seller or identity(product.get("retailer")) == identity(self.seller)

    def checks(self, product):
        brand, model = product.get("brand"), product.get("model")
        known = identity(brand)
        if self.brand:
            yield _check("Brand " + self.brand, brand, known == identity(self.brand) if known else None)
        if self.seller:
            seller = product.get("retailer")
            yield _check("Seller " + self.seller, seller, self.matches_seller(product) if seller else None)
        if self.separate_brands:
            yield _check("Identified manufacturer", brand, True if known else None)
        for label in self.exclusions:
            matches = identity(label) in {known, identity(model)}
            allowed = False if matches else True if known and identity(model) else None
            yield _check("Exclude " + label, " ".join(s for s in (brand, model) if s), allowed)
        for measurement in self.measurements:
            yield measurement.check(product)


def item_rules(question):
    text = " ".join(question.split())
    lower = text.casefold()
    exclusions = tuple(dict.fromkeys(_EXCLUDE.findall(lower)))
    # Remove negative clauses before extracting required names. A product
    # "excluding items made by X" must never be filtered down to X alone.
    positive = _EXCLUDE.sub(" ", lower)
    sellers = {label for label in _SELLER.findall(positive)
               if not re.fullmatch(rf"{_DISTINCT} {_MERCHANT}s", label)}
    seller = next(iter(sellers)) if len(sellers) == 1 else ""
    brands = set(_SPECIFIED.findall(positive) + _MAKER.findall(positive)) - _SEPARATE
    brand = next(iter(brands)) if len(brands) == 1 else ""
    unresolved = len(brands) > 1 or len(sellers) > 1 or bool(brands.intersection(exclusions))
    measurements = []
    for match in _MEASURE.finditer(text):
        before, op, number, unit, after = match.groups()
        if (_CURRENCY_WORD.fullmatch(unit) or currency_code(unit) or _NON_PROPERTY.fullmatch(unit)
                or unit.casefold() in {"mb", "gb", "tb"} and requirements(text)):
            continue
        if before and after and norm(before) != norm(after):
            unresolved = True
        measurements.append(Measurement(norm(before or after), op.casefold(),
                                        Decimal(number.replace(",", "")), _unit(unit)))
    return ItemRules(brand, exclusions, bool(_DIFFERENT.search(positive)), tuple(measurements), unresolved, seller)
