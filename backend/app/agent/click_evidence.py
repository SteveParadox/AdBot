"""Browser evidence for explicit click instructions, independent of page claims."""

import re

from ..document_status import usable_document


def requested_click(text):
    return bool(re.match(r"^\s*(?:(?:can|could|would) you\s+)?(?:please\s+)?click(?:\s|$)", text, re.I))


def click_evidence(step_id, decision, before, outcome):
    """Reconstruct the same receipt from a live or persisted action."""
    if decision.get("decision") != "CLICK" or outcome.get("navigation_direct") or outcome.get("navigation_recovery"):
        return None
    interaction = outcome.get("interaction") or {}
    target = (decision.get("target") or {}).get("element_id")
    semantic = outcome.get("semantic") or {}
    if (not target or semantic.get("element_id") != target or not semantic.get("actionable")
            or interaction.get("verified") is not True or interaction.get("scope") == "offline_preview"
            or not usable_document(before.get("http_status")) or "after_http_status" not in outcome
            or not usable_document(outcome["after_http_status"])):
        return None
    matches = [e for e in before.get("elements", []) if e.get("element_id") == target]
    if len(matches) != 1 or not matches[0].get("actionable") or not before.get("url") or not outcome.get("after_url"):
        return None
    label = " ".join((semantic.get("name") or "").split())
    if not label or label != " ".join((matches[0].get("name") or "").split()):
        return None
    if before["url"] != outcome["after_url"]:
        effect = "the page URL changed"
    elif interaction.get("expected_control") and interaction.get("changed"):
        effect = "the control reached its expected state"
    elif outcome.get("content_changed") and interaction.get("content_changed"):
        effect = "visible content changed"
    else:
        return None
    return {"id": f"click-{step_id}", "step_id": step_id, "url": before["url"],
            "extraction_method": "browser_action",
            "quote": f'Clicked "{label[:240]}" and observed that {effect}.'}
