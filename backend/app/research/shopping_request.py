"""Recover requested inventory units and count only eligible, distinct observations."""

from collections import defaultdict
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from ..agent.cardinality import Bound, COUNT_PATTERN, count_limits, requested_bounds
from .offer_costs import affordable, by_cost, cheapest_assignment, combined
from .offer_requirements import ItemRules, SELLERS as _SELLERS, identity as _key, item_rules
from .ranking import domain_group
from .shopping import norm, valid_gtin

_OFFERS = {"offer", "price", "deal", "listing", "quote"}
_GENERIC = {"item", "product", "option", "result", "choice", "model", "recommendation", "suggestion", "alternative"}
_UNITS = _SELLERS | _OFFERS | _GENERIC
_EXCLUDE = {"source", "citation", "reference", "fact", "detail"}
_CONDITION = re.compile(r"\b(?:brand new|new|used|refurbished)\b")
_MODIFIERS = re.compile(
    r"^(?:(?:different|distinct|separate|unique|qualifying|matching|eligible|verified|suitable|individual|"
    rf"best|top|cheapest|affordable|available|in[ -]stock|{_CONDITION.pattern}(?: only)?) )+")
_COMMAND = re.compile(
    r"\b(?:compare|recommend|shortlist|suggest|buy|get|shop for|search for|i (?:need|want|would like)|"
    r"i(?:'m| am) looking for|what are|which are) ")
_COST_QUESTION = re.compile(
    r"^(?:please )?(?:(?:find out|tell me|show me|check) )?"
    r"(?:what|how much) (?:(?:do|does) )?(?=.+\bcosts?\b)")
_HEAD = re.compile(
    r"^(?:please )?(?:find|show|give|list|choose|locate|identify|provide) (?:me )?"
    r"(?:(?:a |the )?list of )?(?:(?:a|an|the) )?")
_PROPERTY = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:[gmtk]i?b|[kmg]?hz|[km]g|mm|cm|inches|years?|hours?|watts?)\b")
_BOUNDARY = re.compile(
    r" (?:below|under|up(?: to)?|at most|costing|priced?|less than|no more than|cheaper than|"
    r"above|over|more than|greater than|no less than|not less than|between|"
    r"(?:not )?(?:sold|offered|listed|supplied)(?= (?:by|from)\b|$)|not from|(?:not )?through|"
    r"budget|within|in|from|with|for|that|and|near|by|across|available|each|to|including|at|"
    r"not more than|not exceeding|maximum|costs?|which|where|on|per|except|excluding|exclude|other than|"
    r"without|avoid(?:ing)?|"
    r"(?:not )?(?:made|manufactured|produced))\b|[.!?,;:<>≤]")
_IDENTITY = r"(?:(?:exact )?same|identical)"
_ITEM = r"(?:product|model|item)"
_SAME = re.compile(rf"\b(?:the )?{_IDENTITY} {_ITEM}\b")
_SHARED_OBJECT = re.compile(rf"^{_IDENTITY} (?P<typed>{_ITEM} of (?:(?:an?|the) )?)?")
_SHARED_SUFFIX = re.compile(rf" of (?:the )?{_IDENTITY} {_ITEM}\b")
_SEPARATE = re.compile(r"\b(?:distinct|different|separate|unique) (?:" + "|".join(sorted(_SELLERS)) + r")s\b")
_NOT_FROM_SELLER = re.compile(r"\bnot from (?=(?:the )?(?:" + "|".join(sorted(_SELLERS)) + r")\b)")
_STOCK = re.compile(r"\b(?:in[ -]stock|immediately available|available(?: (?:now|immediately))?)\b")
_RELATION = re.compile(
    r"\b((?:" + "|".join(sorted(_UNITS)) + r")s?) (?:(?:that|who|which) )?"
    r"(?:of|for|sell(?:s|ing)?|offer(?:s|ing)?|stock(?:s|ing)?|"
    r"carr(?:y|ying|ies)|suppl(?:y|ying|ies)|provid(?:e|es|ing)) (?:(?:a|an|the) )?")
_DISTRIBUTED = re.compile(r"\b(?:each of|from each|per (?:" + "|".join(sorted(_SELLERS)) + r"))\b")
_ORG = rf"(?:brand|manufacturer|maker|{'|'.join(sorted(_SELLERS))})s"
_UNIQUE = r"(?:different|distinct|separate|unique)"
_COORDINATED = re.compile(rf"\b(?:from|across|by) (?:{COUNT_PATTERN} )?(?:{_UNIQUE} )?{_ORG} and "
                          rf"(?={COUNT_PATTERN} (?:{_UNIQUE} )?{_ORG}\b)", re.I)
_COUNTED = re.compile(rf"\b(?:from|across|by) ({COUNT_PATTERN}) (?:{_UNIQUE} )?({_ORG})\b", re.I)


def _singular(term):
    if term.endswith("ies"):
        return term[:-3] + "y"
    if term.endswith(("ches", "shes", "xes", "sses")):
        return term[:-2]
    return term[:-1] if term.endswith("s") and not term.endswith(("ss", "us", "is")) else term


def _label(text):
    return tuple(_singular(w) for w in re.findall(r"[^\W_]+", norm(text)))


def _subject(text, conditions):
    phrase = _BOUNDARY.split(" " + text, 1)[0].strip()
    words = _label(_MODIFIERS.sub("", phrase))
    if (prefix := _MODIFIERS.match(phrase)) and not (len(words) == 1 and words[0] in _SELLERS):
        for label in _CONDITION.findall(prefix[0]):
            conditions.add(label.removeprefix("brand "))
    if words and words[-1] in _UNITS:
        words = words[:-1]
    return words


def _named(product, subject):
    """An explicit noun phrase may veto eligibility. Never infer a category from similarity."""
    if not subject:
        return True
    model = _label(product["model"])
    matched = False
    for field in ("category", "name"):
        label = _label(product.get(field))
        if field == "name" and model and label[-len(model):] == model and label[-len(subject):] != subject:
            label = label[:-len(model)]
        if label[-len(subject):] == subject:
            if set(label[:-len(subject)]) & {"for", "with", "without", "not", "non", "except"}:
                return False
            matched = True
    # Preserve a previously satisfied, explicitly typed category constraint.
    return matched or any(c["status"] == "met" and c["requirement"].startswith("Product category: ")
                          and _label(c["requirement"].partition(": ")[2]) == subject
                          for c in product.get("suitability", {}).get("requirements", ()))


@dataclass(frozen=True)
class Purchase:
    unit: str
    minimum: int
    maximum: int | None
    subject: tuple
    unresolved: bool
    stock: bool
    condition: str | None
    same_product: bool
    separate_sellers: bool
    criteria: ItemRules

    def inventory_scope(self):
        """Carry a bounded inventory requirement across a budget-only revision."""
        if self.unresolved or len(self.subject) > 8 or any(not w.isalpha() or len(w) > 32 for w in self.subject):
            return None
        count = str(self.minimum)
        if self.maximum is not None:
            count = f"between {self.minimum} and {self.maximum}"
        parts = ["find", count, "in stock" if self.stock else "", self.condition, *self.subject, self.unit,
                 *self.criteria.describe(),
                 "for the same model" if self.same_product else "",
                 "from different sellers" if self.separate_sellers else ""]
        return " ".join(item for item in parts if item)

    def relevant(self, item):
        """A relevant alternative may still fail the price or availability checks."""
        return _named(item, self.subject) and self.criteria.matches_identity(item)

    def eligible(self, item):
        if self.same_product and not (valid_gtin(item["gtin"]) or _key(item["model"])
                                      or _key(item.get("brand")) and _key(item["variant"].get("mpn"))):
            return False
        if cost := item.get("purchase_cost"):
            if cost["status"] not in {"met", "candidate"}:
                return False
        elif item["budget_requested"] and item["within_budget"] is not True:
            return False
        return (bool(item["price"])
                and item["availability"] not in {"Out of stock", "Sold out", "Discontinued"}
                and (not self.stock or item["availability"] in {"In stock", "Limited availability"})
                and item["suitability"]["status"] in {"met", "not_requested"}
                and self.relevant(item))


def purchase_request(question):
    """Parse only user text. Quantities about sources and technical units have other checks."""
    secondary_counts = []

    def counted(match):
        # Handle only the distribution with a dedicated witness assignment.
        # Any other distribution still reaches the shared count guard.
        secondary_counts.append(count_limits(match[1]))
        return "from different " + match[2]

    question = _COORDINATED.sub(lambda m: m[0] + "from ", " ".join(question.split()))
    question = _COUNTED.sub(counted, question)
    text = question.casefold()
    request = _COST_QUESTION.sub("find ", text)
    request = _COMMAND.sub("find ", _PROPERTY.sub("", _STOCK.sub("", request)))
    # Count parsing stops before "from". Keep its negation out of the
    # product name while item_rules reads the original, unmodified relation.
    request = _NOT_FROM_SELLER.sub("excluding ", request)
    # The general quantity grammar reserves "second" for durations.
    request = re.sub(r"\b(?:second[ -]hand|pre[ -]owned)\b", "used", request)
    request = re.sub(r"\b(find|show|give|locate) (?:me )?an? (?!list of )", r"\1 one ", request)
    # In "stores offering drills" the quantified head is the store.
    # Preserve the object as a separate filter on each store's offer.
    objects, conditions = defaultdict(set), set()
    same, missing_object = bool(_SAME.search(text)), False

    def relation(match):
        nonlocal same, missing_object
        noun = _singular(match[1])
        clause = match.string[match.end():]
        shared = _SHARED_OBJECT.match(clause) if noun in _SELLERS or noun in _OFFERS else None
        # The seller count, common model and the type of product are
        # independent. Remove only the identity qualifier from its noun.
        subject = clause[shared.end():] if shared else clause
        if target := _subject(_SHARED_SUFFIX.sub("", subject), conditions):
            objects[noun].add(target)
        elif shared and (not _SAME.match(clause) or shared["typed"]):
            missing_object = True
        if shared:
            same = True
        return match[1] + " for "

    request = _RELATION.sub(relation, " ".join(request.split()))
    minimum, maximum, unresolved = 1, None, missing_object or bool(_DISTRIBUTED.search(text))
    kinds, subjects = set(), set()
    bounds = list(requested_bounds(request))
    if not bounds and (head := _HEAD.match(request)):
        bounds.append(Bound(1, None, request[head.end():], False))
    for bound in bounds:
        phrase = _BOUNDARY.split(bound.subject, 1)[0].strip()
        label = _label(phrase)
        noun = label[-1] if label else ""
        if noun in _EXCLUDE:
            continue
        kinds.add("sellers" if noun in _SELLERS else "offers" if noun in _OFFERS else "products")
        if noun in objects:
            subjects.update(objects[noun])
        if subject := _subject(phrase, conditions):
            subjects.add(subject)
        minimum = max(minimum, bound.minimum)
        if bound.maximum is not None:
            maximum = min(maximum, bound.maximum) if maximum is not None else bound.maximum
        unresolved |= bound.needs_review
    unit = sorted(kinds)[0] if kinds else "products"
    unresolved |= len(kinds) > 1 or len(subjects) > 1 or maximum is not None and maximum < minimum
    subject = sorted(subjects)[0] if len(subjects) == 1 else ()
    condition = next(iter(conditions)) if len(conditions) == 1 else None
    criteria = item_rules(question)
    unresolved |= any(low != minimum or invalid for low, _, invalid in secondary_counts)
    unresolved |= len(conditions) > 1 or criteria.unresolved
    return Purchase(unit, minimum, maximum, subject, unresolved, bool(_STOCK.search(text)),
                    condition, same, bool(_SEPARATE.search(text)), criteria)


def _models(products):
    """Link aliases transitively. Missing IDs cannot multiply an observed title."""
    identifiers = {}
    roots = list(range(len(products)))
    names = {}

    def root(index):
        while roots[index] != index:
            roots[index] = roots[roots[index]]
            index = roots[index]
        return index

    weak, known, unbranded = [], {}, []
    for index, p in enumerate(products):
        brand, model, mpn = _key(p.get("brand")), _key(p["model"]), _key(p["variant"].get("mpn"))
        keys = []
        if gtin := valid_gtin(p["gtin"]):
            keys.append(("gtin", gtin))
        if model:
            keys.append(("model", brand, model))
            if brand:
                known.setdefault(model, index)
            elif not gtin:
                unbranded.append((index, model))
        if mpn and brand:
            keys.append(("mpn", brand, mpn))
        name = _key(p["name"])
        if not keys:
            weak.append((index, name))
            continue
        names.setdefault(name, index)
        for key in keys:
            roots[root(index)] = root(identifiers.setdefault(key, index))
    # Missing brand metadata cannot create an extra model or
    # bridge two explicitly different manufacturers.
    for index, model in unbranded:
        if model in known:
            roots[root(index)] = root(known[model])
    for index, name in weak:
        roots[index] = root(names.setdefault(name, index))
    return [root(i) for i in range(len(products))]


def distinct(request, eligible):
    """Apply whole-order ceilings after selecting eligible, distinct observations."""
    if combined(eligible):
        eligible = sorted(eligible, key=by_cost)
    return affordable(request, _witnesses(request, eligible))


def _seller(product):
    shop = product["retailer"]
    return _key(domain_group(product["url"]) if shop == urlsplit(product["url"]).hostname else shop)


def _witnesses(request, eligible):
    groups = defaultdict(dict)
    pair_brands = request.criteria.separate_brands
    pair_sellers = request.separate_sellers and request.unit == "products"
    by_model = {}
    for product, model in zip(eligible, _models(eligible), strict=True):
        seller = _seller(product)
        if request.unit == "sellers":
            key = seller
        elif request.unit == "offers":
            key = seller if request.separate_sellers else (seller, model)
        else:
            key = model
        group = groups[model if request.same_product else None]
        if pair_brands and pair_sellers:
            # Two independent assignments can choose the same seller twice.
            # Match each brand to one merchant, then guard cross-brand aliases.
            by_model[id(product)] = model
            brand = _key(product.get("brand"))
            if brand and seller:
                group.setdefault(brand, {}).setdefault(seller, product)
        elif pair_brands or pair_sellers:
            secondary = _key(product.get("brand")) if pair_brands else seller
            if secondary:
                group.setdefault(key, {}).setdefault(secondary, product)
        else:
            group.setdefault(key, product)
    candidates = max(groups.values(), key=len, default={})
    if pair_brands or pair_sellers:
        matched = cheapest_assignment(request, candidates) if combined(eligible) else _assign_secondary(candidates)
        if pair_brands and pair_sellers:
            unique = {}
            for item in matched:
                unique.setdefault(by_model[id(item)], item)
            return list(unique.values())
        return matched
    return list(candidates.values())


def _assign_secondary(candidates):
    """Match distinct units to distinct brands or sellers without reusing a witness."""
    assigned = {}

    def allocate(primary, seen):
        for secondary in candidates[primary]:
            if secondary in seen:
                continue
            seen.add(secondary)
            if secondary not in assigned or allocate(assigned[secondary], seen):
                assigned[secondary] = primary
                return True
        return False

    for primary in candidates:
        allocate(primary, set())
    return [candidates[primary][secondary] for secondary, primary in assigned.items()]
