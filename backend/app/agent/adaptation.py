"""Bounded advisory choices for the existing plan and browser owner.

The selector consumes measured signals, never model confidence or a permission
proposal. Its output is a strategy hint. All actions still use the normal guards.
"""
import hashlib
from math import isfinite
import re


_READ_FAILURES = {
    "navigation_failed": "The previous read failed. Inspect a different observed source",
    "unusable_document": "The response cannot support an answer. Inspect a different observed source",
    "empty_document": "Use the last discovery step on an observed source and reserve calls for verification",
}
_SOURCE = re.compile(r"\b(?:according to|based on)\b|^(?:using|from|in|on)\s+[^,?!;]{1,140},", re.I)


def limited_recovery(memory):
    """Conservative abstention for explicitly constrained source selection."""
    state = memory.get("planning", {})
    spec = state.get("specification", {})
    return bool(state.get("read_issues") and (
        spec.get("constraints") or any(_SOURCE.search(text.strip()) for text in
                                       [spec.get("objective", ""), *spec.get("success_criteria", ())])
    ))


def observed_frontier(memory):
    """A saved recovery link must still be traceable to an observed page."""
    frontier = memory.get("discovery_frontier", {})
    if not memory.get("planning", {}).get("read_issues"):
        return frontier
    if limited_recovery(memory):
        return {}
    visited = set(memory.get("visited_urls", ()))
    return {key: row for key, row in frontier.items() if row.get("observed_on") in visited}


def _source_key(url):
    from .progress import canonical_url

    return hashlib.sha256(canonical_url(url).encode()).hexdigest()


def record_read(memory, step, destination, after=None, *, required=False):
    """Remember failed reads without retaining a second copy of the URL.

    This only changes the priority of existing links. A read failure never
    creates a new destination, a model retry or an additional action budget.
    """
    if after is None:
        cause = "navigation_failed"
    elif after.get("http_status") in {202, 206, 400, 404, 410, 500, 501, 502, 504}:
        cause = "unusable_document"
    elif (after.get("http_status") == 200 and not memory.get("evidence")
          and after.get("relevance", {}).get("category") == "irrelevant_page"):
        cause = "empty_document"
    else:
        return
    issues = memory["planning"].setdefault("read_issues", [])
    issues.append({"step": step, "source": _source_key(destination), "cause": cause, "required": required})
    del issues[:-20]


def retired_sources(memory, observation):
    """An attempted read can fail before the browser leaves the original URL."""
    blocked = {entry["source"] for entry in memory.get("planning", {}).get("read_issues", ())
               if entry["cause"] != "empty_document"}
    if not blocked:
        return set()
    urls = set(memory.get("discovery_frontier", {}))
    urls.update(element["href"] for element in observation.get("elements", ()) if element.get("href"))
    retired = set()
    for url in urls:
        try:
            if _source_key(url) in blocked:
                retired.add(url)
        except ValueError:
            continue  # Malformed links remain subject to the normal destination checks.
    return retired


def read_issue(memory, page, step, remaining):
    """A source switch needs a fresh reason and a later verification step."""
    from .budgeting import model_call_available

    state = memory["planning"]
    issues = state.get("read_issues")
    if (not issues or issues[-1]["step"] != step - 1
            or page.get("blocking_modal") or any(d.get("visible") for d in page.get("dialogs", ()))
            or memory.get("evidence") or state.get("complex_plan")):
        return None
    last = issues[-1]
    if last.get("required") and last["cause"] != "empty_document":
        return "required_source_unavailable"
    if remaining < 2 or limited_recovery(memory):
        return None
    if last["cause"] == "empty_document":
        # A sparse page may still be loading. Prefer the existing render
        # probe unless one discovery step remains and model admissions have
        # already been set aside for synthesis and verification.
        if (remaining != 2 or page.get("relevance", {}).get("category") != "irrelevant_page"
                or any(e.get("busy") or e.get("role") in {"progressbar", "status"} for e in page.get("elements", ()))
                or model_call_available(memory.get("adaptive_budget"), len(memory.get("model_requests", ())), "decide")):
            return None
    return last["cause"]


def recommend(params):
    def choice(strategy, reason):
        return {"strategy": strategy, "reason": reason}

    failure = params.get("failure", "")
    if failure == "uncertain_effect":
        return choice("reconcile", "Check the original receipt before any further external action")
    if failure == "authorization":
        return choice("seek_authorization", "The requested action needs authorization")
    if failure == "required_source_unavailable":
        return choice("stop", "The requested source remained unavailable after the permitted read attempts")
    if params.get("verified") is True and not params.get("contradictions") and not failure:
        return choice("finish", "The independent completion check passed")
    steps, calls = params.get("steps_left", 0), params.get("requests_left", 0)
    coverage = params.get("coverage", 0)
    if (type(steps) is not int or type(calls) is not int or steps < 1 or calls < 0
            or type(coverage) not in (int, float) or not isfinite(coverage) or not 0 <= coverage <= 1):
        return choice("stop", "No usable execution budget or invalid progress state")
    failed = set(params.get("failed_strategies", [])[-16:])
    # Only the caller can name available read strategies. An alternative name
    # is never interpreted as a tool, an argument, or an authorization grant.
    alternatives = [s for s in params.get("alternatives", [])[:16] if isinstance(s, str)
                    and re.fullmatch("[a-z][a-z0-9_]{0,47}", s) and s not in failed
                    and s not in {"finish", "reconcile", "seek_authorization"}]
    alternative = next(iter(alternatives), None)
    if failure in {"permanent", "unsupported"}:
        return choice(alternative or "stop", "The current method cannot satisfy the request")
    if params.get("needs_model") and calls < 1:
        return choice("stop", "The required model call is outside the remaining budget")
    stale = max(params.get("stagnant_steps", 0), params.get("repeated_actions", 0))
    if stale >= 10:
        return choice("stop", "The bounded recovery window has elapsed")
    if failure == "crash":
        return choice("restore", "Restore observed work and recheck pending dependencies")
    if failure in {"stale_element", "missing_element"} and stale < 2:
        return choice("reobserve", "Refresh the target in its original authorized scope")
    if failure in {"timeout", "rate_limit"} and stale < 2:
        return choice("backoff", "Use a bounded retry after the service interval")
    if failure in {"invalid_response", "provider"} and calls and stale < 2:
        return choice("switch_provider" if failure == "provider" else "revise",
                      "Use an eligible fallback or repair the rejected contract")
    if params.get("contradictions") or (params.get("risk") == "high" and params.get("evidence_count")):
        return choice("verify", "Check competing evidence independently before acting")
    if failure in _READ_FAILURES:
        if alternative == "alternative_source" and steps >= 2:
            return choice(alternative, _READ_FAILURES[failure])
        return choice("stop", "No eligible alternative can be read and checked within the remaining steps")
    if stale >= 2 or failure:
        return choice(alternative or ("revise" if "revise" not in failed else "stop"),
                      "No measurable improvement from repeating the current method")
    if coverage >= 1 and params.get("evidence_count"):
        return choice("verify", "All requirements have candidate support")
    if steps == 1 and params.get("evidence_count"):
        return choice("verify", "Use the last step to verify supported work")
    if params.get("complexity", 1) >= 4 and not params.get("evidence_count") and steps >= 3:
        return choice("decompose", "Several requirements can be evaluated separately")
    if params.get("complexity", 1) > 1 or coverage or params.get("evidence_count"):
        return choice("gather", "Fill an unmet evidence requirement")
    return choice("direct", "Use the current observation and the simplest available method")


def progress(memory, *, step, remaining, research, controls, read_failure=None):
    """Record an observation delta once. An extra URL or repeated quote is not progress."""
    state = memory["planning"]
    spec = state["specification"]
    envelope = memory.get("adaptive_budget", {})
    evidence = memory.get("evidence", [])
    # Exclude the source URL and ID so syndicated content is counted only once.
    observations = {hashlib.sha256(" ".join(row.get("quote", "").casefold().split()).encode()).digest()
                    for row in evidence if row.get("quote")}
    criteria = spec.get("success_criteria", [])
    coverage = memory.get("research_coverage", {}).get("criteria", {})
    supported = {i for i, key in enumerate(criteria) if coverage.get(key)}
    covered = len(supported)
    plan = state.get("plan", {}).get("subtasks", [])
    finished = {node["id"] for node in plan if node["status"] == "completed"}
    quantity = memory.get("quantity_review", {})
    matches = quantity.get("verified_count", 0)
    inventory = memory.get("directory") or memory.get("structured_capture") or {}
    rows = len(inventory.get("records", {}))
    high = state.setdefault("observed_progress", {})
    before = high.get("high_water", {})
    now = {"observations": len(observations), "criteria": covered, "dependencies": len(finished),
           "observed_records": rows, "verified_records": matches}
    gains = [key for key, value in now.items() if value > before.get(key, 0)]
    new_step = step > high.get("step", 0)
    if new_step:
        # The number of supported branches can stay flat when one is
        # invalidated and another advances. Only credit each sibling once.
        for key, current in (("criteria", supported), ("dependencies", finished)):
            field = "seen_" + key
            prior = set(high.get(field, ()))
            if field in high and current - prior and key not in gains:
                gains.append(key + "_breadth")
            high[field] = sorted(prior | current)
    needs_coverage = research and bool(criteria) and (covered < len(criteria) or bool(memory.get("verification_feedback")))
    # Retain raw observation counts for diagnostics. A growing archive of
    # excerpts for an already covered topic does not discharge a dependency.
    improved = bool(set(gains) - {"observations"}) or (bool(gains) and not needs_coverage)
    executed = state.get("last_failed_step") != step - 1
    if new_step:
        if not high.get("step") or gains:
            high["stagnation"] = 0
        elif executed:
            high["stagnation"] = high.get("stagnation", 0) + 1
        high["coverage_stalls"] = (0 if not high.get("step") or (set(gains) - {"observations"})
                                   else high.get("coverage_stalls", 0) + int(executed))
        high.update(step=step, gains=gains, advanced=improved,
                    high_water={k: max(v, before.get(k, 0)) for k, v in now.items()})
    high["current"] = now
    portfolio = state.setdefault("methods", {})
    last = state.get("strategy", {}).get("method")
    if last and last in {"discover", "synthesize", "compare", "alternative_source", "observe_change", "follow_plan"}:
        if new_step and executed and high.get("last_scored") != step:
            entry = portfolio.setdefault(last, {"attempts": 0, "gains": 0})
            entry["attempts"] += 1
            entry["gains"] += int(improved)
            high["last_scored"] = step
    stagnant = max(high.get("stagnation", 0), memory.get("evidence_progress", {}).get("stagnant_actions", 0))
    if needs_coverage and high.get("coverage_stalls", 0) >= 4:
        stagnant = max(high["coverage_stalls"], stagnant)
    complexity = min(5, 1 + int(state.get("complex_plan", False)) + max(0, len(criteria)-1)
                     + int(len(plan) > 3) + int((spec.get("quantity") or {}).get("minimum", 0) >= 10))
    call_limit = envelope.get("max_model_calls")
    calls = max(0, (50 if call_limit is None else call_limit) - len(memory.get("model_requests", [])))
    stalled = [name for name, score in portfolio.items() if score["attempts"] >= 3 and not score["gains"]]
    alternatives = ["alternative_source"]
    if controls and not memory.get("render_probe") and not portfolio.get("observe_change", {}).get("attempts"):
        alternatives.append("reobserve")
    note = recommend({
        "failure": read_failure or "",
        "steps_left": remaining, "requests_left": calls, "evidence_count": len(observations),
        "stagnant_steps": stagnant, "complexity": complexity, "coverage": covered / max(1, len(criteria)),
        "risk": "high" if spec.get("permissions", {}).get("form_input") else "low",
        "contradictions": int(bool((memory.get("claim_review") or {}).get("disputed"))),
        "failed_strategies": stalled, "alternatives": alternatives,
    })
    state["adaptation"] = {**note, "step": step, "steps_left": remaining, "requests_left": calls,
                           "stagnation": stagnant, "complexity": complexity,
                           **({"read_failure": read_failure} if read_failure else {})}
    return state["adaptation"]
