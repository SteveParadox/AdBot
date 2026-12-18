"""Bind manufacturer, merchant and property clauses to observed fields on a single item."""
from dataclasses import dataclass
from decimal import Decimal
import operator
import re

from .offer_costs import _DELIVERY, _FREE
from .shopping import _CURRENCY_WORD, currency_code, norm, requirements


SELLERS = {"seller", "shop", "vendor", "store", "retailer", "merchant", "supplier", "dealer", "distributor"}
_MERCHANT = rf"(?:{'|'.join(sorted(SELLERS))})"
_BRAND = r"(?:brands?|manufacturers?|makers?)"
_LABEL = r"([\w&'-]+(?: [\w&'-]+){0,4}?)"
_NEGATIVE = r"(?:except(?: for)?|excluding|exclude|other than)"
_EXCEPTION = rf"(?:{_NEGATIVE}|not|without|avoid(?:ing)?)"
_CLAUSE = (rf"(?:budget|priced?|costs?|each|below|above|over|under|up|at|for|with|from|in|that|"
           rf"{_EXCEPTION}|but|available|including|within)")
_END = rf"(?=\s*(?:$|[.!?,;])|\s+(?:and|or|{_CLAUSE}|sold|offered|listed|supplied)\b)"
_SPECIFIED = re.compile(rf"\b(?:from|by|of) (?:the )?{_LABEL} {_BRAND}{_END}")
_BY = r"(?:manufactured|made|produced) by"
_MAKER = re.compile(rf"\b(?:{_BY}|from (?:the )?{_BRAND}|brand[:=]) {_LABEL}{_END}")
_TRADE = rf"(?:(?:sold|offered|listed|supplied) by(?: the {_MERCHANT})?|(?:from|through) (?:the )?{_MERCHANT})"
_SELLER = re.compile(rf"\b{_TRADE} {_LABEL}{_END}")
_REFERENCE = (r"(?:(?:(?:the|those|these|any|all) )?(?:products?|items?|models?|offers?|listings?|units?|ones?)"
              r"|those|these|anything)(?: (?:that|which) (?:is|are))?")
_ROUTE = rf"(?:(?:buying|ordering|purchasing) (?:from|through)|through|using)(?: (?:the )?{_MERCHANT})?"
_OWNER = rf"(?:{_REFERENCE} )?(?:{_TRADE}|{_ROUTE}|(?:the )?{_MERCHANT}s?)"
_SEPARATE_CLAUSE = re.compile(
    rf"(?:{_CLAUSE}|{_BY}|{_BRAND}|costing|{_FREE.pattern}|{_DELIVERY.pattern})\b")
# One explicit negative relation can coordinate a pair of merchant names.
# Keep the grammar bounded and leave longer or alternative lists unresolved.
_EXCLUDE_SELLER = re.compile(
    rf"\b{_EXCEPTION} {_OWNER} {_LABEL}{_END}"
    rf"(?: and (?:{_OWNER} )?(?!{_SEPARATE_CLAUSE.pattern}){_LABEL}{_END})?")
_INHERITED = re.compile(rf"(?:\s*[,;]\s*| )(?:(?:but|and) )?{_EXCEPTION} {_LABEL}{_END}")
_EXPLICIT_ROLE = re.compile(rf"\b(?:{_BRAND}|{_MERCHANT}|{_BY}|{_REFERENCE})\b")
_ITEM_ROLE = re.compile(rf"\b(?:{_BRAND}|products?|models?|items?)\b")
_NESTED = re.compile(rf"\b{_EXCEPTION} (?:{_REFERENCE} )?{_EXCEPTION}\b")
_UNASSIGNED = re.compile(rf"\b(?:{_NEGATIVE}|without|avoid(?:ing)?)\b(?: {_LABEL}{_END})?")
_UNRESOLVED_SELLER = re.compile(
    rf"\b(?:{_NEGATIVE}|without|avoid(?:ing)?|not(?! (?:more|less|exceeding)\b))"
    rf"(?: (?!and\b|or\b|but\b)[\w'-]+){{0,7}}? (?:{_TRADE}|{_ROUTE}|{_MERCHANT}s?)\b")
_EXCLUDE = re.compile(
    rf"\b(?:{_NEGATIVE}|not(?= {_BY} )) "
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


def _merchant_spelling(value):
    """A possible conjunction alias can veto an exclusion, never prove identity."""
    return identity(norm(value).replace("&", " and "))


def _unit(unit):
    # Preserve case-sensitive unit symbols. Only fold ordinary plural words.
    if len(unit) > 3 and not unit.isupper():
        return unit.casefold().removesuffix("s")
    return unit


def _check(requirement, observed, satisfied):
    return {"requirement": requirement, "observed": observed,
            "status": "unknown" if satisfied is None else "met" if satisfied else "not_met"}


def _merchant_terms(text):
    """Consume explicit seller exceptions before any manufacturer parsing."""
    excluded = []
    uncertain = bool(_NESTED.search(text) and (_SELLER.search(text) or _UNRESOLVED_SELLER.search(text)))

    def continued(match):
        following = match.string[match.end():].lstrip()
        join = re.match(r"(and\b|or\b|,)\s*", following)
        if not join:
            return False
        rest = following[join.end():]
        return join[1] == "or" or not (rest.startswith(";") or _SEPARATE_CLAUSE.match(rest))

    def reject(match):
        nonlocal uncertain
        uncertain |= continued(match)
        names = tuple(name for name in match.groups() if name)
        uncertain |= len(names) > 1 and bool(_ITEM_ROLE.search(names[1]))
        # Keep a bare conjunction intact until we can check the actual
        # merchant names. Repeating the sales relation disambiguates a list.
        if len(names) == 2 and match.string[match.end(1):match.start(2)] != " and ":
            excluded.extend((name,) for name in names)
        else:
            excluded.append(names)
        # Preserve a clause boundary after removing the merchant phrase.
        return ";"

    remaining = _EXCLUDE_SELLER.sub(reject, text)
    uncertain |= bool(_UNRESOLVED_SELLER.search(remaining))
    # In "sold by A, excluding B", only the adjacent name can inherit
    # the seller role. Explicit model and brand references take priority.
    pieces = []
    start = 0
    for sale in _SELLER.finditer(remaining):
        uncertain |= continued(sale)
        extra = _INHERITED.match(remaining, sale.end())
        if extra and not _EXPLICIT_ROLE.search(extra[1]):
            pieces.extend((remaining[start:extra.start()], reject(extra)))
            start = extra.end()
    pieces.append(remaining[start:])
    remaining = "".join(pieces)
    # A bare excluded name could be the maker, the model or the seller.
    # It cannot establish a negative match on one arbitrarily chosen field.
    uncertain |= any(not _EXPLICIT_ROLE.search(m[1] or "") for m in _UNASSIGNED.finditer(remaining))
    return remaining, tuple(dict.fromkeys(excluded)), uncertain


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
    seller_groups: tuple[tuple[str, ...], ...] = ()
    seller_uncertain: bool = False

    @property
    def excluded_sellers(self):
        return tuple(dict.fromkeys(name for group in self.seller_groups for name in group))

    def describe(self):
        if self.brand:
            yield f"from the {self.brand} brand"
        if self.seller:
            yield f"sold by {self.seller}"
        for group in self.seller_groups:
            yield f"excluding items sold by {' and '.join(group)}"
        for excluded in self.exclusions:
            yield f"excluding {excluded} models"
        if self.separate_brands:
            yield "from different brands"
        for measurement in self.measurements:
            yield measurement.describe()

    @property
    def seller_required(self):
        return bool(self.seller or self.seller_groups or self.seller_uncertain)

    def _seller_checks(self, product):
        if not self.seller_required:
            return
        if self.seller_uncertain:
            yield _check("Resolve seller restriction", None, None)
            return
        # A page hostname can identify a storefront for display. It cannot
        # establish who made an offer on a marketplace.
        seller = product.get("retailer") if product.get("seller_observed") else None
        name = identity(seller)
        if self.seller:
            yield _check("Seller " + self.seller, seller, name == identity(self.seller) if name else None)
        spelling = _merchant_spelling(seller)
        for group in self.seller_groups:
            # "A and B" can refer to two shops or the literal name of one
            # shop. Neither interpretation permits credit for a disputed name.
            joined = " and ".join(group)
            if len(group) > 1 and spelling == _merchant_spelling(joined):
                yield _check("Resolve seller name " + joined, seller, None)
                continue
            for label in group:
                allowed = name != identity(label) if name else None
                if allowed and spelling == _merchant_spelling(label):
                    allowed = None
                yield _check("Exclude seller " + label, seller, allowed)

    @property
    def identity_required(self):
        return bool(self.seller_required or self.brand or self.exclusions or self.separate_brands)

    def matches_identity(self, product):
        """Use the same identity evidence for offer credit and factual corroboration."""
        return not self.identity_required or all(c["status"] == "met" for c in self._identity_checks(product))

    def _identity_checks(self, product):
        brand, model = product.get("brand"), product.get("model")
        known = identity(brand)
        if self.brand:
            yield _check("Brand " + self.brand, brand, known == identity(self.brand) if known else None)
        yield from self._seller_checks(product)
        if self.separate_brands:
            yield _check("Identified manufacturer", brand, True if known else None)
        for label in self.exclusions:
            matches = identity(label) in {known, identity(model)}
            allowed = False if matches else True if known and identity(model) else None
            yield _check("Exclude " + label, " ".join(s for s in (brand, model) if s), allowed)

    def checks(self, product):
        yield from self._identity_checks(product)
        for measurement in self.measurements:
            yield measurement.check(product)


def item_rules(question):
    text = " ".join(question.split())
    lower = text.casefold()
    remaining, seller_groups, seller_uncertain = _merchant_terms(lower)
    excluded_sellers = {name for group in seller_groups for name in group}
    exclusions = tuple(dict.fromkeys(_EXCLUDE.findall(remaining)))
    # Remove negative clauses before extracting required names. A product
    # "excluding items made by X" must never be filtered down to X alone.
    positive = _EXCLUDE.sub(" ", remaining)
    sellers = {label for label in _SELLER.findall(positive)
               if not re.fullmatch(rf"{_DISTINCT} {_MERCHANT}s", label)}
    seller = next(iter(sellers)) if len(sellers) == 1 else ""
    brands = set(_SPECIFIED.findall(positive) + _MAKER.findall(positive)) - _SEPARATE
    brand = next(iter(brands)) if len(brands) == 1 else ""
    seller_uncertain |= len(sellers) > 1 or any(not identity(name) for name in (*sellers, *excluded_sellers))
    seller_uncertain |= bool(seller and identity(seller) in {identity(name) for name in excluded_sellers})
    unresolved = len(brands) > 1 or bool(brands.intersection(exclusions)) or seller_uncertain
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
    return ItemRules(brand, exclusions, bool(_DIFFERENT.search(positive)), tuple(measurements), unresolved,
                     seller, seller_groups, seller_uncertain)
