"""Deterministic provenance, shopping offers and independently checked claims."""

import hashlib
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit, urlunsplit

import pycountry
from courlan import extract_domain

from .comparison import comparison_number_supported
from .integrity import (claim_freshness, freshness_status, observed_offer_time,
                        offer_is_current, quoted_support)
from .offer_costs import pricing
from .offer_observations import volatile
from .measurement_frame import name as actor_name
from .policy import PublicPolicy, canonical_key
from .retrieval import clean
from .ranking import lexical_scores, source_signals, supporting_groups
from .statements import subject_supported
from .search import terms
from .shopping import comparable_identity, condition_value, suitability
from .shopping_request import distinct, purchase_request


def source_domain(url):
    return extract_domain(url, fast=False, blacklist=None) or urlsplit(url).hostname


def quote_id(source_id, location, quote):
    return hashlib.sha256(f"{source_id}:{location}:{quote}".encode()).hexdigest()[:16]


def source_id(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def source_record(doc, query, provider):
    return {
        "id": source_id(doc.url),
        "url": doc.url, "canonical_url": doc.canonical, "title": doc.title,
        "domain": urlsplit(doc.url).hostname, "independence_group": source_domain(doc.url),
        "published_at": doc.published, "modified_at": doc.modified,
        "retrieved_at": doc.retrieved, "content_hash": doc.digest, "query": query,
        "metadata": doc.metadata, "provider": provider,
        "credibility": source_signals(doc.url, doc.metadata),
    }


def quote_record(source, quote, location, kind="quote"):
    return {
        "id": quote_id(source["id"], location, quote),
        "source_id": source["id"], "source_url": source["url"], "source_title": source["title"],
        "quote": quote, "location": location, "kind": kind,
        "retrieved_at": source["retrieved_at"], "published_at": source["published_at"],
        "content_hash": source["content_hash"], "query": source["query"], "source_metadata": source["metadata"],
    }


def _table_candidates(rows, keywords):
    """Keep the observed first row as context, never as a body measurement."""
    headers = {(r.get("page"), r["table"]): r["cells"] for r in rows if r["row"] == 1}
    for row in rows:
        page, table, number = row.get("page"), row["table"], row["row"]
        first = headers.get((page, table))
        if number == 1 or not first or len(first) != len(row["cells"]):
            continue
        observed = {"cells": row["cells"], "first_row": first}
        quote = json.dumps(observed, ensure_ascii=False, separators=(",", ":"))
        score = len(terms(" ".join(first)) & keywords) + 2 * len(terms(" ".join(row["cells"])) & keywords)
        if score and len(quote) <= 1400:
            prefix = f"pdf:page-{page}" if page else "html"
            yield score, page, quote, f"{prefix}:table-{table}:row-{number}", "structured"


def pdf_evidence(doc, source, question):
    keywords = terms(question) | terms(source["query"])
    candidates = []
    for block, loc in zip(doc.blocks, doc.block_locations):
        for offset, quote in enumerate(re.split(r"(?<=[.!?])\s+", block), 1):
            quote = quote.strip()
            score = len(terms(quote) & keywords)
            if score and 25 <= len(quote) <= 460:
                candidates.append((score, loc["page"], quote,
                                   f"pdf:page-{loc['page']}:line-{loc['line']}:sentence-{offset}", "quote"))
    candidates.extend(_table_candidates(doc.table_rows, keywords))
    candidates.sort(key=lambda row: (-row[0], row[1], row[3]))
    unique = {}
    per_page = Counter()
    # Diversity prevents one long page from overwhelming a multi-page report.
    for _, page, quote, location, kind in candidates:
        key = (page, quote.casefold())
        if key in unique or per_page[page] >= 3:
            continue
        unique[key] = {**quote_record(source, quote, location, kind), "page": page}
        per_page[page] += 1
        if len(unique) >= 12:
            break
    return list(unique.values())


def _offer_text(rows, doc):
    for row in rows:
        if row["kind"] == "quote" and volatile(row["quote"]):
            row["offer_observation"] = {
                "observed_at": observed_offer_time(doc.retrieved, doc.cache_headers),
                "valid_until": None, "volatile_fields": True,
            }
    return rows


def text_evidence(doc, source, question, *, shopping=False, offers=None, withheld_offers=None):
    """Select source rows, reporting any missing commercial context to the caller."""
    if doc.metadata.get("document_type") == "pdf":
        rows = pdf_evidence(doc, source, question)
        return _offer_text(rows, doc) if shopping else rows
    keywords = terms(question) | terms(source["query"])
    # Rank exact source-local identities independently of question tokens.
    # A plural request can have no lexical overlap with a singular offer.
    if offers is None:
        offers = doc.products[:12] if shopping else ()
    scopes = {p["name"]: re.compile(rf"(?<!\w){re.escape(actor)}(?!\w)")
              for p in offers if (actor := actor_name(p["name"]))}
    withheld = set() if withheld_offers is None else withheld_offers
    scored = []
    for block_number, block in enumerate(doc.blocks, 1):
        context_score = int(bool(terms(block) & keywords))
        normalized = actor_name(block) if scopes else ""
        linked = tuple(owner for owner, pattern in scopes.items() if pattern.search(normalized))
        for offset, quote in enumerate(re.split(r"(?<=[.!?])\s+", block), 1):
            quote = quote.strip()
            score = len(terms(quote) & keywords) * 2 + context_score
            # Preserve concise label/value facts. A matching paragraph
            # cannot make an otherwise unrelated short field relevant.
            field = (score > context_score and 8 <= len(quote) < 35
                     and re.fullmatch(r"[^:]{2,}:\s+\S.*", quote))
            # Concise stock and price corrections in the same passage may
            # qualify or contradict a longer statement about a product.
            commercial = shopping and len(quote) >= 4 and volatile(quote)
            if linked and commercial and len(quote) > 460:
                withheld.update(linked)
            priority = 0
            if linked:
                sentence = actor_name(quote)
                priority = 2 if commercial else int(any(scopes[key].search(sentence) for key in linked))
            if (score or priority) and len(quote) <= 460 and (len(quote) >= 35 or field or commercial):
                scored.append((score, block_number, offset, quote, priority, linked))
    relevance = lexical_scores(question, [row[3] for row in scored])
    ordered = sorted(zip(relevance, scored), key=lambda p: (-p[1][4], -p[0], -p[1][0], p[1][1], p[1][2]))
    unique = {}
    limit = 8 if shopping else 4
    for _, (_, block, offset, quote, priority, linked) in ordered:
        # A repeated pronoun in two passages can refer to different items.
        key = (quote.casefold(), doc.blocks[block - 1].casefold()) if priority == 2 else quote.casefold()
        if key in unique:
            continue
        if priority == 2 and len(unique) >= 12:
            withheld.update(linked)
            continue
        if priority < 2 and len(unique) >= limit:
            break
        unique[key] = quote_record(source, quote, f"normalized-text:block-{block}:sentence-{offset}")
    tables = sorted(_table_candidates(doc.table_rows, keywords), key=lambda row: -row[0])
    for _, _, quote, location, kind in tables:
        if len(unique) >= 12:
            break
        if quote not in unique:
            unique[quote] = quote_record(source, quote, location, kind)
    rows = list(unique.values())
    return _offer_text(rows, doc) if shopping else rows


AVAILABILITY = {
    "InStock": "In stock", "OutOfStock": "Out of stock", "LimitedAvailability": "Limited availability",
    "PreOrder": "Preorder", "PreSale": "Presale", "BackOrder": "Backorder",
    "Discontinued": "Discontinued", "SoldOut": "Sold out", "OnlineOnly": "Online only",
}


def market_hint(country, source, offer):
    if not country:
        return "unknown"
    if offer.get("doesNotShip"):
        return "excluded"
    if offer.get("country"):
        return "explicit" if country == offer["country"] else "excluded"
    if source["domain"].endswith("." + country.lower()):
        return "domain_hint"
    market_currency = {"NG": "NGN", "GB": "GBP", "CA": "CAD", "AU": "AUD", "JP": "JPY",
                       "IN": "INR", "ZA": "ZAR", "KE": "KES", "GH": "GHS", "BR": "BRL"}.get(country)
    if market_currency and offer.get("priceCurrency", "").upper() == market_currency:
        return "currency_hint"
    return "unknown"


COUNTRY_NAMES = {
    entry.name.casefold(): entry.alpha_2 for entry in pycountry.countries if len(entry.name) > 3
}
COUNTRY_NAMES.update({
    "united states": "US", "usa": "US", "united kingdom": "GB", "uk": "GB", "nigerian": "NG",
    "south korea": "KR", "vietnam": "VN", "taiwan": "TW", "russia": "RU", "iran": "IR",
})
COUNTRY_PATTERN = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(value) for value in sorted(COUNTRY_NAMES, key=len, reverse=True)) + r")(?!\w)",
    re.I,
)


def country_from(question, country=None):
    if country:
        return country
    if re.search(r"\b(naira|ngn)\b|₦", question, re.I):
        return "NG"
    # An unqualified mention of a country can be part of the subject. Search
    # hints are inferred only from locality phrases or a retailer nationality.
    match = COUNTRY_PATTERN.search(question)
    if match and (re.search(r"\b(in|for|about|from|within|to)\s+(the\s+)?$", question[:match.start()], re.I)
                  or match.group().casefold() == "nigerian"):
        return COUNTRY_NAMES[match.group().casefold()]
    return None


def _offer_url(source, offer):
    url = source["url"]
    if offer.get("url"):
        try:
            candidate = PublicPolicy().check(urljoin(url, offer["url"]))
            if urlsplit(candidate).hostname == source["domain"]:
                return candidate
        except ValueError:
            pass
    return url


def product_evidence(doc, source, country):
    products, evidence = [], []
    for index, raw in enumerate(doc.products):
        if not raw["name"]:
            continue
        for offer_index, offer in enumerate(raw["offers"] or [{}]):
            product_url = _offer_url(source, offer)
            geo = market_hint(country, source, offer)
            if geo == "excluded" or (country and geo == "unknown"):
                continue
            currency = offer.get("priceCurrency", "").upper()
            price, valid_until = None, offer.get("priceValidUntil")
            observed_at = observed_offer_time(doc.retrieved, doc.cache_headers)
            current = offer_is_current(observed_at, valid_until)
            if currency and currency != "XXX" and pycountry.currencies.get(alpha_3=currency) and current:
                try:
                    raw_price = offer.get("price", "")
                    if not re.fullmatch(r"\d{1,12}(?:\.\d{1,6})?", raw_price):
                        raise InvalidOperation
                    price = str(Decimal(raw_price).normalize()) if "." in raw_price else raw_price
                    price = format(Decimal(price), "f") if Decimal(price) > 0 else None
                except InvalidOperation:
                    pass
            availability = offer.get("availability", "")
            status = None
            if re.fullmatch(r"(?:https?://(?:www\.)?schema\.org/)?[A-Za-z]+", availability):
                status = AVAILABILITY.get(availability.rsplit("/", 1)[-1])
            if not current:
                status = None
            gtin = raw["gtin"] or raw["gtin13"] or raw["gtin14"]
            variant = {k: raw[k] for k in ("sku", "mpn", "color", "size") if raw[k]}
            offer_condition = condition_value(offer.get("itemCondition"))
            product_condition = condition_value(raw.get("itemCondition"))
            variant["condition"] = (offer_condition if product_condition == "unknown" else product_condition
                                    if offer_condition == "unknown" else offer_condition
                                    if offer_condition == product_condition else "unknown")
            data = {
                "name": raw["name"], "brand": raw["brand"], "model": raw["model"], "gtin": gtin, "variant": variant,
                "specifications": {k: v for k, v in raw["specs"].items() if v},
                "price": price, "currency": currency if price is not None else None,
                "retailer": offer.get("seller") or source["domain"], "availability": status, "url": product_url,
                "seller_observed": bool(offer.get("seller")),
                "warranty": offer.get("warranty") or None, "shipping": offer.get("shipping") or None,
                "review_summary": raw["rating"], "last_verified": doc.retrieved,
                "offer_observed_at": observed_at, "offer_valid_until": valid_until or None,
                "offer_freshness": "recent_observation" if current else "stale_or_unknown",
                "geographic_match": geo, "market": country, "source_id": source["id"],
                "extraction_method": raw.get("origin", "json-ld"), "category": raw.get("category", ""),
            }
            origin = raw.get("origin", "json-ld")
            observed_fields = {k: v for k, v in offer.items() if v and k not in {"price", "priceCurrency", "availability"}}
            if price is not None:
                observed_fields.update(price=price, priceCurrency=currency)
                if offer.get("shippingRate"):
                    data["shipping_rate"] = offer["shippingRate"]
            else:
                observed_fields.pop("shippingRate", None)
            if status:
                observed_fields["availability"] = status
            observation = {"product": raw["name"], "offer": observed_fields,
                           "specifications": data["specifications"], "variant": variant,
                           "brand": raw["brand"], "model": raw["model"], "category": raw.get("category", ""),
                           "product_condition": raw.get("itemCondition", "")}
            if gtin:
                observation["gtin"] = gtin
            if raw["rating"]:
                observation["rating"] = raw["rating"]
            if origin == "dom":
                # Price and stock appear only in the validated offer object.
                raw_fields = raw.get("observations", {})
                observation["observed_fields"] = {k: v for k, v in raw_fields.items()
                                                  if k not in {"price_text", "currency_label", "fields"}}
                if price is not None and raw_fields.get("price_text"):
                    observation["observed_fields"]["price_text"] = raw_fields["price_text"]
                observation["observed_fields"]["fields"] = {k: v for k, v in raw_fields.get("fields", {}).items()
                                                             if k != "Availability"}
            structured = quote_record(
                source, json.dumps(observation, ensure_ascii=False),
                f"{origin}:Product[{index}].offers[{offer_index}]", "structured",
            )
            structured["offer_observation"] = {"observed_at": observed_at, "valid_until": valid_until or None,
                                               "volatile_fields": bool(price is not None or status)}
            data["evidence_id"] = structured["id"]
            products.append(data)
            evidence.append(structured)
    return products, evidence


def _prioritize_distinct(request, ordered):
    """Do not let duplicates exhaust a window before another eligible unit is seen."""
    selected = distinct(request, [item for item in ordered if request.eligible(item)])[:request.minimum]
    keep = {id(item) for item in selected}
    return [*selected, *(item for item in ordered if id(item) not in keep)]


def rank_products(products, question, country=None):
    # Exact offer identity preserves storage, memory, condition and seller
    # differences. The same variation can still be compared across retailers.
    text = question.casefold()
    terms = pricing(question, country_from(question, country))
    request = purchase_request(question)
    unique = {}
    for product in products:
        if "offer_observed_at" in product and not offer_is_current(product["offer_observed_at"], product.get("offer_valid_until")):
            product["price"] = product["currency"] = product["availability"] = None
            product.pop("shipping_rate", None)
            product["offer_freshness"] = "stale_or_unknown"
        key = (canonical_key(product["url"]), product["retailer"], product.get("seller_observed"),
               product["price"], product["currency"],
               product["availability"], product["name"], product.get("brand"), product["model"], product["gtin"],
               json.dumps(product["variant"], sort_keys=True), json.dumps(product["specifications"], sort_keys=True),
               json.dumps(product.get("shipping_rate"), sort_keys=True))
        price = Decimal(product["price"]) if product["price"] else None
        product["budget_requested"] = terms.requested
        product["within_budget"] = None
        product.pop("purchase_cost", None)
        if not terms.simple or terms.freight:
            cost = product["purchase_cost"] = terms.assess(product)
            if terms.simple and terms.upper and cost["status"] != "unknown":
                product["within_budget"] = cost["status"] == "met"
        elif terms.upper:
            product["within_budget"] = terms.upper.permits(price, product["currency"])
        product["suitability"] = suitability(product, question, requested_condition=request.condition,
                                             additional=request.criteria.checks(product))
        product["comparison_group"] = comparable_identity(product)
        unique.setdefault(key, product)
    candidates = list(unique.values())
    status_rank = {"met": 0, "not_requested": 0, "unknown": 1, "not_met": 2}
    unavailable = {"Out of stock", "Sold out", "Discontinued"}
    cheapest = bool(re.search(r"\b(?:cheapest|lowest price|least expensive)\b", text))
    ordered = sorted(candidates, key=lambda p: (
        p["availability"] in unavailable,
        p["within_budget"] is False,
        p["budget_requested"] and p["within_budget"] is None,
        status_rank[p["suitability"]["status"]],
        p["within_budget"] is not True,
        p["price"] is None,
        0 if cheapest else -p["suitability"]["score"],
        p["currency"] or "~",
        Decimal(p["price"]) if p["price"] else Decimal("Infinity"),
        p["url"], p.get("evidence_id", ""),
    ))
    if request.minimum > 1:
        prioritized = _prioritize_distinct(request, ordered)
        if len(prioritized) > 20:
            # Seller assignments can depend on offers outside the display.
            # Resolve ties on the same retained pool seen at publication.
            visible = {id(p) for p in prioritized[:20]}
            prioritized = _prioritize_distinct(request, [p for p in ordered if id(p) in visible])
        ordered = prioritized
    ordered = ordered[:20]
    groups = {}
    for item in ordered:
        identity = item["comparison_group"]
        if identity:
            groups.setdefault((identity, item["currency"]), set()).add(source_domain(item["url"]))
    for item in ordered:
        item["comparable_sources"] = len(groups.get((item["comparison_group"], item["currency"]), ()))
    return ordered


def select_evidence(evidence, sources, char_budget, freshness=None):
    seen = set()
    counts = Counter()
    packed = []
    spend = 0
    if freshness:
        evidence = sorted(evidence, key=lambda row: freshness_status(
            sources[row["source_id"]].get("published_at"), freshness) != "fresh")
    for record in evidence:
        key = record["quote"].casefold()
        group = sources[record["source_id"]]["independence_group"]
        if key in seen:
            continue
        seen.add(key)
        counts[group] += 1
        if len(record["quote"]) > (1400 if record["kind"] == "structured" else 550):
            continue
        quote = record["quote"]
        row = dict(id=record["id"], source=group, quote=quote,
                   date=record["published_at"], kind=record["kind"])
        if freshness:
            row["publication_freshness"] = freshness_status(sources[record["source_id"]].get("published_at"), freshness)
        if record.get("page"):
            row["page"] = record["page"]
        packed.append((counts[group], len(packed), row))
    result = []
    for _, _, row in sorted(packed):
        size = len(json.dumps(row, ensure_ascii=False))
        if spend + size > char_budget:
            continue
        spend += size
        result.append(row)
    return result


def valid_reference(identifier, evidence, sources):
    record = evidence.get(identifier)
    if not record:
        return False
    source = sources.get(record.get("source_id"))
    if not source or source.get("id", record["source_id"]) != record["source_id"]:
        return False
    if {"retrieved_at", "content_hash"} <= source.keys():
        # Every retrieved observation carries these immutable fields.
        # Removing a location must never downgrade one to a minimal record.
        required = {"id", "source_id", "source_url", "content_hash", "location",
                    "retrieved_at", "published_at", "quote", "kind"}
        if not required <= record.keys() or not record["location"]:
            return False
        if source.get("metadata", {}).get("document_type") == "pdf" and "page" not in record:
            return False
    # Retrieved rows are content-addressed. A changed quote or location
    # cannot reuse the old reference after a checkpoint round trip.
    if "location" in record and "content_hash" in record:
        if not isinstance(record.get("quote"), str) or not isinstance(record["location"], str):
            return False
        if identifier != quote_id(record["source_id"], record["location"], record["quote"]):
            return False
    # Legacy unit-test/minimal records may omit redundant provenance; when
    # present these fields must match their authoritative source.
    for field, source_field in (("source_url", "url"), ("content_hash", "content_hash"),
                                ("published_at", "published_at"), ("retrieved_at", "retrieved_at")):
        if field in record and source_field in source and record[field] != source[source_field]:
            return False
    if "id" in record and record["id"] != identifier:
        return False
    if "location" in record and not isinstance(record["location"], str):
        return False
    if "url" in source:
        try:
            if PublicPolicy().check(source["url"]) != source["url"]:
                return False
        except (ValueError, TypeError, AttributeError):
            return False
    if "page" in record:
        page = record["page"]
        metadata = source.get("metadata", {})
        if (metadata.get("document_type") != "pdf" or type(page) is not int
                or not 1 <= page <= metadata.get("pages_examined", 0)
                or not record.get("location", "").startswith(f"pdf:page-{page}:")):
            return False
    if record.get("location", "").startswith("html:table-"):
        cell = re.fullmatch(r"html:table-([1-8]):row-([1-9]\d{0,2})", record["location"])
        limits = source.get("metadata", {}).get("html_table_rows", {})
        if (not cell or record.get("kind") != "structured" or not isinstance(limits, dict)
                or type(limits.get(cell[1])) is not int or not 2 <= int(cell[2]) <= limits[cell[1]] <= 160):
            return False
    return True


def claim_supported(kind, text, quotes):
    """Recheck the final labels, including claims recovered from checkpoints."""
    if not isinstance(text, str) or not text.strip():
        return False
    if kind == "excerpt":
        # The fallback copies the full public observation. A substring
        # can silently drop a qualification, negation or unit.
        return len(quotes) == 1 and text == quotes[0]
    if kind not in ("fact", "inference", "recommendation", "conflict") or not 2 <= len(text) <= 520:
        return False
    if not comparison_number_supported(text, quotes) or not quoted_support(text, quotes):
        return False
    if kind == "conflict":
        # The disagreement path also requires two different groups and a
        # conflicting verifier verdict, and always marks the result partial.
        return True
    if kind == "recommendation":
        # An imperative before an article is an instruction to the reader,
        # not an additional named entity in the evidence.
        if re.match(r"^\w+\s+(?:the|a|an)\s", text):
            text = text[:1].lower() + text[1:]
    return subject_supported(text, quotes)


def verified_claims(proposals, checked, evidence, sources, freshness=None):
    result = []
    checks = {}
    for check in checked.checks:
        if check.claim in checks:
            checks[check.claim] = None
        else:
            checks[check.claim] = check
    for index, claim in enumerate(proposals):
        check = checks.get(index)
        if not check or check.status not in {"supported", "conflicting"} or not check.evidence:
            continue
        ids = list(dict.fromkeys(check.evidence))
        if len(ids) != len(check.evidence) or any(item not in claim.evidence or not valid_reference(item, evidence, sources) for item in ids):
            continue
        groups = supporting_groups(ids, evidence, sources)
        if check.status == "conflicting" and (len(groups) < 2 or claim.kind != "conflict"):
            continue
        if claim.kind == "conflict" and check.status != "conflicting":
            continue
        quotes = [evidence[item]["quote"] for item in ids]
        if not claim_supported(claim.kind, claim.text, quotes):
            continue
        result.append({"text": claim.text, "kind": claim.kind, "evidence": ids,
                       "independent_sources": len(groups),
                       **({"freshness": claim_freshness(ids, evidence, sources, freshness)} if freshness else {})})
    return result


def citation_markdown(claims, evidence, sources, *, require_all=False):
    numbers = {source: i for i, source in enumerate(sources, 1)}
    lines = []
    for claim in claims:
        if not claim.get("evidence") or any(not valid_reference(i, evidence, sources) for i in claim["evidence"]):
            if require_all:
                raise ValueError("Cannot render an unbound citation")
            continue
        references = []
        for identifier in claim["evidence"]:
            record = evidence[identifier]
            source = sources[record["source_id"]]
            page = record.get("page")
            if (source.get("metadata", {}).get("document_type") == "pdf" and type(page) is int
                    and 1 <= page <= source["metadata"].get("pages_examined", 0)):
                url = urlunsplit(urlsplit(source["url"])._replace(fragment=f"page={page}"))
                label = f"{numbers[record['source_id']]} p. {page}"
            else:
                url = source["url"]
                label = str(numbers[record["source_id"]])
            references.append(f"[{label}](<{url}>)")
        citations = " ".join(dict.fromkeys(references))
        # Model text cannot inject additional Markdown claims, links or HTML.
        escaped = re.sub(r"([\\\x60*_\[\]{}()<>#+!|])", r"\\\1", clean(claim["text"], 520))
        label = {"inference": "**Inference.** ", "recommendation": "**Recommendation.** ",
                 "conflict": "**Sources disagree.** ", "excerpt": "**Retrieved excerpt.** "}.get(claim["kind"], "")
        freshness_label = {
            "stale": " **Publication dates outside requested window.**",
            "mixed": " **Mixed publication freshness.**",
            "unknown": " **Publication freshness unestablished.**",
        }.get(claim.get("freshness"), "")
        lines.append(f"{label}{escaped} {citations}{freshness_label}")
    return "\n\n".join(lines)
