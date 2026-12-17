"""Bounded, checkpointable semantic progress; browser identity remains separate."""
import hashlib
import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .research import topic_terms, research_terms


def canonical_url(url, *, record_identity=False):
    parsed = urlsplit(url)
    # Keep all application parameters (including pagination and authentication).
    # Repeated parameter values can be order-sensitive (e.g. sort priorities).
    # Python's stable sort preserves their relative ordering.
    fields = parse_qsl(parsed.query, keep_blank_values=True)
    if record_identity:
        # Only a comparison key. Never navigate to, authorize or cite it.
        # Keep unknown and order-sensitive application parameters. Campaign
        # attribution alone is insufficient proof that two records differ.
        fields = [(key, value) for key, value in fields if key.casefold() not in {
            "utm_source", "utm_medium", "utm_campaign", "utm_id", "utm_term",
            "utm_content", "utm_source_platform", "utm_creative_format", "utm_marketing_tactic",
            "gclid", "msclkid", "fbclid",
        }]
    query = urlencode(sorted(fields, key=lambda pair: pair[0]))
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", query, ""))


def content_fingerprint(page):
    material = [canonical_url(page["url"]), page.get("title"), page.get("headings"),
                [(row.get("heading"), row.get("quote")) for row in page.get("research_chunks", [])]]
    if not page.get("research_chunks"):
        material.append(" ".join(page.get("text", "").split()))
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def assess_page(page, objective, known=()):
    fingerprint = content_fingerprint(page)
    wanted = topic_terms(objective)
    heading = " ".join([page.get("title", ""), *page.get("headings", [])[:12]])
    content = " ".join(row["quote"] for row in page.get("research_chunks", [])) or page.get("text", "")
    score = len(wanted & research_terms(heading + " " + content)) / max(1, len(wanted))
    if (page.get("http_status") or 0) >= 400:
        category = "inaccessible_source"
    elif fingerprint in known:
        category = "duplicate_source"
    elif content and score >= .5:
        category = "directly_relevant_source"
    elif content and score:
        category = "partial_answer_source"
    elif "search" in research_terms(page.get("title", "")):
        category = "search_results"
    elif score:
        category = "supporting_source"
    else:
        category = "navigation_page" if page.get("elements") else "irrelevant_page"
    return {"category": category, "score": round(score, 3), "fingerprint": fingerprint,
            "candidate_chunks": len(page.get("research_chunks", []))}


def action_signature(decision, page):
    action = decision.decision
    target = next((e for e in page.get("elements", [])
                   if decision.target and e.get("element_id") == decision.target.element_id), {})
    if action in {"NAVIGATE", "OPEN_TAB"} or action == "CLICK" and target.get("href"):
        destination = decision.url if action in {"NAVIGATE", "OPEN_TAB"} else target.get("href")
        return ["navigate", canonical_url(destination)] if destination else None
    if action == "SEARCH":
        endpoint = (target.get("form") or {}).get("action") or page["url"]
        # Preserve phrase order, repeated terms and case: some search engines
        # distinguish these. Do not equate distinct queries with a retry.
        return ["search", canonical_url(endpoint),
                " ".join((decision.text or "").split())]
    if action == "CLICK":
        context = target.get("context") or {}
        signature = ["click", canonical_url(page["url"]), target.get("role"), target.get("name"),
                     context.get("name"), context.get("heading")]
        if context.get("row_header") or context.get("legend"):
            signature.extend([context.get("row_header"), context.get("legend")])
        return signature
    return None


def guard_strategy(memory, decision, page):
    """Only repeated read strategies are suppressed; authorization runs separately."""
    signature = action_signature(decision, page)
    if signature is None:
        return
    state = memory.setdefault("semantic_progress", {"seen": [], "strategies": {}, "edges": []})
    fingerprint = content_fingerprint(page)
    evidence = sorted(row["id"] for row in memory.get("evidence", []))
    epoch = hashlib.sha256(json.dumps(evidence).encode()).hexdigest()
    if state.get("evidence") != epoch:
        state["strategies"] = {}
        state["evidence"] = epoch
    # Content changes, not volatile DOM IDs or UI state, permit another attempt.
    key = hashlib.sha256(json.dumps([signature, fingerprint]).encode()).hexdigest()
    counts = state["strategies"]
    if counts.get(key, 0) >= 2:
        memory["prevented_repetitions"] = memory.get("prevented_repetitions", 0) + 1
        raise ValueError("Semantic navigation loop: this strategy produced no new evidence; inspect another source")
    counts[key] = counts.get(key, 0) + 1
    while len(counts) > 100:
        counts.pop(next(iter(counts)))
    state["seen"] = list(dict.fromkeys([*state["seen"], fingerprint]))[-100:]
    state["edges"] = [*state["edges"], [canonical_url(page["url"]), signature]][-100:]


def record_evidence_progress(memory, before, after):
    """Count successful research actions against one durable progress counter."""
    state = memory.setdefault("evidence_progress", {"count": before, "stagnant_actions": 0})
    if after > max(state["count"], before) or before > state["count"]:
        state.update(count=after, stagnant_actions=0)
    else:
        state.update(count=after, stagnant_actions=state["stagnant_actions"] + 1)
    return state["stagnant_actions"]


def source_partial(evidence, criteria):
    """Literal excerpts survive model outages without asserting task sufficiency."""
    sources = [row for row in evidence if row.get("url") and row.get("quote")][:12]
    return {"partial": True, "claims": [], "evidence": sources,
            "source_excerpts": [{"text": row["quote"], "evidence_ids": [row["id"]]} for row in sources],
            "verification": {"complete": False, "missing_criteria": criteria,
                             "explanation": "Observed source excerpts retained; semantic answer verification is incomplete."}}
