"""Negative capability checks independent of whether an entity would qualify.

An adaptive inventory authorizes a read of the selected target. Relative
eligibility clauses restrict rows. A separate instruction limiting what the
agent may use needs clarification before the first read. No language finding
is a positive grant. The destination and browser policy remain mandatory.
"""

from .language import (
    AUXILIARY,
    DETERMINER,
    RELATIVE,
    tags,
    tokenize,
    possible_prohibition,
)


def _parts(words):
    """Keep nested directives, mask quoted literals, never reassign a quoted instruction."""
    result = []
    quote = None
    for word in words:
        v = word.value
        if quote:
            if v == quote:
                quote = None
        elif v in {'"', "'", "“", "‘"} and not (
            v == "'" and result and word.start == result[-1].end and result[-1].value.endswith("s")
        ):
            quote = {"“": "”", "‘": "’"}.get(v, v)
        elif v in {"[", "]", "(", ")", ".", "!", "?", ";", "\n", ":", "—"}:
            if result:
                yield result
                result = []
        else:
            result.append(word)
    if result:
        yield result


def _uncertain(words):
    if possible_prohibition(words):
        return True
    values = [w.value for w in words]
    if values[0] in {"only", "no", "never", "not", "without", "except"}:
        return True
    # A reference to a restricted part of the reading environment is not
    # a display column. Without a separate grant we cannot interpret a
    # deictic restriction as permission to follow observed links.
    locations = {
        "page",
        "pages",
        "document",
        "documents",
        "source",
        "sources",
        "link",
        "links",
        "text",
        "tab",
        "tabs",
        "site",
        "sites",
        "website",
        "websites",
        "domain",
        "domains",
        "url",
        "urls",
    }
    if "here" in values or "elsewhere" in values:
        return True
    for i, word in enumerate(values):
        if word in locations and (
            set(values[max(0, i - 3) : i])
            & {
                "this",
                "other",
                "these",
                "current",
                "first",
                "additional",
                "further",
                "external",
                "another",
                "outside",
                "single",
            }
            or set(values) & {"solely", "only", "alone", "exclusively"}
        ):
            return True
    if len(words) > 1 and values[1].endswith("ing") and "VB" in tags(values[0]):
        # An imperative with a gerund complement can itself limit how we act.
        # A gerund modifying the requested head noun stays inside the noun phrase.
        if len(values) > 2 and values[2] in DETERMINER | {"my", "our", "any", "your"}:
            return True
    for i, v in enumerate(values):
        head = values[:i]
        if v == "only" and (i == len(words) - 1 or i + 1 < len(words) and "VB" in tags(values[i + 1])):
            return True
        if v in {"without", "no"}:
            j = i + 1
            while j < len(words) and values[j] in DETERMINER | {"any", "further", "even", "ever", "additional"}:
                j += 1
            if j < len(words) and values[j].endswith("ing"):
                return True
        if v in {"not", "never"} or v.endswith("n't"):
            relative = max((j + 1 for j, part in enumerate(head) if part in RELATIVE), default=0)
            if set(head[relative:]) & {"i", "we", "my", "our", "you", "your"}:
                return True
            if (i and values[i - 1] in AUXILIARY or v.endswith("n't")) and not relative:
                return True
    return False


def restriction(documents):
    for index, document in enumerate(documents):
        for words in _parts(tokenize(document)):
            if _uncertain(words):
                subject = "instruction" if not index else f"criterion {index}"
                return {
                    "detail": f"Does the {subject} allow the agent to read the selected website and save task evidence? "
                    "State any exclusions as conditions on the requested items.",
                    "quote": document[words[0].start : words[-1].end][:200],
                    "category": "clarify",
                }
    return None


def _informational(words, first):
    """Closed query syntax for this read-only interface.

    The grammar can identify a syntactic imperative without understanding its
    purpose. Unknown requests require clarification. Never infer the opposite
    capability (in particular permission to make a change) from this check.
    """
    values = [w.value for w in words]
    if values[:2] in (["can", "you"], ["would", "you"], ["could", "you"]):
        values = values[2:]
    if values[:1] == ["please"]:
        values = values[1:]
    if not values:
        return False
    if values[0] in {"what", "which"}:
        return first
    if values[0] in {"i", "we"}:
        return len(values) > 1 and values[1] in {"want", "need"}
    if values[0] == "give":
        return values[1:2] in (["me"], ["us"])
    if first:
        return values[0] in {"find", "list", "identify", "show", "report", "locate"}
    if values[0] == "for":
        return values[1] == "each" and len(values) <= 3 if len(values) > 1 else False
    return values[0] in {"show", "list", "return", "include", "report", "display"}


def listing_request(definition):
    """Do not imply that a list also fulfills an unverified secondary instruction."""

    def clarify(quote):
        return {
            "detail": "This mode can only return a list with observed fields. "
            "Which items and fields should the answer contain? State other work separately.",
            "quote": quote[:200],
            "category": "clarify",
        }

    intents = [node for node in definition.nodes if node.role == "intent"]
    if definition.inquiry is not None or not intents or intents[0].source != 0:
        return clarify(definition.instruction)
    for i, node in enumerate(intents):
        words = tokenize(node.text)
        if not _informational(words, i == 0):
            origin = (definition.instruction, *definition.criteria)[node.source]
            gap = tokenize(origin[node.end :])
            if (
                i
                and node.text.casefold() == "give"
                and gap
                and gap[0].value in {"each", "their", "its"}
                and any(
                    n.source == node.source and n.role == "fields" and n.start >= node.end for n in definition.nodes
                )
            ):
                continue
            return clarify(node.text)
    # An imperative joined to the target can otherwise be misparsed as
    # a nominal alternative. Keep relative clauses inside the item scope.
    for words in _parts(tokenize(definition.instruction)):
        values = [w.value for w in words]
        for i, w in enumerate(words[:-1]):
            if w.value not in {"and", "then", "&", ","}:
                continue
            tail = words[i + 1 :]
            if (
                tail[0].value == "then"
                or w.value == "then"
                or not (set(values[:i]) & RELATIVE)
                and len(tail) > 1
                and tags(tail[0].value)[:1] in (["VB"], ["VBP"])
                or not (set(values[:i]) & RELATIVE)
                and any(a.value in {"it", "them", "me", "us", "you"} for a in tail[:3])
            ):
                return clarify(definition.instruction[w.start : tail[-1].end])
    return None


def live_target(db, job):
    """A read or its proof cannot outlive a narrowed target."""
    from ...db import Website
    from .logic import fingerprint

    target = db.get(Website, job.website_id, populate_existing=True)
    if (
        not target
        or target.owner != job.owner
        or any(
            fingerprint(getattr(target, key)) != fingerprint(job.snapshot[key])
            for key in ("base_url", "allowed_domains", "configuration")
        )
    ):
        raise ValueError("The website or its read policy changed. Review a fresh revision.")


def read_binding(job, step):
    """Bind the operator's review of a single link to its source and task."""
    from .logic import fingerprint

    return fingerprint(
        [
            job.id,
            job.owner,
            job.website_id,
            job.snapshot,
            step.id,
            step.number,
            step.observation["observation_seal"],
            step.decision,
        ]
    )


def check_review(job, step, mode, *, dispatch=False):
    if step.job_id != job.id or step.user_answer:
        raise ValueError("New instructions require a revised objective")
    if (step.decision or {}).get("decision") != "NAVIGATE":
        if step.approved is not None or dispatch:
            raise ValueError("Unexpected approval outside a read")
        return
    if step.status != "succeeded" and not dispatch:
        # Interrupted proposals have no execution authority. Replay can
        # retire them but can never navigate to the proposed destination.
        return
    if mode == "assisted":
        if step.approved is not True or (step.outcome or {}).get("read_review") != read_binding(job, step):
            raise ValueError("Missing or changed review for this observation and read")
    elif mode != "autonomous" or step.approved is not None:
        raise ValueError("The read and its authorization mode differ")


def restrictions_retained(previous, current):
    """Never let a stale runner checkpoint discard a newer denial."""
    for key in ("policy_restrictions", "search_query_keys"):
        before = previous.get(key) or ()
        after = current.get(key) or ()
        if not set(before).issubset(after):
            raise InterruptedError("Task restrictions changed before checkpoint")


def window(db, runner, url):
    from ...automation import get_policy
    from ..publication import review_window
    from ..policy_memory import destination_restricted
    from .contract import require_enabled, validate_scope

    job, task, lease, deadline = review_window(db, runner.id, runner.token)
    require_enabled(task.options)
    live_target(db, job)
    control = get_policy(db)
    if (
        job.status != "running"
        or job.pause_requested
        or control.paused
        or task.pending_step_id is not None
        or task.mode != runner.mode
        or job.snapshot != runner.snapshot
        or job.pages_visited >= job.snapshot["configuration"]["max_pages"]
        or task.memory.get("adaptive_budget") != runner.memory.get("adaptive_budget")
        or validate_scope(task.memory, job, task).identity != runner.evaluator.identity
        or destination_restricted(task.memory, url)
        or destination_restricted(runner.memory, url)
    ):
        raise InterruptedError("The read authority or limits changed")
    restrictions_retained(task.memory, runner.memory)
    return job, lease, deadline


def ticket_for(job, step, url):
    from ...security import normalize

    if step is None:
        if normalize(url) != normalize(job.snapshot["base_url"]):
            raise ValueError("No source authorizes the initial read")
        return (normalize(url), None, None)
    if (
        step.status not in {"executing", "succeeded"}
        or step.decision.get("decision") != "NAVIGATE"
        or normalize(url) != normalize(step.decision["url"])
    ):
        raise ValueError("Missing the exact source for this read")
    return (normalize(url), step.id, read_binding(job, step))


def _observed(db, step, digest):
    import time
    from ...db import PageVisit
    from .inventory import Sheet, check_visit

    Sheet.from_step(step.id, step.observation, digest)
    visit = db.get(PageVisit, step.observation["visit_id"])
    check_visit(step, visit, time.time())


def confirm_read(db, job, task, step):
    """Only bind a review to a live proposal. A denial needs no receipt."""
    from .contract import require_enabled, validate_scope

    if task.mode != "assisted" or step.job_id != job.id or step.decision["decision"] != "NAVIGATE":
        raise ValueError("No pending read")
    require_enabled(task.options)
    live_target(db, job)
    _observed(db, step, validate_scope(task.memory, job, task).identity)
    return read_binding(job, step)


def _source(db, job, step, runner):
    check_review(job, step, runner.mode, dispatch=True)
    _observed(db, step, runner.evaluator.identity)


def before_dispatch(db, runner, step_id, observation, decision):
    from ...db import AgentStep
    from ..publication import commit_fence
    from .logic import fingerprint

    job, lease, deadline = window(db, runner, decision.url)
    step = db.get(AgentStep, step_id, with_for_update=True)
    if (
        not step
        or step.status != ("waiting_user" if runner.mode == "assisted" else "observed")
        or fingerprint(step.observation) != fingerprint(observation)
        or fingerprint(step.decision) != fingerprint(decision.model_dump())
    ):
        raise ValueError("The authorized read or observation changed")
    _source(db, job, step, runner)
    step.status = "executing"
    ticket = ticket_for(job, step, decision.url)
    commit_fence(db, lease, deadline)
    return ticket


def check_fetch(runner, url):
    """The browser may spend time in preflight after the review handoff."""
    from ...db import AgentStep, transaction
    from ..publication import commit_fence

    with transaction() as db:
        job, lease, deadline = window(db, runner, url)
        _, sid, _ = runner.read_ticket
        source = db.get(AgentStep, sid, with_for_update=True) if sid else None
        if source:
            _source(db, job, source, runner)
        if ticket_for(job, source, url) != runner.read_ticket:
            raise ValueError("The read no longer matches its recorded source")
        commit_fence(db, lease, deadline)
    return min(lease, deadline)
