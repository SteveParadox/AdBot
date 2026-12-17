"""Conservative request capabilities; unknown support stays unknown.

Explicit context configuration and bounded runtime rejection adaptation remain
authoritative. No provider secrets or tenant state belong in this registry.
"""
from dataclasses import dataclass, asdict
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


Deployment = Annotated[str, Field(pattern=r"^[a-z_]{1,32}:[^\s]{1,256}$")]


class WireProfile(BaseModel):
    """Operator-only OpenAI-compatible options, with no endpoint or policy controls."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    response: Literal["schema", "object", "prompt"] | None = None
    reasoning: Literal["reasoning", "reasoning_effort", "off"] | None = None
    output: Literal["max_tokens", "max_completion_tokens"] | None = None
    max_output_tokens: int | None = Field(default=None, ge=256, le=8000)


@dataclass(frozen=True)
class Capabilities:
    json_mode: bool = True
    json_schema: bool = False
    tool_calling: bool | None = None
    streaming: bool | None = None
    reasoning_parameter: str | None = None
    context_tokens: int | None = None
    max_output_tokens: int | None = None
    multimodal: bool = False
    timeout_seconds: float = 8
    supported_parameters: tuple = ("model", "messages", "temperature", "max_tokens", "response_format")

    def snapshot(self):
        return asdict(self)


def capabilities(cfg, provider, model, *, native=False):
    oss = "/gpt-oss-" in model
    strict = (provider in {"groq", "groq_secondary", "openrouter"} and oss
              or provider == "nvidia" and model.startswith("nvidia/nemotron-3.5-lightning-"))
    reasoning = ("reasoning" if provider == "openrouter" else "reasoning_effort") if oss and not native else None
    output = ("max_completion_tokens" if provider in {"groq", "groq_secondary"}
              and model.startswith("openai/gpt-oss-") else "max_tokens")
    profile = cfg.ai_wire_profiles.get(f"{provider}:{model}")
    json_mode = True
    maximum = cfg.ai_max_output_tokens
    if profile:
        maximum = min(maximum, profile.max_output_tokens or maximum)
        if not native:
            if profile.response:
                strict = profile.response == "schema"
                json_mode = profile.response != "prompt"
            if profile.reasoning:
                reasoning = None if profile.reasoning == "off" else profile.reasoning
            output = profile.output or output
    fields = ["model", "messages", "temperature", output]
    if json_mode:
        fields.append("response_format")
    if reasoning:
        fields.append(reasoning)
    if provider == "openrouter":
        fields.append("provider")
    if provider == "nvidia" and model.startswith("nvidia/nemotron-3.5-lightning-"):
        fields.append("chat_template_kwargs")
    # Both limits are ceilings. A model-wide entry cannot enlarge an
    # endpoint's window, or vice versa.
    limits = [cfg.ai_context_windows[name] for name in (model, provider) if name in cfg.ai_context_windows]
    if native:
        limits.append(cfg.ollama_context_for(model))
    if not limits and provider in {"groq", "groq_secondary", "openrouter"} and model.startswith("openai/gpt-oss-"):
        limits.append(131072)
    return Capabilities(json_mode=json_mode, json_schema=bool(strict), reasoning_parameter=reasoning,
                        context_tokens=min(limits, default=None),
                        max_output_tokens=maximum,
                        multimodal=cfg.supports_vision(provider, model, native=native),
                        timeout_seconds=cfg.ai_primary_fallback_timeout_seconds,
                        supported_parameters=tuple(fields))
