"""Rank retained observations for a previously successful read. Never choose an action."""
import re
from urllib.parse import urlsplit

from sqlalchemy import select

from ...agent.policy_memory import destination_restricted
from ...db import AgentStep, AgentTask, Job
from ...public_urls import sensitive_url
from .attribution import targets


def _words(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def _links(elements, origin):
    links = {}
    for item in elements:
        if not isinstance(item, dict) or item.get("role") != "link":
            return {}
        if item.get("actionable") is not True or item.get("visible") is not True:
            return {}
        name, address = item.get("name"), item.get("href")
        if (not isinstance(name, str) or not isinstance(address, str) or item.get("ordinary_link") is not True
                or len(name) > 80
                or any(item.get(k) for k in ("frame", "form", "disabled", "sensitive", "ambiguous", "blocked_by_modal"))):
            return {}
        try:
            parsed = urlsplit(address)
        except ValueError:
            return {}
        label = _words(name)
        if (len(label) < 3 or label != name.casefold() or parsed[:2] != origin
                or parsed.query or parsed.fragment or sensitive_url(address)
                or label in links or address in links.values()):
            return {}
        links[label] = address
    return links


def choices(page, memory, policy):
    """Only an ambiguous choice of observed ordinary same-origin links qualifies."""
    elements, url = page.get("elements", ()), page.get("url")
    if (not url or not 2 <= len(elements) <= 18 or page.get("dialogs") or page.get("http_status") != 200
            or memory.get("evidence") or memory.get("failures")):
        return None
    try:
        source = urlsplit(url)
        if source.query or source.fragment or sensitive_url(url) or policy.check(url) != url:
            return None
        links = _links(elements, source[:2])
        if len(links) < 2 or any(destination_restricted(memory, address) or policy.check(address) != address
                                 for address in links.values()):
            return None
    except ValueError:
        return None
    return url, links


def _mentions(content, label):
    return f" {label} " in f" {_words(content)} "


def prioritize(session, scope, query, rows, observed):
    """Prefer a verified clue over an old answer only on a confirmed repeat.

    Both memories must already qualify for this prompt. Reuse neither a stored
    destination nor a stored answer as evidence. The model must still decide,
    then inspect the current document and verify the new value.
    """
    pairs = targets(query)
    if len(pairs) != 1 or not scope.task_id or scope.namespace == "workspace":
        return rows
    subject, predicate = pairs[0]
    index, links = observed
    if any(_mentions(query, label) for label in links):
        return rows
    local = [r for r in rows if r["kind"] == "research" and r["category"] == "semantic"
             and r["namespace"] == scope.namespace and r["source_job_id"] and r["usefulness"] >= 0]
    answers = [r for r in local if (r["subject"], r["predicate"]) == (subject, predicate)]
    clues = [(r, key) for r in local if not r["subject"] and _mentions(r["content"], _words(subject))
             for key in links if _mentions(r["content"], key)]
    if len(answers) != 1 or len(clues) != 1:
        return rows
    clue, label = clues[0]
    answer = answers[0]
    if (clue["source_job_id"] == answer["source_job_id"] or rows[0] is not answer
            or any(r["kind"] == "user" for r in rows)):
        return rows
    # A matching term in historical prose is insufficient. Require two completed
    # source jobs and the same successful, unredirected first hop for this query.
    history = session.execute(select(Job.id, AgentTask.objective, Job.execution_state["observed_steps"],
        AgentStep.observation["url"].as_string(),
        AgentStep.observation["elements"], AgentStep.decision["decision"].as_string(),
        AgentStep.decision["url"].as_string(), AgentStep.outcome["after_url"].as_string())
        .join(AgentTask, Job.id == AgentTask.job_id).join(AgentStep, Job.id == AgentStep.job_id)
        .where(Job.owner == scope.owner, Job.website_id == scope.namespace, Job.status == "completed",
               Job.id.in_([answer["source_job_id"], clue["source_job_id"]]),
               Job.cancel_requested.is_(False), Job.job_type == "agent", AgentTask.mode == "autonomous",
               Job.execution_state["objective_outcome"]["outcome"].as_string() == "verified_complete",
               AgentTask.options["memory_enabled"].as_boolean().is_(True),
               AgentStep.number == 1, AgentStep.status == "succeeded")).all()
    if len(history) != 2:
        return rows
    for job, objective, count, url, elements, action, destination, final in history:
        if job == answer["source_job_id"]:
            if (count != 2 or objective != query or url != index or action != "NAVIGATE" or destination != final
                    or destination != links[label] or not isinstance(elements, list) or len(elements) > 18
                    or _links(elements, urlsplit(index)[:2]) != links):
                return rows
        else:
            prior = targets(objective)
            if len(prior) != 1 or prior[0][0] != subject or prior[0][1] == predicate:
                return rows
    return [clue, *(r for r in rows if r is not clue)]
