"""Verify a single named link activation against the next observed document.

An exact, self-contained request is eligible. No prose is delegated to this
verifier, and the proposal does not grant permission to click.
"""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from sqlalchemy import select

from ..db import AgentStep
from ..public_urls import sensitive_url
from .contracts import Claim, Criterion, Decision, Verification
from .dom_context import ACTIVE_MODAL
from .outcomes import normalized
from .rendering import PAINTED_LABEL
from .review_protocol import digest


_NOUN = r"[\w'-]+(?: [\w'-]+){0,9}"
_REQUEST = re.compile(
    rf"(?:please )?click (?:on )?(?:the )?({_NOUN}?)(?: (?:exactly )?once)?"
    rf"(?:,? and |,? then |[.;] )(?:verify|confirm|check) (?:that )?(?:the )?"
    rf"({_NOUN}?)(?: landing)? page (?:opens|loads|is open|has opened|is displayed)[.!]?"
)
_OTHER = re.compile(r"\b(?:not|never|unless|before|after|if|without|except|and|or|then|twice|until|only)\b")


@dataclass(frozen=True)
class Request:
    label: str
    name: str

    def link(self, observation):
        """Resolve the instruction against a unique current link, independent of the proposed ID."""
        labels = {self.label}
        if self.label.endswith(" for " + self.name):
            labels.add(self.name + " " + self.label.removesuffix(" for " + self.name))
        if self.label in {self.name + " link", "link for " + self.name}:
            labels.add(self.name)
        matches = [e for e in observation["elements"] if e["role"] == "link"
                   and re.sub(r" [—–-] ", " ", normalized(e["name"])) in labels]
        metrics = observation.get("observation_metrics", {})
        if (len(matches) != 1 or metrics.get("truncated") is not False
                or metrics.get("blocking_modal") is not False or observation.get("dialogs")):
            raise ValueError("A unique named link is required")
        link = matches[0]
        if (link.get("actionable") is not True or link.get("tag") != "a" or not link.get("href")
                or any(link.get(key) for key in ("frame", "form", "ambiguous", "blocked_by_modal", "sensitive"))
                or sensitive_url(link["href"]) or urlsplit(link["href"]).fragment):
            raise ValueError("The named link is unavailable")
        return link

    def check(self, choice, observation):
        link = self.link(observation)
        if (choice.decision != "CLICK" or choice.target.element_id != link["element_id"]
                or choice.input_method != "auto"):
            raise ValueError("This objective requires one pointer click on the named link")

        return link

    def propose(self, observation, step_id):
        heading = (observation.get("headings") or [""])[0]
        allowed = {self.name, self.name + " page", self.name + " landing page"}
        if (observation.get("http_status") != 200 or observation.get("dialogs") or observation.get("feedback")
                or observation.get("observation_metrics", {}).get("blocking_modal") is not False
                or len(observation["headings"]) != 1
                or normalized(heading) not in allowed or normalized(observation.get("title")) not in allowed
                or normalized(heading) not in {normalized(line) for line in observation["text"].splitlines()}
                or sensitive_url(observation["url"])):
            raise ValueError("The named page requires a matching title and visible heading on a complete document")
        source = dict(id=f"landing-{step_id}", step_id=step_id, quote=heading,
                      url=observation["url"], source_title=observation["title"])
        claim = Claim(text=heading, evidence_ids=[source["id"]])
        return source, Decision(decision="COMPLETE", claims=[claim], confidence=1,
                                observation="The destination title and heading agree",
                                reason="Check the activation against the new document",
                                expected_result="Verified link activation and landing")

    def verify(self, first, last, objective):
        """Require a dispatched interaction and independently re-read its expected destination."""
        before, after = first.observation, last.observation
        choice = Decision.model_validate(first.decision)
        link = self.check(choice, before)
        outcome = first.outcome
        interaction, target = outcome.get("interaction", {}), outcome.get("semantic", {})
        actions = [event for event in outcome.get("trace", ()) if event.get("phase") == "action"]
        if (last.number != first.number + 1 or first.status != "succeeded" or first.approved is False
                or len(actions) != 1 or actions[0].get("status") != "completed" or actions[0].get("action") != "CLICK"
                or outcome.get("activation") != activation(first.id, first.decision, before, after)
                or outcome.get("navigation_direct") or outcome.get("navigation_recovery")
                or target.get("element_id") != link["element_id"] or target.get("name") != link["name"]
                or interaction.get("verified") is not True or interaction.get("changed") is not True
                or "write_response_status" in interaction or before["http_status"] != 200
                or before["tab_id"] != after["tab_id"] or before["url"] == after["url"]
                or outcome["after_url"] != after["url"] or after["url"] != link["href"]):
            raise ValueError("Missing or inconsistent link activation receipt")
        source, proposal = self.propose(after, last.id)
        if last.decision != proposal.model_dump():
            raise ValueError("The proposed answer changed before publication")
        check = Criterion(criterion=objective, met=True, evidence_ids=[source["id"]])
        source.update(activation_step_id=first.id, activation=outcome["activation"])
        return source, Verification(complete=True, checks=[check], explanation=(
            "One click on the named link opened its destination. The page title and visible heading agree."
        ))


def activation(step_id, decision, before, after):
    """Bind the originating click to a second reading of the same landing document."""
    landing = [after[k] for k in ("url", "title", "tab_id", "http_status", "headings")]
    return digest([step_id, before, decision, landing])


def request(objective, options):
    if (options.get("mode") != "autonomous" or options.get("allow_form_input") or options.get("dataset_id")
            or options.get("output_format") not in {None, "answer"} or options.get("success_criteria") != [objective]):
        return None
    match = _REQUEST.fullmatch(normalized(objective))
    if match and not any(_OTHER.search(value) for value in match.groups()):
        return Request(*match.groups())
    return None


def _steps(session, job_id):
    # Initial provider failures have no decision and dispatched no work.
    # Never skip a failed action or rely on an unbounded action history.
    rows = list(session.scalars(select(AgentStep).where(AgentStep.job_id == job_id)
                                .order_by(AgentStep.number).limit(6)))
    if len(rows) > 5 or any(row.number != n for n, row in enumerate(rows, 1)):
        raise ValueError("Unexpected navigation history")
    rows = [r for r in rows if r.status != "failed" or r.decision or r.outcome.get("uncertain_submission")]
    if len(rows) not in (1, 2):
        raise ValueError("Expected a single click and a single confirmation")
    return rows


def next_step(runner, intent, observation, step_id):
    """An interrupted browser action is never retried to obtain a better receipt."""
    from ..db import transaction

    with transaction() as session:
        rows = _steps(session, runner.id)
        if rows[-1].id != step_id or rows[-1].status != "observed":
            raise RuntimeError("Stale navigation step")
        if len(rows) == 1:
            return None
        if rows[0].status != "succeeded" or runner.memory["evidence"]:
            raise RuntimeError("Cannot repeat an attempted activation")
        source, decision = intent.propose(observation, step_id)
        source.update(activation_step_id=rows[0].id, activation=rows[0].outcome.get("activation"))
        return source, decision


# A DOM heading may be hidden while an unrelated paragraph repeats its
# text. Bind the visible words to the heading node itself in one DOM read.
_RENDERED = """([url,title,text]) => {
    PAINTED
    if(location.href!==url || document.title!==title || (MODAL)(document).present)return false;
    const heads=document.querySelectorAll('h1,h2,h3,[role=heading]');
    if(heads.length!==1)return false;
    const h=heads[0];
    return !h.closest('[hidden],[inert],[aria-hidden=true]') && paintedLabel(h) &&
           h.innerText.trim().replace(/\\s+/g,' ')===text;
}""".replace("PAINTED", PAINTED_LABEL).replace("MODAL", ACTIVE_MODAL)


async def rendered(page, source):
    return await page.evaluate(_RENDERED, [source["url"], source["source_title"], " ".join(source["quote"].split())])


def confirm(runner, decision):
    from ..db import transaction

    intent = request(runner.objective, runner.options)
    if not intent:
        raise ValueError("Navigation request changed")
    with transaction() as session:
        first, last = _steps(session, runner.id)
        source, verification = intent.verify(first, last, runner.objective)
        if (last.status != "executing" or last.decision != decision.model_dump()
                or runner.memory["evidence"] != [source]):
            raise ValueError("Navigation evidence changed before verification")
        return verification


def current(session, task, result):
    """Reconstruct the receipt from the two job-owned steps under the publication lock."""
    intent = request(task.objective, task.options)
    if not intent:
        return True
    try:
        first, last = _steps(session, task.job_id)
        source, verification = intent.verify(first, last, task.objective)
        return (last.status == "succeeded" and result["claims"] == last.decision["claims"]
                and result["evidence"] == [dict(source, verification_status="verified")]
                and result["verification"] == verification.model_dump())
    except (TypeError, KeyError, ValueError, AttributeError, IndexError):
        return False
