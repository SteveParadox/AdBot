"""Choose work inside the trusted lifecycle, never an execution permission."""

from __future__ import annotations
from dataclasses import dataclass

from .adjudication import Judgment, _review_index
from .evidence import Assessment, Decision, identity, observations
from .language import DETERMINER, tokenize
from .logic import Status
from .nominals import nominal_form

REVISION = "reading-13"


@dataclass(frozen=True, slots=True)
class Resolution:
    level: int
    reason: str
    decision: Decision
    analysis: Judgment | None

    @property
    def critical(self):
        return self.analysis is not None

    @property
    def counterfactual(self):
        return bool(self.analysis and self.analysis.challenged)

    @property
    def authorization_required(self):
        return self.level == 5

    def summary(self):
        detail = (
            self.analysis.summary()
            if self.analysis
            else dict(
                version=1,
                primary=self.decision.status.value,
                initial="not_run",
                objections=[],
                seek=[],
                checks=0,
                pivotal=[],
                controls=[],
                conclusion=self.decision.identity,
            )
        )
        return dict(detail, level=self.level, reason=self.reason, policy_revision=REVISION)


def _literal(spec, subject, data, primary, now):
    """Require a complete literal assertion with no implicit relation or scope."""
    if (
        len(data) != 1
        or len(spec.atoms) > 2
        or spec.clarification
        or primary.status != Status.SUPPORTED
        or spec.inquiry is not None
        or primary.gaps
        or any(
            f.status != Status.SUPPORTED
            or f.reasons
            or len(f.references) != 1
            or f.references[0].reason != "asserted"
            or f.required_sources != 1
            for f in primary.findings
        )
    ):
        return False
    item = data[0]
    if (
        identity(item.subject) != identity(subject)
        or item.obstacle(subject, now)
        or item.supersedes
        or item.role not in ("description", "detail")
        or item.label
    ):
        return False
    words = tokenize(item.text)
    if words and words[-1].value == ".":
        words.pop()
    if not words or any(not w.value.isalpha() for w in words):
        return False
    raw = [w.value for w in words]
    phrase = [w.value for w in tokenize(spec.target)]
    if not phrase or spec.target.lower() != spec.target or any(w.raw != w.value for w in words[1:]):
        return False
    if len(spec.atoms) == 1:
        if raw[:2] not in (["this", "is"], ["it", "is"]):
            return False
        rest = raw[2:]
        if rest and rest[0] in {"a", "an", "the"}:
            rest = rest[1:]
        return len(rest) == len(phrase) and rest[:-1] == phrase[:-1] and nominal_form(phrase[-1], rest[-1])
    if (
        len(raw) <= len(phrase) + 1
        or raw[0] not in {"this", "these"}
        or raw[1 : len(phrase)] != phrase[:-1]
        or not nominal_form(phrase[-1], raw[len(phrase)])
    ):
        return False
    tail = raw[len(phrase) + 1 :]
    required = spec.nodes[spec.atoms[-1]]
    if required.kind != "property" or required.governed_by is not None:
        return False
    wanted = [w.value for w in tokenize(required.text)]
    if not wanted:
        return False
    if tail[0] in {"have", "has"} and wanted[0] in DETERMINER:
        tail = tail[1:]
    return wanted == tail


def _risk(spec):
    if spec.clarification:
        return "scope"
    if any(n.negative or n.bounds for n in spec.nodes):
        return "polarity_or_bound"
    if len(spec.atoms) > 2 or any(n.op not in ("atom", "all") for n in spec.nodes):
        return "dependencies"
    return None


def resolve(spec, subject, passages, *, now, consequential=False, reader=None):
    if reader is not None and (reader.spec != spec or reader.entity != subject):
        raise ValueError("Read belongs to another evaluation")
    index = observations(passages)
    risk = _risk(spec)
    primary = None
    if not consequential and not risk and len(index) == 1:
        reader = reader or Assessment(spec, subject)
        data = tuple(index.values())
        primary = reader.read(data, now=now)
        if _literal(spec, subject, data, primary, now):
            return Resolution(1 if len(spec.atoms) == 1 else 2, "literal", primary, None)
    # The critic never sees an earlier verdict. Disagreement or contrary
    # sources trigger a challenge even on an otherwise simple request.
    joined = _review_index(
        spec,
        subject,
        index,
        now,
        reader,
        counterfactual=True,
        force_challenge=bool(risk or consequential),
        existing=primary,
    )
    if consequential:
        return Resolution(5, "consequence", joined.decision, joined)
    if joined.challenged:
        return Resolution(4, risk or "disagreement", joined.decision, joined)
    return Resolution(3, "missing_evidence" if joined.seek else "interpretation", joined.decision, joined)


def validated(spec, subject, passages, resolution, *, now, consequential=False):
    """Fresh replay. No caller-selected interpretation or cached judgment."""
    try:
        facts = observations(passages)
        return resolution == resolve(spec, subject, facts.values(), now=now, consequential=consequential) and all(
            k in facts and not facts[k].obstacle(subject, now) for k in resolution.decision.citations
        )
    except (KeyError, IndexError, ValueError, TypeError, AttributeError):
        return False


class Work:
    """Logical assessments seen on replay. One instance per evaluator and job.

    Rebuilding from the step ledger reproduces these counts. It doesn't undo
    any physical page or inference charges. Those always come from SQL.
    """

    def __init__(self):
        self.levels = [0] * 5
        self.reused = 0
        self.controls = 0
        self.visited = 0
        self.reduced = 0
        self.increased = 0

    def include(self, item, old=None):
        current = item.get("review", {})
        level = current.get("level")
        if level is None:
            return
        previous = (old or {}).get("review", {}).get("level")
        self.levels[level - 1] += 1
        self.controls += len(current.get("controls", ()))
        if previous:
            self.reduced += int(level < previous)
            self.increased += int(level > previous)

    def summary(self):
        return dict(
            policy="adaptive",
            policy_revision=REVISION,
            visited=self.visited,
            decisions=sum(self.levels),
            cache_hits=self.reused,
            controls=self.controls,
            levels=list(self.levels),
            escalations=self.increased,
            deescalations=self.reduced,
            highest_level=max((i + 1 for i, n in enumerate(self.levels) if n), default=0),
        )


def presentation(visible, job, task, confirmed, now):
    """Show only the permitted task's progress. Never infer verification from progress."""
    from .advice import available, deployment, ledger
    from ...config import settings

    if not visible and job.status == "completed":
        return {"reasoning": dict(available=False, verified=False, levels=[], model_calls=task.model_calls)}
    if type(job.execution_state.get("observed_steps", 0)) is not int:
        return {}
    info = visible.get("reasoning")
    limits = visible.get("adaptive_budget")
    book = visible.get("directory", {})
    if not (isinstance(info, dict) and isinstance(limits, dict) and isinstance(book, dict)):
        return {}
    levels = info.get("levels")
    if (
        set(info) != set(Work().summary())
        or info.get("policy_revision") != REVISION
        or info.get("policy") != "adaptive"
        or not isinstance(levels, list)
        or len(levels) != 5
        or any(type(n) is not int or n < 0 for n in levels)
        or any(type(v) is not int or v < 0 for k, v in info.items() if k not in {"policy", "policy_revision", "levels"})
        or sum(levels) != info["decisions"]
        or any(
            type(limits.get(k)) not in (int, float) for k in ("deadline", "max_tokens", "max_model_calls", "max_steps")
        )
        or not isinstance(book.get("records"), dict)
    ):
        return {}
    config = job.snapshot["configuration"]
    rows = book["records"].values()
    if any(not isinstance(r, dict) or "classification" not in r or "missing" not in r for r in rows):
        return {}
    gaps = sum(
        r["classification"] == "unknown" or (r["classification"] == "match" and bool(r["missing"])) for r in rows
    )
    limitations = list(book.get("issues", ()))
    if gaps:
        if not deployment(settings()) or task.options.get("adaptive_advice") and not available(task.options):
            limitations.append("model_unavailable")
        elif not task.options.get("adaptive_advice"):
            limitations.append("deterministic_only")
    if job.execution_state.get("ranking_skipped"):
        limitations.append("ranking_skipped")
    try:
        history = ledger(job, task)
        last = history[-1]["status"] if history else "not_used"
    except (TypeError, ValueError, PermissionError):
        last = "pending"
        confirmed = False
    return {
        "reasoning": dict(
            visible["reasoning"],
            advice=last,
            verified=confirmed,
            unresolved=gaps,
            limitations=limitations,
            pages=job.pages_visited,
            remaining_pages=max(0, config["max_pages"] - job.pages_visited),
            remaining_steps=max(0, limits["max_steps"] - job.execution_state.get("observed_steps", 0)),
            remaining_seconds=max(0, limits["deadline"] - now),
            model_calls=task.model_calls,
            prompt_tokens=task.prompt_tokens,
            completion_tokens=task.completion_tokens,
            remaining_calls=max(0, limits["max_model_calls"] - task.model_calls),
            remaining_tokens=max(0, limits["max_tokens"] - task.prompt_tokens - task.completion_tokens),
            estimated_cost=None if task.model_calls else 0,
        )
    }


def visible_progress(state):
    """Validate resources and unverified progress before projecting an active task."""
    from math import isfinite

    if "adaptive_budget" in state:
        b = state["adaptive_budget"]
        if (
            not isinstance(b, dict)
            or any(type(b.get(k)) is not int or b[k] < 1 for k in ("max_steps", "max_tokens", "max_model_calls"))
            or type(b.get("deadline")) not in (int, float)
            or not isfinite(b["deadline"])
            or b.get("tier") != "adaptive"
        ):
            raise ValueError("Damaged reading budget")
    for k in ("model_requests", "provider_failures"):
        series = state.get(k, [])
        if not isinstance(series, list) or any(not isinstance(item, dict) for item in series):
            raise ValueError("Damaged provider history")
    directory = state.get("directory", {})
    if (
        not isinstance(state.get("model_usage", {}), dict)
        or not isinstance(directory, dict)
        or not isinstance(directory.get("records", {}), dict)
        or any(not isinstance(r, dict) or "classification" not in r for r in directory.get("records", {}).values())
        or any(not isinstance(directory.get(k, []), list) for k in ("issues", "pages", "totals"))
        or any(not isinstance(issue, str) for issue in directory.get("issues", []))
    ):
        raise ValueError("Damaged reading history")
    return state
