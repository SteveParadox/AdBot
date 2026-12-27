"""Durable, tightening-only resource limits for read-only research tasks."""
from math import isfinite
import re

from .semantic_routing import read_only_candidate
from .routing import prompt_lookup


def adaptive_budget(objective, route, options, *, started_at, duration, previous=None):
    """Choose an initial envelope; a stored envelope can only become smaller.

    The absolute deadline is anchored to the durable job start, never to resume
    time. Unclassified, side-effecting and structured collection tasks retain
    existing server/user token and step limits, with a finite model-call ceiling.
    """
    hard = {"max_tokens": options["max_tokens"], "max_steps": options["max_steps"],
            "deadline": started_at + duration, "max_model_calls": 50}
    criteria = options.get("success_criteria") or [objective]
    eligible = (options.get("mode") == "autonomous" and not options.get("allow_form_input")
                and options.get("output_format") in (None, "answer")
                and route.name in {"informational", "research", "comparison", "enumeration", "general"} and not route.entity
                and read_only_candidate(objective)
                and all(read_only_candidate(criterion) for criterion in criteria))
    tier = "configured"
    if route.name == "adaptive":
        # One optional batch per observation. Hold back the final admission
        # for verification even though the current terminal replay is local.
        from ..config import settings

        tier = "adaptive"
        hard["max_tokens"] = min(hard["max_tokens"], settings().agent_max_tokens)
        hard["max_steps"] = min(hard["max_steps"], settings().agent_max_steps)
        hard["max_model_calls"] = min(24, hard["max_steps"] + 1)
    elif eligible:
        from .outcomes import quantity_request

        terms = len(objective.split())
        target = (quantity_request(objective, criteria) or {}).get("minimum", 0)
        complex_request = (len(criteria) > 3 or terms > 45 or target >= 20 or
                           re.search(r"\b(?:exhaustive|every|all|comprehensive|systematic)\b", objective, re.I))
        if complex_request:
            tier, limits = "complex", (90000, 80, 600, 48)
        elif route.name == "informational" and prompt_lookup(objective) and len(criteria) == 1 and terms <= 20:
            tier, limits = "simple", (12000, 8, 120, 6)
        elif route.name == "comparison" or len(criteria) > 1 or terms > 20 or target >= 5:
            tier, limits = "moderate", (45000, 40, 240, 24)
        else:
            tier, limits = "simple", (20000, 20, 120, 12)
        tokens, steps, seconds, calls = limits
        hard.update(max_tokens=min(hard["max_tokens"], tokens), max_steps=min(hard["max_steps"], steps),
                    deadline=min(hard["deadline"], started_at + seconds), max_model_calls=calls)
    if previous is not None:
        # Fail closed on malformed internal checkpoint state. Do not silently
        # expand a partially consumed execution envelope.
        if (not isinstance(previous, dict) or type(previous.get("version")) is not int
                or previous["version"] != 1 or not {"max_tokens", "max_steps", "deadline", "max_model_calls", "tier"} <= previous.keys()
                or previous["tier"] not in {"configured", "simple", "moderate", "complex", "adaptive"}):
            raise ValueError("Invalid adaptive budget checkpoint")
        for name in ("max_tokens", "max_steps", "deadline", "max_model_calls"):
            old = previous.get(name)
            if name == "max_model_calls" and old is None:
                continue
            if (type(old) not in ((int, float) if name == "deadline" else (int,))
                    or not isfinite(old) or old <= 0):
                raise ValueError("Invalid adaptive budget checkpoint limit")
            hard[name] = old if hard[name] is None else min(hard[name], old)
        if tier == "configured":
            tier = previous.get("tier", tier)
    return {"version": 1, "tier": tier, **hard}


def model_call_available(envelope, admitted, purpose):
    maximum = envelope.get("max_model_calls") if envelope else None
    if maximum is None:
        return True
    # Configured workflows do not necessarily have separate synthesis or verification calls.
    if envelope.get("tier") == "adaptive":
        return admitted < maximum - int(purpose != "verify")
    if envelope.get("tier") == "configured":
        return admitted < maximum
    # Leave two admissions for synthesis/verification where possible.
    limit = maximum if purpose == "verify" else max(0, maximum - (1 if purpose == "synthesize" else 2))
    return admitted < limit
