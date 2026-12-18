"""Single-item and selected-set cost constraints. All amounts stay in their source currency."""
from dataclasses import dataclass
from decimal import Decimal
import re

from .shopping import (
    Ceiling, _AGGREGATE, _AMOUNT, _CURRENCY_WORD, _mentions_price, _PERIODIC, norm, price_ceiling,
)

_MONEY = rf"(?:(?:[₦€£$¥₹₩]|[A-Z]{{3}})\s*{_AMOUNT}|{_AMOUNT}\s*(?:{_CURRENCY_WORD.pattern}|[A-Z]{{3}})\b)"
_ORDER_AMOUNT = re.compile(
    rf"({_MONEY}) (?:combined|total|together|for (?:the )?(?:pair|set|order)|between them|across (?:both|all))\b",
    re.I)
_FLOOR = re.compile(
    rf"(?<!no )(?<!not )\b(above|over|more than|greater than|at least|no less than|not less than|between|from) ({_MONEY})"
    r"(?=$|[ .!?,;])", re.I)
_TRANSPORT = r"(?:shipping|delivery|postage|freight)"
_DELIVERY = re.compile(
    rf"\b(?:(?:including|inclusive of|after|plus|with) (?:all |the )?{_TRANSPORT}|"
    rf"{_TRANSPORT} (?:fees? |costs? |charges? )?(?:included|inclusive)|delivered price)\b", re.I)
_FREE = re.compile(rf"\bfree {_TRANSPORT}\b", re.I)
_FEE = re.compile(r"\d{1,12}(?:\.\d{1,6})?")


def _freight(item):
    rate = item.get("shipping_rate")
    if rate:
        if rate.get("currency") == item["currency"] and _FEE.fullmatch(rate.get("value", "")):
            return Decimal(rate["value"])
    elif _FREE.fullmatch(norm(item.get("shipping"))):
        return Decimal(0)


@dataclass(frozen=True)
class Pricing:
    requested: bool
    upper: Ceiling | None
    lower: Ceiling | None = None
    combined: bool = False
    freight: str = ""

    @property
    def simple(self):
        return not self.lower and not self.combined

    def assess(self, product):
        price = Decimal(product["price"]) if product["price"] else None
        currency = product["currency"]
        fee = _freight(product) if self.freight else Decimal(0)
        known = price is not None and fee is not None and (
            not self.requested or self.upper is not None and currency == self.upper.currency)
        total = price + fee if known else None
        status = "unknown"
        if known:
            allowed = (self.freight != "free" or fee == 0) and (
                not self.upper or self.upper.permits(total, currency))
            if self.lower:
                allowed &= total > self.lower.value if self.lower.strict else total >= self.lower.value
            status = ("candidate" if self.combined else "met") if allowed else "not_met"
        return {
            "status": status, "currency": currency, "amount": format(total, "f") if total is not None else None,
            "freight": format(fee, "f") if self.freight and fee is not None else None,
            "combined": self.combined, "upper": format(self.upper.value, "f") if self.upper else None,
            "strict": self.upper.strict if self.upper else None,
            "lower": format(self.lower.value, "f") if self.lower else None,
            "lower_strict": self.lower.strict if self.lower else None,
        }


def pricing(question, country):
    """Resolve one interval or one combined ceiling. Unbound money stays unverified."""
    text = " ".join(question.split())
    # Only a modifier attached to an amount changes the cost basis.
    # A user may also ask to compare items together at a per-item price.
    text = _ORDER_AMOUNT.sub(lambda m: m[1] + " in total" if _mentions_price(m[1]) else m[0], text)
    freight = "free" if _FREE.search(text) else "include" if _DELIVERY.search(text) else ""
    requested, upper = price_ceiling(text, country)
    if upper or not requested:
        return Pricing(requested, upper, freight=freight)
    unknown = Pricing(True, None, freight=freight)
    if _AGGREGATE.search(text):
        if re.search(r"\b(?:each|per (?:unit|item))\b", text, re.I):
            return unknown
        reduced = _AGGREGATE.sub(lambda m: "budget" if "budget" in m[0].casefold() else " ", text)
        _, upper = price_ceiling(reduced, country)
        return Pricing(True, upper, combined=True, freight=freight) if upper else unknown
    bounds = [m for m in _FLOOR.finditer(text) if _mentions_price(m[2])]
    if len(bounds) != 1:
        return unknown
    floor = bounds[0]
    relation = floor[1].casefold()
    _, limit = price_ceiling("at most " + floor[2], country)
    tail = text[floor.end():].lstrip()
    if not limit or _PERIODIC.match(tail) or re.match(r"or\b", tail, re.I):
        return unknown
    if relation in {"from", "between"}:
        separator = "to" if relation == "from" else "and"
        if not tail.casefold().startswith(separator + " "):
            return unknown
        tail = "at most " + tail[len(separator):]
    _, upper = price_ceiling(text[:floor.start()] + " " + tail, country)
    if not upper or upper.currency != limit.currency:
        return unknown
    strict = relation in {"above", "over", "more than", "greater than"}
    lower = Ceiling(limit.currency, limit.value, strict)
    if lower.value > upper.value or lower.value == upper.value and (lower.strict or upper.strict):
        return unknown
    return Pricing(True, upper, lower, freight=freight)


def combined(items):
    return bool(items and items[0].get("purchase_cost", {}).get("combined"))


def by_cost(item):
    return Decimal(item["purchase_cost"]["amount"])


def affordable(request, items):
    """Charge each selected observation once, after deduplication and seller assignment."""
    if not combined(items):
        return items
    if request.minimum < 2 or request.unit != "products":
        return []
    cost = items[0]["purchase_cost"]
    limit = Ceiling(cost["currency"], Decimal(cost["upper"]), cost["strict"])
    selected = []
    total = Decimal(0)
    for item in sorted(items, key=by_cost)[:request.minimum]:
        total += by_cost(item)
        if not limit.permits(total, item["currency"]):
            break
        selected.append(item)
    return selected


def cheapest_assignment(request, candidates):
    """Minimize a selected set with distinct rows and columns.

    A cardinality-only match can exchange a cheap witness for an expensive
    one while assigning a second seller. Starting from the empty matching,
    find the least additional cost of one more witness. Traversing a matched
    column refunds its old row, so a path may reassign earlier choices.
    """
    matched = {}
    selected = []
    while len(matched) < min(len(candidates), request.minimum):
        owner = {column: row for row, column in matched.items()}
        delta = dict.fromkeys((row for row in candidates if row not in matched), Decimal(0))
        best = {}
        # A shortest alternating path visits each current match at most
        # once. Bound relaxation by the size of the inventory, not the user count.
        for _ in range(len(matched) + 1):
            changed = False
            for row, cost in tuple(delta.items()):
                for column, item in candidates[row].items():
                    added = cost + by_cost(item)
                    if column in best and added >= best[column][0]:
                        continue
                    best[column] = added, row
                    if column in owner:
                        prior = owner[column]
                        delta[prior] = added - by_cost(candidates[prior][column])
                        changed = True
            if not changed:
                break
        end = min((col for col in best if col not in owner), key=lambda c: best[c][0], default=None)
        if end is None:
            break
        for _ in range(len(matched) + 1):
            row = best[end][1]
            matched[row], end = end, matched.get(row)
            if end is None:
                break
        else:
            break
        proposed = [candidates[row][column] for row, column in matched.items()]
        if len(affordable(request, proposed)) < len(proposed):
            break
        selected = proposed
    return selected


def selected_total(items):
    if combined(items):
        cost = items[0]["purchase_cost"]
        return {"amount": format(sum(map(by_cost, items)), "f"), "currency": cost["currency"],
                "upper": cost["upper"], "strict": cost["strict"]}
