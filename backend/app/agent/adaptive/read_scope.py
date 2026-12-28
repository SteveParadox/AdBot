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


def _uncertain(words, *, supplemental=False):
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
        "listing",
        "listings",
        "index",
    }
    # Scope checks apply equally to the objective and to each acceptance
    # criterion. Negative deontics can veto work even in a passive sentence.
    if set(values) & {
        "forbidden",
        "prohibited",
        "disallowed",
        "barred",
        "banned",
        "forbid",
        "prohibit",
        "disallow",
        "refrain",
    }:
        return True
    resources = locations | {
        "ai",
        "model",
        "models",
        "inference",
        "llm",
        "llms",
        "network",
        "internet",
        "api",
        "browser",
        "provider",
        "providers",
        "generation",
        "request",
        "requests",
        "external",
        "navigation",
        "browsing",
        "tokens",
        "call",
        "calls",
        "clicks",
        "click",
    }
    # Read permission and server settings cannot override a user's extra
    # precondition. A separate resource clause is outside the inventory
    # grammar, except for a simple request to display an observed column.
    tokens = set(values)
    if tokens & {"permission", "consent", "approval", "authorization", "unauthorized", "unapproved"}:
        return True
    # An imperative may also follow an item-level relative predicate. Scan
    # each coordinated part once without inheriting the former subject.
    operators = {"you", "your", "manually", "offline", "locally", "disabled", "please"}
    begin = 0
    for end in [i for i, v in enumerate(values) if v in {"and", "then", "but", ",", "&"}] + [len(values)]:
        clause = values[begin:end]
        if clause and (begin or supplemental):
            names = set(clause)
            # A short compound display column can carry a definite
            # article. Never drop a negative quantifier or extend the
            # exemption to a trailing modifier or another instruction.
            display = (
                clause[0] in {"show", "list", "include", "display", "return"}
                and not names & {"nothing", "nobody", "none", "nowhere", "neither"}
                and (
                    len(clause) <= 3
                    or len(clause) == 5
                    and clause[1:4] == ["the", "number", "of"]
                    or len(clause) == 4
                    and clause[1] == "the"
                    and clause[2] in resources
                    and "NN" in tags(clause[-1])
                )
            )
            # Distinguish a resource word modifying an item noun from
            # a resource as the object of an instruction. Exclusions,
            # amounts and additional operators are still checked below.
            complement = (
                begin
                and not supplemental
                and len(clause) >= 3
                and clause[-2] in resources
                and clause[-1] not in resources
                # A bare coordinated verb could introduce a prohibition
                # on what the agent may use. Even a polite imperative can
                # have a verb tag. Require an explicit relative subject,
                # nominal complement, or a possessive auxiliary.
                and (
                    clause[0] in {"a", "an"}
                    or set(values[:begin]) & RELATIVE
                    and (clause[0] in RELATIVE or clause[0] in {"has", "have"} and clause[1] in {"a", "an"})
                )
                and all(t.isalpha() and t not in {"no", "never", "without", "one"} for t in clause)
                and not set(tags(clause[-1])) & {"RB", "VBD", "VBN"}
            )
            if (
                names & operators
                or clause[0] == "ask"
                or clause[0] == "no"
                and "automated" in names
                or names & resources
                and not (display or complement)
            ):
                return True
        begin = end + 1
    if values[0] == "you":
        return True
    if tokens & resources and (
        tokens
        & {
            "only",
            "solely",
            "exclusively",
            "single",
            "restricted",
            "limited",
            "zero",
            "0",
            "disabled",
            "off",
            "not",
            "approved",
            "limits",
            "before",
            "after",
        }
        or any(v.endswith("n't") for v in values)
        or any(v in {"most", "fewer", "less", "maximum", "limit"} for v in values)
        or values[:1] == ["with"]
        and any(v.isnumeric() or v == "one" for v in values)
    ):
        return True
    if "here" in values or "elsewhere" in values:
        return True
    for i, word in enumerate(values):
        # A user can deny a capability through the object of an imperative.
        # Never move these restrictions into the candidate's eligibility criteria.
        if word == "no" and i and values[i + 1 : i + 3] not in (["more", "than"], ["less", "than"], ["fewer", "than"]):
            head = values[:i]
            start = max((j + 1 for j, v in enumerate(head) if v in {"and", "but", "then", ","}), default=0)
            lead = head[start:]
            if lead and lead[0] == "please":
                lead = lead[1:]
            if len(lead) == 1 and lead[0] not in {"with", "under", "of", "have", "has"}:
                return True
        if word in {"no", "without", "avoid", "excluding"}:
            tail = values[i + 1 :]
            if set(tail) & resources:
                return True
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
        # TaskInput supplies the objective itself as the default criterion.
        # Repeating that text does not turn an item into an operator directive.
        if index and document == documents[0]:
            continue
        for clause, words in enumerate(_parts(tokenize(document))):
            if _uncertain(words, supplemental=bool(index or clause)):
                subject = "instruction" if not index else f"criterion {index}"
                return {
                    "detail": f"Does the {subject} allow the agent to read the selected website and save task evidence? "
                    "State exclusions as item conditions. Repeat the relative pronoun for a second item condition.",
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
        rest = values[2:] if values[1:2] == ["only"] else values[1:]
        return bool(rest) and rest[0] in {"want", "need"}
    if values[0] == "give":
        return values[1:2] in (["me"], ["us"])
    if first:
        return values[0] in {"find", "list", "identify", "show", "report", "locate"}
    if values[0] == "for":
        return values[1] == "each" and len(values) <= 3 if len(values) > 1 else False
    return values[0] in {"show", "list", "return", "include", "report", "display"}


def _identity_query(definition):
    """A quantified request for existing names may omit the recipient.

    Check every span of that construction. No indirect object, subsequent
    directive, delivery channel or unresolved extra clause is admissible.
    This is a scope test for an already selected read-only operation.
    """
    from .annotations import nominal_note

    nodes = sorted(
        (node for node in definition.nodes if node.source == 0 and node.role != "eligibility"),
        key=lambda node: node.start,
    )
    if definition.issues or [n.kind for n in nodes] not in (
        ["request", "field", "quantity", "target"],
        ["request", "field", "quantity", "target", "measure"],
    ):
        return False
    request, field, quantity, target, *tail = nodes
    original = definition.instruction

    def between(start, end):
        return [w.value for w in tokenize(original[start:end])]

    subject = tokenize(target.text)
    if not (
        not original[:request.start].strip()
        and between(request.start, field.start) in (["give", "the"], ["return", "the"])
        and field.text.casefold() in {"name", "names"}
        and between(field.end, quantity.start) == ["of"]
        and not between(quantity.end, target.start)
        and not target.negative
        and target.op == "atom"
        # An initial plural can take the indirect-object role. A
        # longer compound leaves room for a second nominal argument.
        and len(subject) <= 2
        and not any(w.value.endswith("s") or "NNS" in tags(w.value) for w in subject[:-1])
        and nominal_note(subject)
        and (
            subject[-1].value.endswith("s")
            or "NNS" in tags(subject[-1].value)
            or field.text.casefold() == "name" and definition.maximum == definition.minimum == 1
        )
        and original[nodes[-1].end:].strip() in {"", ".", "?", "!"}
    ):
        return False
    if not tail:
        return True
    measure = tail[0]
    if len(measure.bounds) != 1 or measure.negative or measure.bounds[0].end != measure.end:
        return False
    attachment = between(target.end, measure.start)
    key = tokenize(original[measure.start:measure.bounds[0].start])
    if not key:
        return False
    if attachment == ["with"] and key[-1].value == "of":
        key = key[1 if key[0].value in {"a", "an", "the"} else 0 : -1]
    elif attachment == ["whose"] and key[-1].value == "is":
        key = key[:-1]
    else:
        return False
    return len(key) <= 3 and nominal_note(key)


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
    first = tokenize(intents[0].text)
    if first and first[0].value in {"i", "we"}:
        # A requested infinitive or a new recipient is not a list objective.
        target = tokenize(definition.target)
        if (
            not target
            or target[0].value in {"you", "to"}
            or any(a.value == "to" and "VB" in tags(b.value) for a, b in zip(target, target[1:]))
        ):
            return clarify(definition.target)
    for field in definition.nodes:
        if field.role == "fields" and any(w.value == "to" for w in tokenize(field.text)):
            # A possible recipient or further action in the projected
            # field prevents the response alone from settling the request.
            return clarify(field.text)
    for i, node in enumerate(intents):
        words = tokenize(node.text)
        if _informational(words, i == 0) or (not i and len(intents) == 1 and _identity_query(definition)):
            continue
        # The parser may attach a possessive to either the verb or
        # the field. Require the complete possessive before the first
        # projection. A bare quantifier could be the indirect object.
        if i and words and words[0].value == "give":
            origin = (definition.instruction, *definition.criteria)[node.source]
            fields = [f for f in definition.nodes if (
                f.role == "fields" and f.source == node.source and f.start >= node.end
            )]
            if fields:
                between = tokenize(origin[node.start + words[0].end:fields[0].start])
                # An indirect object or an adjunct can turn this into
                # an assignment, communication or additional instruction.
                # Limit this ambiguous imperative to bare coordinated
                # column labels. Multiword columns can use an explicit
                # projection request instead.
                tail = [w.value for w in tokenize(origin[fields[0].start:])]
                if tail and tail[-1] in {".", "!"}:
                    tail.pop()
                if (
                    [w.value for w in between] in (["its"], ["their"], ["each", "one's"])
                    and tail[::2] == [f.text.casefold() for f in fields]
                    and len(tail) == 2 * len(fields) - 1
                    and all(t in {"and", "&", ","} for t in tail[1::2])
                    and all(t.isalpha() for t in tail[::2])
                    and all(tags(t)[:1] in (["NN"], ["NNS"]) for t in tail[2::2])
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
    elif mode not in {"autonomous", "supervised"} or step.approved is not None:
        raise ValueError("The read and its authorization mode differ")


def restrictions_retained(previous, current):
    """Never let a stale runner checkpoint discard a newer denial."""
    for key in ("policy_restrictions", "search_query_keys"):
        before = previous.get(key) or ()
        after = current.get(key) or ()
        if not set(before).issubset(after):
            raise InterruptedError("Task restrictions changed before checkpoint")


def check_scope(db, runner, job, task, url):
    """Validate the same live scope for all data sent on behalf of this task."""
    from ...automation import get_policy
    from ..policy_memory import destination_restricted
    from .contract import require_enabled, validate_scope
    from .limits import current

    require_enabled(task.options)
    current(job, task, runner)
    live_target(db, job)
    control = get_policy(db)
    if (job.pause_requested or job.status == "paused" or control.paused) and job.execution_state.get("worker_started"):
        from ..model_accounting import AdmissionPaused

        raise AdmissionPaused(runner.gate)
    if (
        job.status != "running"
        or job.pause_requested
        or control.paused
        or task.pending_step_id is not None
        or task.mode != runner.mode
        or job.snapshot != runner.snapshot
        or (job.owner, job.website_id) != (runner.memory_owner, runner.memory_namespace)
        or task.memory.get("adaptive_budget") != runner.memory.get("adaptive_budget")
        or validate_scope(task.memory, job, task).identity != runner.evaluator.identity
        or destination_restricted(task.memory, url)
        or destination_restricted(runner.memory, url)
    ):
        raise InterruptedError("The read authority or limits changed")
    restrictions_retained(task.memory, runner.memory)


def window(db, runner, url, *, document=True):
    from ..publication import review_window

    from .advice import permit

    job, task, lease, deadline = review_window(db, runner.id, runner.token)
    permit(job, task)
    check_scope(db, runner, job, task, url)
    if document and job.pages_visited >= job.snapshot["configuration"]["max_pages"]:
        raise InterruptedError("Session page limit reached")
    return job, lease, deadline


def asset_window(runner, url):
    from fnmatch import fnmatchcase
    from ...db import transaction
    from ..publication import commit_fence

    from .limits import cutoff

    with transaction() as db:
        job, lease, deadline = window(db, runner, url, document=False)
        deadline = cutoff(runner, deadline)
        if any(fnmatchcase(url, pattern) for pattern in job.snapshot["configuration"]["excluded_patterns"]):
            raise PermissionError("Background resource excluded by target policy")
        commit_fence(db, lease, deadline)
    return min(lease, deadline)


async def check_resource(runner, url):
    """Acquire after local preflight and immediately before network handoff."""
    import time
    from .limits import checked_call

    until = await checked_call(runner, asset_window, runner, url)
    if not runner.gate.is_set() or time.time() >= until:
        raise InterruptedError("Browser resource permission expired")
    return until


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
    if runner.options.get("adaptive_experience") == "consult":
        from .experience import dispatch

        dispatch(db, job, runner, step)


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

    from .limits import cutoff

    with transaction() as db:
        job, lease, deadline = window(db, runner, url)
        deadline = cutoff(runner, deadline)
        _, sid, _ = runner.read_ticket
        source = db.get(AgentStep, sid, with_for_update=True) if sid else None
        if source:
            _source(db, job, source, runner)
        if ticket_for(job, source, url) != runner.read_ticket:
            raise ValueError("The read no longer matches its recorded source")
        # Debit before network handoff. A lost response, cancellation or
        # worker crash cannot prove a document was never requested.
        job.pages_visited += 1
        commit_fence(db, lease, deadline)
    return min(lease, deadline)
