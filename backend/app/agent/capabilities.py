"""Conservative request capabilities; unknown support stays unknown.

Explicit context configuration and bounded runtime rejection adaptation remain
authoritative. No provider secrets or tenant state belong in this registry.
"""
from dataclasses import dataclass, asdict
from ipaddress import ip_address, ip_network
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


Deployment = Annotated[str, Field(pattern=r"^[a-z_]{1,32}:[^\s]{1,256}$")]
Purpose = Literal[
    "plan", "route", "classify", "decide", "synthesize", "verify", "extract",
    "research_plan", "research_rank", "research_coverage", "research_synthesis",
    "research_verify", "research_direct",
]


class WireProfile(BaseModel):
    """Operator-only OpenAI-compatible options, with no endpoint or policy controls."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    response: Literal["schema", "object", "prompt"] | None = None
    reasoning: Literal["reasoning", "reasoning_effort", "off"] | None = None
    output: Literal["max_tokens", "max_completion_tokens"] | None = None
    max_output_tokens: int | None = Field(default=None, ge=256, le=8000)
    context_tokens: int | None = Field(default=None, ge=256, le=1_000_000)
    # Explicit negative capabilities prevent sending chat data to an endpoint
    # that can only embed, rerank, or execute tools. No new protocol is enabled.
    family: Literal["chat", "embedding", "reranker", "tool_only"] = "chat"
    allowed_purposes: tuple[Purpose, ...] | None = Field(default=None, max_length=32)

    @field_validator("allowed_purposes", mode="before")
    @classmethod
    def immutable_purposes(cls, values):
        return tuple(values) if isinstance(values, list) else values

    def permits(self, purpose):
        return self.family == "chat" and (self.allowed_purposes is None or purpose in self.allowed_purposes)


def eligible_deployments(cfg, providers, names, purpose):
    """Intersect administrator restrictions before ranking or opening clients.

    Keep original indexes for SQL accounting, endpoint locality and timeouts.
    No payload field, provider output or reviewed score can widen eligibility.
    """
    local_only = purpose in cfg.ai_local_only_purposes
    indices = []
    for index, (name, (_, _, model)) in enumerate(zip(names, providers, strict=True)):
        if local_only and not cfg.model_provider_is_local(index):
            continue
        profile = cfg.ai_wire_profiles.get(f"{name}:{model}")
        if profile is None or profile.permits(purpose):
            indices.append(index)
    return indices


def validate_private_endpoint(endpoint):
    """A local-only policy cannot accept a public host named 'local'.

    Require an explicit address so this policy is independent of DNS results,
    search suffixes, and changing service discovery records.
    """
    parsed = urlsplit(endpoint)
    allowed = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7")
    try:
        address = ip_address(parsed.hostname)
        if (not any(address in ip_network(block) for block in allowed)
                or parsed.scheme not in {"http", "https"} or parsed.username is not None
                or parsed.query or parsed.fragment or parsed.port == 0 or "%" in parsed.netloc
                or "\\" in endpoint or any(ord(char) < 33 for char in endpoint)):
            raise ValueError
    except ValueError:
        raise ValueError("Local-only model purposes require a loopback or private IP literal") from None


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
    if profile and profile.context_tokens is not None:
        limits.append(profile.context_tokens)
    return Capabilities(json_mode=json_mode, json_schema=bool(strict), reasoning_parameter=reasoning,
                        context_tokens=min(limits, default=None),
                        max_output_tokens=maximum,
                        multimodal=cfg.supports_vision(provider, model, native=native),
                        timeout_seconds=cfg.ai_primary_fallback_timeout_seconds,
                        supported_parameters=tuple(fields))
