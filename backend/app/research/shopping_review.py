"""Independent purchase evidence checks at initial ranking, resume and publication."""

import json
import re

from .coverage import fact_audit
from .evidence import _offer_url, market_hint, rank_products, valid_reference
from .ranking import supporting_lineages
from .requirements import source_limit
from .shopping import norm
from .shopping_request import distinct, purchase_request


def shopping_question(question, context, intent):
    """Use only active user constraints. A retailer's name can never set a budget."""
    if intent != "follow_up":
        return question
    return " ".join(p for p in (question, context["constraints"]) if p)


def _bound(product, evidence, sources, country):
    key = product["evidence_id"]
    if not valid_reference(key, evidence, sources):
        return False
    row = evidence[key]
    source = sources[row["source_id"]]
    origin = re.fullmatch(r"(dom|json-ld):Product\[\d+\]\.offers\[\d+\]", row["location"])
    if not origin or row["kind"] != "structured" or source["id"] != product["source_id"]:
        return False
    observed = json.loads(row["quote"])
    offer = observed["offer"]
    stamp = row["offer_observation"]
    expected = {
        "extraction_method": origin[1], "url": _offer_url(source, offer), "name": observed["product"],
        "model": observed["model"], "brand": observed["brand"], "gtin": observed.get("gtin", ""),
        "category": observed["category"], "variant": observed["variant"],
        "specifications": observed["specifications"], "review_summary": observed.get("rating", {}),
        "retailer": offer.get("seller") or source["domain"], "market": country,
        "last_verified": source["retrieved_at"], "shipping": offer.get("shipping"), "warranty": offer.get("warranty"),
        "offer_observed_at": stamp["observed_at"], "offer_valid_until": stamp["valid_until"],
    }
    if stamp["valid_until"] != offer.get("priceValidUntil") or any(product[k] != v for k, v in expected.items()):
        return False
    if stamp["volatile_fields"] != bool(offer.get("price") or offer.get("availability")):
        return False
    # Expiry can redact volatile data. It cannot change an observed value or
    # promote an unknown market into an explicitly deliverable destination.
    redacted = product["offer_freshness"] == "stale_or_unknown"
    if any(product[k] != (None if redacted else offer.get(field))
           for k, field in (("price", "price"), ("currency", "priceCurrency"), ("availability", "availability"))):
        return False
    if product["price"]:
        market = market_hint(country, source, offer)
        if market != product["geographic_match"] or market == "excluded" or (country and market == "unknown"):
            return False
    return True


def bound_inventory(products, evidence, sources, country, maximum):
    """Reject mismatches before a recovered or copied card can become a new witness."""
    try:
        return (isinstance(products, list) and len(products) <= maximum
                and len({p["evidence_id"] for p in products}) == len(products)
                and all(_bound(p, evidence, sources, country) for p in products))
    except (KeyError, TypeError, AttributeError, ValueError, RecursionError):
        return False


def limited_products(products, question, country):
    """For an explicit upper count, present a ranked, qualifying subset."""
    request = purchase_request(question)
    if request.maximum is None or request.unresolved:
        return products
    selected = distinct(request, [p for p in products if request.eligible(p)])[:request.maximum]
    return rank_products(selected, question, country)


def _mentions(fact, product):
    if product["evidence_id"] in fact["evidence"]:
        return True
    text = " ".join(fact["text"].split()).casefold()
    return any(name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text)
               for name in (norm(product["name"]), norm(product["model"])) if len(name) >= 2)


def objective_checks(question, products, claims, evidence, sources):
    """Count direct, ranked observation witnesses separately from narrative claims."""
    request = purchase_request(question)
    selected = distinct(request, [p for p in products if request.eligible(p)])
    missing = []
    if request.unresolved:
        missing.append("purchase_scope")
    if len(selected) < request.minimum:
        missing.append("purchase_count")
    if request.maximum is not None and len(products) > request.maximum:
        missing.append("maximum_purchase_count")
    facts = [row for row in claims if row["kind"] == "fact"]
    observed = {i: evidence[i] for fact in facts for i in fact["evidence"]}
    groups = set(supporting_lineages(observed, evidence, sources).values())
    if not facts:
        missing.append("factual_evidence")
    elif len(groups) < 2:
        missing.append("independent_factual_sources")
    if selected and not any(_mentions(f, p) for f in facts for p in selected):
        missing.append("purchase_relevance")
    if required := source_limit((question,)):
        if required.unresolved or len(groups) < required.minimum:
            missing.append("source_count")
        if required.maximum is not None and len(groups) > required.maximum:
            missing.append("maximum_source_count")
    assertions = [{"text": f["text"], "evidence_ids": f["evidence"]} for f in facts]
    counts = fact_audit(question, (), assertions, observed)
    missing.extend(check["gap"] for check in counts if check["gap"])
    return {
        "missing": list(dict.fromkeys(missing)),
        "fact_requirements": [{k: row[k] for k in ("minimum", "maximum", "verified", "gap")} for row in counts],
        "shopping": {
            "unit": request.unit, "minimum": request.minimum, "maximum": request.maximum,
            "verified": len(selected), "shortfall": max(request.minimum - len(selected), 0),
            "evidence_ids": [p["evidence_id"] for p in selected],
        },
    }


def current_review(runner):
    """Recompute a small, bounded receipt from the frozen request and public proof."""
    result = runner.result
    country = runner.context["country"]
    question = shopping_question(runner.question.question, runner.context, runner.intent)
    products = result["products"]
    evidence = {row["id"]: row for row in result["evidence"]}
    sources = {row["id"]: row for row in result["sources"]}
    if not bound_inventory(products, evidence, sources, country, 20):
        return False
    if rank_products([p.copy() for p in products], question, country) != products:
        return False
    expected = objective_checks(question, products, result["claims"], evidence, sources)
    verdict = result["verification"]
    return (expected == result["evidence_graph"]["objective_checks"]
            and verdict["shopping"] == expected["shopping"]
            and set(expected["missing"]) <= set(verdict["missing"])
            and not (verdict["complete"] and verdict["missing"]))
