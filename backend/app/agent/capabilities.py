"""Conservative request capabilities; unknown support stays unknown.

Explicit context configuration and bounded runtime rejection adaptation remain
authoritative. No provider secrets or tenant state belong in this registry.
"""
from dataclasses import dataclass, asdict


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
    fields = ["model", "messages", "temperature", "max_tokens", "response_format"]
    if provider in {"groq", "groq_secondary"} and model.startswith("openai/gpt-oss-"):
        fields[fields.index("max_tokens")] = "max_completion_tokens"
    if reasoning:
        fields.append(reasoning)
    if provider == "openrouter":
        fields.append("provider")
    if provider == "nvidia" and model.startswith("nvidia/nemotron-3.5-lightning-"):
        fields.append("chat_template_kwargs")
    return Capabilities(json_schema=bool(strict), reasoning_parameter=reasoning,
                        context_tokens=cfg.ai_context_windows.get(provider, cfg.ai_context_windows.get(model)),
                        max_output_tokens=cfg.ai_max_output_tokens,
                        multimodal=cfg.supports_vision(provider, model, native=native),
                        timeout_seconds=cfg.ai_primary_fallback_timeout_seconds,
                        supported_parameters=tuple(fields))
