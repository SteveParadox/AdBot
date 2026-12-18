"""Veto unsupported offer fields using current, source-local statements.

Only the immutable, observed quote can be cited. An adjacent pronoun is
resolved in this veto index alone and never becomes a new observation.
"""

from collections import defaultdict
from decimal import Decimal
from itertools import zip_longest
import re

from .graph import Observations
from .integrity import MONEY, NUMBER, quantities
from .measurement_frame import field_measurement, name
from .shopping import _dollar, _mentions_price


_POSITION = re.compile(r"normalized-text:block-(\d+):sentence-(\d+)")
_CONDITION = (r"(?:(?:factory|brand)[ -])?new|(?:previously )?used|second[ -]hand|pre[ -]owned|"
              r"(?:(?:factory|certified)[ -])?refurbished|open[ -]box|damaged")
_STOCK = r"in[ -]stock|out[ -]of[ -]stock|sold[ -]out|discontinued|unavailable|available"
_ORDER = r"(?:pre|back)[ -]?order(?:s|ed)?|pre[ -]?sale"
_QUALIFIER = r"(?:(?:now|currently|temporarily|still|only|exclusively|also) ){0,2}"
_PREDICATE = re.compile(
    rf"{_QUALIFIER}(?:(?:is|are|comes|remains) |(?:can|must|may) {_QUALIFIER}be |[:–-] )?{_QUALIFIER}"
    rf"(?P<negative>not |no longer )?{_QUALIFIER}(?:(?:sold|listed|offered) as )?"
    rf"(?:(?:in )?(?P<condition>{_CONDITION})(?: condition)?"
    rf"|(?:(?:available {_QUALIFIER}for|available by|on|by) )?(?P<order>{_ORDER})"
    rf"|(?P<stock>{_STOCK})(?: (?:to order|for (?:immediate )?(?:purchase|sale|delivery|dispatch|shipping)))?)"
    r"(?: only| now| today| online)?[.!]?$")
_CONTRAST = r"(?:rather than|instead of|as opposed to)"
_COORDINATE = re.compile(rf"([,;] (?:(?:and|but|yet|{_CONTRAST}) )?| (?:and|but|yet|{_CONTRAST}) )")
_DENIED_ALTERNATIVE = re.compile(_CONTRAST)
_VOLATILE = re.compile(
    rf"\b(?:{_STOCK}|{_ORDER}|(?:is|are|condition|as|in)[: ]+{_QUALIFIER}(?:not |no longer )?(?:{_CONDITION})"
    rf"|(?:{_CONDITION}) (?:units?|condition)|deposits?|down payments?|instalments?|installments?)\b", re.I)
_FINANCE = re.compile(
    r"\b(?:deposits?|down payments?|instalments?|installments?|rent(?:al)?|monthly|weekly|"
    r"per (?:month|week|year|day)|a (?:month|week|year|day))\b")
_BOUND = re.compile(r"^(?:now |currently )?(?:costs?|is|are|can|must|may|comes|remains|requires|price|has a price)\b|^[:–-] ")
_UNAVAILABLE = {"Out of stock", "Sold out", "Discontinued"}
_ORDER_ONLY = {"Preorder", "Backorder", "Presale"}
_EXCLUDING = re.compile(r",? (?:before|prior to|excluding|without|plus|exclusive of) ", re.I)
_CHARGE = re.compile(r"tax(?:es)?|vat|shipping|delivery|postage|freight|handling|fees?|(?:sur)?charges?|costs?|extras?")
_PHRASE = re.compile(r"[a-z-]+(?: [a-z-]+){0,8}")
_EACH = re.compile(r" (?:each|apiece|per (?:unit|item|piece))[.!]?$", re.I)


def volatile(text):
    """Changing commercial statements are unsafe as long-lived factual hints."""
    if not isinstance(text, str):
        return True
    return bool(_VOLATILE.search(text) or _mentions_price(text) or any(
        m["currency"] or (m["unit"] or "").upper() in MONEY for m in NUMBER.finditer(text)))


def interleave_evidence(rows):
    """Preserve source order within each type while spreading prose across batches."""
    records = [r for r in rows if r["kind"] != "quote"]
    quotes = [r for r in rows if r["kind"] == "quote"]
    return [row for pair in zip_longest(records, quotes) for row in pair if row is not None]


def _conflicting_state(state, item, denied):
    negative = bool(state["negative"]) != denied
    if condition := state["condition"]:
        value = re.sub(r"^(?:factory|brand|certified|previously) ", "", condition.replace("-", " "))
        if value in {"second hand", "pre owned"}:
            value = "used"
        observed = item["variant"]["condition"]
        if observed != "unknown" and (value != observed) != negative:
            return "condition"
    elif state["order"]:
        # An order for future fulfillment cannot witness current stock.
        if (item["availability"] in _ORDER_ONLY) == negative:
            return "availability"
    else:
        available = (state["stock"].replace("-", " ") in {"in stock", "available"}) != negative
        if (available and item["availability"] in _UNAVAILABLE
                or not available and item["availability"] not in _UNAVAILABLE):
            return "availability"


def _state_conflict(predicate, item):
    # A coordinated state may continue the same actor. Stop immediately at
    # a new subject or action so "includes new batteries" cannot change it.
    clauses = ["", *_COORDINATE.split(predicate, maxsplit=3)]
    for connector, clause in zip(clauses[::2], clauses[1::2], strict=True):
        if not (state := _PREDICATE.fullmatch(clause)):
            break
        if issue := _conflicting_state(state, item, bool(_DENIED_ALTERNATIVE.search(connector))):
            return issue


def _base_price(quote):
    """Only base-price modifiers can be removed from a current comparison.

    A preposition alone cannot distinguish an extra charge from an earlier
    price before a sale. Check the noun of every coordinated expense, keeping
    dates, unknown phrases, bundled totals and recurring rates in scope.
    """
    for marker in _EXCLUDING.finditer(quote):
        if not NUMBER.search(quote, 0, marker.start()):
            continue
        tail = quote[marker.end():].rstrip(".!").casefold()
        charges = re.split(r", (?:and )?| (?:and|&) ", tail, maxsplit=3)
        if all(_PHRASE.fullmatch(c) and (_CHARGE.fullmatch(c.rpartition(" ")[2])
                                         or "optional" in c.split()[:-1]) for c in charges):
            quote = quote[:marker.start()]
            break
    return _EACH.sub("", quote)


def _position(row):
    if pos := _POSITION.fullmatch(row.get("location", "")):
        return int(pos[1]), int(pos[2])


def _actor(text, owners):
    for owner in owners:
        if text.startswith(owner + " ") or text.startswith(owner + ":"):
            predicate = text[len(owner):].lstrip()
            if _BOUND.match(predicate):
                return owner, predicate
    return "", ""


def _scoped(quotes, items):
    """Only an immediately preceding explicit actor in the same block can bind 'it'."""
    owners = sorted({name(p["name"]) for p in items}, key=len, reverse=True)
    previous = {}
    direct = {}
    for key, row in quotes.items():
        actor, predicate = _actor(name(row["quote"]), owners)
        if actor:
            direct[key] = actor, predicate
            if position := _position(row):
                previous[position] = actor
    observations = dict(quotes)
    for key, row in quotes.items():
        if key in direct or not (position := _position(row)):
            continue
        actor = previous.get((position[0], position[1] - 1))
        text = name(row["quote"])
        if not actor or not text.startswith(("it ", "its ")):
            continue
        predicate = text.partition(" ")[2].removeprefix("purchase ")
        if _BOUND.match(predicate):
            direct[key] = actor, predicate
            observations[key] = {"quote": f"{actor} {predicate}"}
    for key, row in observations.items():
        # Feed only the veto index a projected base price. The original
        # quote remains the sole citable observation.
        quote = row["quote"]
        normalized = _base_price(quote)
        if normalized != quote:
            observations[key] = {"quote": normalized}
    return Observations(observations), direct


def _issues(item, indexed, direct):
    actor = name(item["name"])
    price = Decimal(item["price"])
    currencies = [item["currency"]]
    if item["market"] and _dollar(item["market"]) == item["currency"]:
        # The shared measurement parser deliberately preserves bare '$'.
        # Only the active market can make it comparable to this ISO price.
        currencies.append("$")
    issues = defaultdict(set)
    for unit in currencies:
        if reading := field_measurement(actor, "price", (unit, price)):
            if contrary := indexed.contrary_measurement(reading):
                issues["price"].update(contrary)
    for key, (owner, predicate) in direct.items():
        if actor != owner:
            continue
        if kind := _state_conflict(predicate, item):
            issues[kind].add(key)
        # A deposit or recurring charge cannot establish a purchase price.
        if _FINANCE.search(predicate) and any(
                (unit or "").partition("/")[0] in currencies and amount == price
                for unit, amount in quantities(predicate)):
            issues["price"].add(key)
    return {kind: sorted(ids) for kind, ids in issues.items()}


def offer_conflicts(products, evidence):
    """Compare statements on the product's own page, including uncited counterevidence."""
    pages = defaultdict(list)
    for item in products:
        if item["price"] and item["evidence_id"] in evidence:
            pages[item["source_id"]].append(item)
    quotes = defaultdict(dict)
    for key, row in evidence.items():
        source = row["source_id"]
        if source in pages and row["kind"] == "quote" and volatile(row["quote"]):
            quotes[source][key] = row
    conflicts = {}
    for source, rows in quotes.items():
        indexed, direct = _scoped(rows, pages[source])
        for item in pages[source]:
            if issues := _issues(item, indexed, direct):
                conflicts[item["evidence_id"]] = issues
    return conflicts
