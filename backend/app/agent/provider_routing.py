"""Select among configured providers using reviewed, comparable task outcomes.

Only operator settings can supply a review. No responses, memory entries or
retrieved content participate in its creation or approval.
"""
import hashlib
import json
import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .capabilities import capabilities, eligible_deployments
from .model_contract import response_schema


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class OutcomeScore(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    provider: str = Field(pattern=r"^[a-z_]{1,32}$")
    verified: int = Field(ge=0)
    false_successes: int = Field(ge=0)
    p95_ms: int = Field(ge=1, le=600_000)
    # Mean cost per evaluation task including retries. Null means unknown.
    mean_cost_microusd: int | None = Field(ge=0, le=1_000_000_000)


class RoutingReview(BaseModel):
    """One held-out cohort with the same cases and budgets for each provider."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = Field(strict=True, ge=1, le=1)
    approved: bool = Field(strict=True)
    revision: int = Field(strict=True, ge=1, le=1_000_000)
    expires_at: int = Field(strict=True, gt=0)
    mode: Literal["fixture", "live"]
    purpose: str = Field(pattern=r"^[a-z_]{1,40}$")
    complexity: Literal["simple", "complex"]
    dataset_sha256: Digest
    report_sha256: Digest
    configuration_sha256: Digest
    samples: int = Field(strict=True, ge=20, le=1_000_000)
    scores: tuple[OutcomeScore, ...] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def comparable(self):
        if len(set(score.provider for score in self.scores)) != len(self.scores):
            raise ValueError("Duplicate provider score")
        if any(score.verified + score.false_successes > self.samples for score in self.scores):
            raise ValueError("Outcomes exceed evaluation sample count")
        return self


def complexity_for(kind, payload):
    """A task stratum, never a permission or a quality estimate."""
    if (kind in {"plan", "research_plan", "research_synthesis", "research_verify"}
            or (payload.get("task_plan") or {}).get("complex_plan")
            or (payload.get("execution_route") or {}).get("name") in {"comparison", "workflow"}
            or len(payload.get("success_criteria") or []) > 1
            or len(payload.get("evidence") or []) > 12
            or len(payload.get("records") or []) > 12):
        return "complex"
    return "simple"


def routing_signature(cfg, kind, schema, system, *, visual=False):
    """Reproducible binding for an external evaluator. Credentials are excluded."""
    deployments = []
    for name in cfg.ai_provider_order.split(","):
        name = name.strip()
        base, _, model = cfg.provider_endpoint(name)
        snapshot = capabilities(cfg, name, model).snapshot()
        profile = cfg.ai_wire_profiles.get(f"{name}:{model}")
        if profile and (profile.family != "chat" or profile.allowed_purposes is not None):
            snapshot["family"] = profile.family
            snapshot["allowed_purposes"] = profile.allowed_purposes
        deployments.append((name, base.rstrip("/"), model, snapshot))
    binding = {
        "version": 1, "purpose": kind, "schema": response_schema(schema), "system": system,
        "deployments": deployments, "visual": visual, "json_mode": cfg.ai_json_mode,
        "max_chars": cfg.ai_max_request_chars, "effort": cfg.ai_reasoning_effort,
        "thinking": cfg.nvidia_thinking_enabled, "primary_timeout": cfg.ai_timeout_seconds,
        "fallback_timeout": cfg.ai_fallback_timeout_seconds,
    }
    if kind in cfg.ai_local_only_purposes:
        binding["local_only"] = True
    # A TPM limit can compact the actual prompt. Neither its measured
    # quality nor recovery latency under RPM limits transfers unchanged.
    if cfg.ai_provider_rpm or cfg.ai_provider_tpm:
        binding["rpm"], binding["tpm"] = cfg.ai_provider_rpm, cfg.ai_provider_tpm
    return hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def reviewed_order(cfg, indices, kind, payload, schema, system, *, visual, available_ms):
    """Promote one qualified peer, leaving every fallback in original order."""
    if (not cfg.ai_routing_reviews or not cfg.ai_provider_order or len(indices) < 2
            or any(name.strip() == "local" for name in cfg.ai_provider_order.split(","))):
        return indices, None
    tier = complexity_for(kind, payload)
    mode = "fixture" if cfg.fixture_mode else "live"
    eligible = [r for r in cfg.ai_routing_reviews if r.approved and r.mode == mode and r.expires_at > time.time()
                and r.purpose == kind and r.complexity == tier]
    if not eligible:
        return indices, None
    signature = routing_signature(cfg, kind, schema, system, visual=visual)
    matches = [r for r in eligible if r.configuration_sha256 == signature]
    if len(matches) != 1:
        return indices, None
    review = matches[0]
    names = [name.strip() for name in cfg.ai_provider_order.split(",")]
    eligible_indices = eligible_deployments(cfg, cfg.model_providers(), names, kind)
    # Compare against the first eligible deployment. A filtered-out
    # primary cannot be the quality baseline, and a rotating handoff may
    # not reorder a chain using a review of the default order.
    if list(indices) != eligible_indices:
        return indices, None
    scores = {s.provider: s for s in review.scores}
    baseline = scores.get(names[indices[0]])
    if not baseline or set(scores) - {names[i] for i in eligible_indices}:
        return indices, None
    candidates = []
    for index in indices[1:]:
        name = names[index]
        score = scores.get(name)
        if not score or score.false_successes or score.verified < max(1, baseline.verified):
            continue
        if score.p95_ms > min(available_ms, cfg.ai_fallback_timeout_seconds * 1000):
            continue
        if visual and not cfg.supports_vision(name, cfg.provider_endpoint(name)[2]):
            continue
        if score.verified == baseline.verified:
            # For equivalent outcomes require an actual improvement and no
            # regression on the other measured resource. Unknown is not free.
            cost, previous = score.mean_cost_microusd, baseline.mean_cost_microusd
            if (cost is None) != (previous is None):
                continue
            if score.p95_ms > baseline.p95_ms or cost is not None and cost > previous:
                continue
            if not baseline.false_successes and score.p95_ms == baseline.p95_ms and cost == previous:
                continue
        candidates.append((-score.verified, score.mean_cost_microusd is None, score.mean_cost_microusd,
                           score.p95_ms, index))
    if not candidates:
        return indices, None
    index = min(candidates)[-1]
    winner = scores[names[index]]
    return [index, *(i for i in indices if i != index)], {
        "source": "evaluated", "mode": mode, "complexity": tier, "revision": review.revision,
        "report_sha256": review.report_sha256, "samples": review.samples, "verified": winner.verified,
        "p95_ms": winner.p95_ms, "mean_cost_microusd": winner.mean_cost_microusd,
    }
