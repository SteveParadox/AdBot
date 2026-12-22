"""Conservative intent, control and confirmation checks for external writes.

Only the immutable task contract can narrow the set of eligible activations.
These checks cannot lift a policy, browser, destination or approval gate.
"""
from hashlib import sha256
import re

from ..document_status import usable_document
from .discovery import form_forbidden


# Only a directive in the user's submitted contract can authorize a write.
# A matching verb in a quotation, page, model rationale or memory cannot.
_DIRECTIVE = re.compile(
    r"(?:^|[.!?;,]\s+|\b(?:then|and|afterwards|finally)\s+)"
    r"(?:(?:please|kindly)\s+)?(?:(?:can|would|could)\s+you\s+)?"
    r"(?:(?:click|press|choose|select)\s+(?:the\s+)?)?"
    r"(submit|send|register|sign up|purchase|order|buy|pay|book|reserve|publish|post|upload|"
    r"cancel|remove|delete|approve|apply|enroll|subscribe|unsubscribe|"
    r"(?:create|update|edit|change|save|confirm|add)(?=\s+(?:[\w-]+\s+){0,3}"
    r"(?:account|subscription|profile|reservation|registration|transaction|purchase|booking|settings|order|cart|form)\b)|"
    r"complete(?=\s+(?:[\w-]+\s+){0,3}(?:registration|transaction|purchase|booking|order|enrollment|submission|form)\b))\b",
    re.I,
)
_DENIAL = re.compile(
    r"\b(?:read[- ]only|(?:do not|don't|(?:must|may|shall|should) not|never|without|avoid|no|before|unless)\s+"
    r"(?:(?:ever|actually|explicitly|automatically|final|any|the)\s+){0,3}"
    r"(?:submi\w*|writ\w*|modif\w*|send\w*|sent|purchas\w*|sav\w*|confirm\w*|chang\w*|"
    r"delet\w*|post\w*|publish\w*|register\w*|book\w*|buy\w*|pay\w*|click\w*|contact\w*|approv\w*)|"
    r"(?:only )?(?:if|unless|until|provided that|once (?!(?:and|only|more)\b)\w+|"
    r"(?:when|after|before) (?:I|we|you|my|our|they|the user)\b)|"
    r"(?:sending|e-?mailing|posting|publishing|submitting) (?:is )?"
    r"(?:forbidden|prohibited|disallowed|not (?:allowed|permitted|authori[sz]ed))|"
    r"(?:messages?|e-?mails?|drafts?|forms?|applications?) (?:may|must|shall|should) not be "
    r"(?:sent|posted|published|submitted)|no outgoing (?:messages?|e-?mails?)|"
    r"under no circumstances|drafts? only|(?:ask|check with) me (?:first|before)|requires? (?:my )?(?:consent|approval)|"
    r"(?:only )?(?:after|with|upon|pending|until|unless|once|if|when) (?:my |user |prior |explicit |further )*"
    r"(?:consent|confirmation|permission|approval|authorization|I (?:say|agree|approve|authorize|permit|confirm)))\b", re.I,
)
_QUOTED = re.compile(r'''"[^"]*"|(?<!\w)'[^']*'(?!\w)|“[^”]*”|‘[^’]*’|\x60[^\x60]*\x60''')
_LOCAL = re.compile(
    r"\b(?:local|offline|drafts?|summar(?:y|ies)|reports?|rows?|columns?|spreadsheets?|"
    r"duplicates?|json|csv|export|results?|listings?|alphabetically|by date)\b", re.I,
)

# Interpret only imperative clauses. A tutorial can mention all the same
# operations as a real instruction. A quoted instruction is also just data.
_DESCRIPTIVE = re.compile(
    r"\b(?:how (?:to|do|can|would|should|could)|steps? (?:to|for)|instructions? (?:to|for)|"
    r"tutorial|simulate|demonstrate|dry run|what happens|example of|whether (?:to|I|we)|"
    r"explain|discuss|describe|imagine|hypothetical)\b|"
    r"(?:^|[.!?]\s+)(?:what|which|who|why|how|when|where|is|does|should|will I|can I)\b", re.I,
)
_CONNECTOR = re.compile(r"[.!?;,]|\b(?:then|and|afterwards|finally)\b")
_PREPARATORY = re.compile(
    r"^(?:please )?(?:enter|fill|type|select|choose|complete|click|press|prepare|compose|open|navigate|visit)\b"
)
# Bind verbs that can name the same operation to a single grant, even
# across changed UI labels, nonces and worker owners.
_OPERATIONS = {
    "register": {"register", "enroll", "sign up"},
    "purchase": {"pay", "purchase", "order", "buy", "checkout"},
    "delete": {"delete", "remove", "erase"},
    "book": {"book", "reserve"},
    "update": {"update", "edit", "change", "save"},
}
_CANONICAL = {word: primary for primary, group in _OPERATIONS.items() for word in group}
_CONTROL = re.compile(
    r"^(?:(?:click|press|tap) (?:here )?(?:to )?)?(submit|complete|send|register|enroll|sign up|"
    r"purchase|pay|order|buy|checkout|book|reserve|publish|post|upload|cancel|delete|remove|erase|"
    r"approve|apply|subscribe|unsubscribe|create|update|edit|change|save|confirm|add)\b"
)
_TARGETS = {
    "register": r"registrations?|enrol(?:l)?ments?|sign[- ]?up",
    "subscribe": r"subscriptions?|mailing list|newsletters?",
    "purchase": r"purchase|payment|checkout|credit card|pay(?:ment)? now",
    "delete": r"deletion|erase|delete",
    "send": r"send|e-?mail|message",
    "upload": r"upload",
    "book": r"booking|reservation",
}


def _targets(text):
    return {op for op, words in _TARGETS.items() if re.search(rf"\b(?:{words})\b", text)}


def requested_changes(task):
    """Return a finite set of single-use permissions. Uncertainty grants none."""
    if not isinstance(getattr(task, "options", None), dict):
        return set()
    criteria = task.options.get("success_criteria", [])
    objective = task.objective.casefold().replace("’", "'")
    if (form_forbidden(objective, criteria) or _DESCRIPTIVE.search(objective)
            or any(_DENIAL.search(" ".join(text.replace("’", "'").split())) for text in (objective, *criteria))):
        return set()
    text = " ".join(_QUOTED.sub(" ", objective).split())
    directives = set()
    for matched in _DIRECTIVE.finditer(text):
        verb = matched[1]
        # “Find shipping and order status” is not a purchase instruction.
        if (matched[0].startswith(("and ", ",")) and not directives
                and not _PREPARATORY.match(text)):
            continue
        clause = _CONNECTOR.split(text[matched.end():], maxsplit=1)[0]
        if verb == "confirm" and not re.fullmatch(
            r"\s*(?:(?:the|my|our|this|a|an)\s+)?"
            r"(?:account|subscription|reservation|registration|transaction|purchase|booking|order|form)\s*",
            clause,
        ):
            # Checking the date or state of an existing transaction is read-only.
            continue
        if verb in {"send", "post", "publish", "upload"}:
            if verb == "send" and re.match(r"\s+me\b", clause):
                continue
        elif _LOCAL.search(clause) or "draft" in text:
            continue
        if verb == "order" and re.search(r"\b(?:by|status|tracking|history|number|details)\b", clause):
            continue
        if verb == "apply" and re.search(r"\b(?:filters?|sorting|criteria|rules?|formatting)\b", clause):
            continue
        if verb in {"submit", "complete", "confirm"}:
            targets = _targets(clause)
            if (not targets and verb == "complete" and text[matched.end():].startswith(" and submit ")):
                continue
            if len(targets) > 1:
                return set()
            verb = next(iter(targets), verb)
        directives.add(_CANONICAL.get(verb, verb))
    return directives


def control_operation(control, allowed):
    """Require positive alignment with a single current action grant."""
    name = " ".join((control.get("name") or "").casefold().split())
    action = _CONTROL.match(name)
    if not action:
        return None
    op = _CANONICAL.get(action[1], action[1])
    targets = _targets(name)
    if op in {"submit", "complete", "confirm"}:
        if not targets and len(allowed) == 1 and re.fullmatch(
            r"(?:\s+(?:now|(?:the )?form))?[.!]?", name[action.end():],
        ):
            # A generic confirmation is ambiguous for delivery, purchases
            # or destructive operations. Require a more specific control.
            candidate, = allowed
            return candidate if candidate in {"register", "submit", "complete", "confirm"} else None
        return next(iter(targets)) if len(targets) == 1 and targets <= allowed else None
    if op not in allowed or targets - {op}:
        return None
    return op


def protect_activation(runner, control):
    """GET is not evidence of safety for a consequential form control."""
    if not hasattr(runner, "objective"):
        return
    name = " ".join((control.get("name") or "").casefold().split())
    action = _CONTROL.match(name)
    form = control.get("form") or {}
    if not action:
        return
    if action[1] == "apply" and re.search(r"\b(?:filters?|sorting)\b", name):
        return
    if action[1] in {"apply", "add", "change", "edit", "order", "create"} and not _targets(name):
        return
    if (form.get("method") == "GET" and not form.get("search")) or control.get("href"):
        raise PermissionError("An external action requires a verifiable submission boundary")
    if not control_operation(control, requested_changes(runner)):
        raise PermissionError("Action does not match a permitted external operation")


async def local_form_preview(runner, page, binding, control, decision, options):
    """Permit a rendered-only form interaction in a standalone UI context.

    Task adapters always use the worker's authorization and receipt checks.
    A standalone controller has no network policy or delivery lease. Only
    an actionless client-side form is eligible. Permanently disconnect the
    context *before* the trial. No handler or DOM attribute is trusted to
    prevent sending a request.
    """
    form = control.get("form") or {}
    if (any(hasattr(runner, field) for field in ("policy", "token", "options"))
            or not options.get("allow_form_input") or options.get("block_forms")
            or decision.decision != "CLICK" or not decision.expected_text
            or not form or form.get("method") != "GET" or form.get("search")
            or control.get("type") != "submit" or control.get("frame") or control.get("href")
            or form_forbidden(runner.objective, options.get("success_criteria", ()))
            or any(_DENIAL.search(rule) for rule in (runner.objective, *options.get("success_criteria", ())))):
        return False
    context = page.context
    if (context.service_workers or page.workers or context.pages != [page]
            or not await binding.evaluate("""e => {
                const f=e.form;
                return !!f && f.hasAttribute('onsubmit') && !f.matches('[action],[method],[target]') &&
                    !e.matches('[formaction],[formtarget],[formmethod]') && f.action===location.href;
            }""")):
        return False
    await context.set_offline(True)
    await context.route("**/*", lambda route: route.abort())
    await context.route_web_socket("**/*", lambda socket: socket.close())
    await page.route("**/*", lambda route: route.abort())
    return True


_NEGATIVE = re.compile(
    r"\b(?:no|not|never|nothing|cannot|unable|unsuccessful(?:ly)?|incomplete|"
    r"failed|failure|error|unavailable|invalid|unauthorized|denied|declined|rejected|"
    r"pending|queued|wait(?:ing)?|required|try again|in progress|under review|"
    r"still processing|please confirm|will be|has yet to)\b|n['’]t\b", re.I,
)
_NON_RESULT = re.compile(
    r"\b(?:when|once|if|whenever|after you|before you|previous(?:ly)?|history|prior|would|"
    r"could|may|should|might|will|must|how to|example|preview|click|press|see|view|"
    r"reversed|revoked|voided|withdrawn|refunded|unsaved|yesterday|earlier|ago|"
    r"last (?:week|month|year|night)|in the past)\b|\?", re.I
)
# A successful request and a changed page are both insufficient. The new
# statement must attribute a completed outcome to the requested operation.
_RECEIVED = r"received|accepted|confirmed|completed|submitted"
_PROPOSITIONS = {
    "register": (r"registration|enrollment|sign[- ]?up", _RECEIVED, r"registered|enrolled"),
    "submit": (r"submission|form|request|application", _RECEIVED, "submitted"),
    "apply": ("application", _RECEIVED, "applied"),
    "complete": ("transaction|form", _RECEIVED, "completed"),
    "confirm": ("request|confirmation|transaction", "completed|confirmed", "confirmed"),
    "purchase": ("order|purchase|payment", "placed|paid|accepted|confirmed|completed", "purchased|paid"),
    "send": ("message|email|mail|delivery", "delivered|sent|confirmed", "sent|delivered"),
    "publish": ("publication|post|document", "published", "published"),
    "post": ("post|message|comment", "posted|published", "posted"),
    "upload": ("file|document|upload", "uploaded|completed|received", "uploaded"),
    "delete": (r"record|item|entry|account|file", "deleted|removed", "deleted|removed"),
    "book": ("booking|reservation", "confirmed|accepted|completed", "reserved|booked"),
    "cancel": ("booking|reservation|order|request|subscription", "cancelled|canceled", "cancelled|canceled"),
    "approve": ("application|request", "approved", "approved"),
    "subscribe": ("subscription", "confirmed|created|activated", "subscribed"),
    "unsubscribe": ("subscription", "cancelled|canceled|removed", "unsubscribed"),
    "update": ("settings|preferences|profile|changes|record", "updated|saved|changed", "updated|saved"),
    "create": ("profile|account|record", "created", "created"),
    "add": ("record|item", "added", "added"),
}


def _affirmation(operation, text):
    if operation not in _PROPOSITIONS or _NON_RESULT.search(text):
        return False
    subject, verb, direct = _PROPOSITIONS[operation]
    # Require the subject and predicate in one proposition. A menu label,
    # a success adjective or a button naming a possible next action cannot
    # establish a completed event.
    predicate = r"(?:(?:has|have) been |(?:is|are|was|were) )?(?:successfully )?"
    return bool(
        re.search(rf"\b(?:{subject})\s+(?:#?[\d-]+ )?{predicate}(?:{verb})\b", text)
        or re.search(rf"\b(?:we (?:have )?(?:{verb}) (?:your |the )?(?:{subject}))\b", text)
        or re.search(rf"\byou (?:have (?:been )?|are |were ){predicate}(?:{direct})\b", text)
        or re.fullmatch(rf"(?:{direct}) successfully[.!]?", text)
    )


def confirmation_digest(operation, before, after, *, objective=""):
    """Accept only a newly rendered result without contradictory feedback."""
    from .submission_subject import attributed, named_subject

    def lines(view):
        return [" ".join(line.casefold().split()) for line in (view.get("text") or "").splitlines() if line.strip()]

    previous = set(lines(before))
    fresh = [line for line in lines(after) if line not in previous]
    feedback = [item.get("text", "") for item in after.get("feedback", []) if isinstance(item, dict)]
    if (not fresh or any(_NEGATIVE.search(text) for text in (*fresh, *feedback))
            or not usable_document(after.get("http_status"))):
        return None
    if operation not in {"cancel", "unsubscribe"} and any(
        re.search(r"\b(?:cancelled|canceled|rescinded)\b", line, re.I) for line in (*fresh, *feedback)
    ):
        return None
    subject = named_subject(objective)
    proof = next((line for line in fresh if _affirmation(operation, line) and attributed(line, subject)
                  and not any(old in line for old in previous if _affirmation(operation, old))), None)
    return sha256((operation + "\0" + proof).encode()).hexdigest() if proof else None
