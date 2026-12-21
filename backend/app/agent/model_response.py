"""Classify bounded provider responses without touching retries or billing.

Only fixed local labels and schema field names leave the diagnostics path.
The caller owns quota receipts, capability observations and failover.
"""
from dataclasses import dataclass
import json
import math
import re

import httpx
from pydantic import ValidationError

from .capability_registry import rejected_feature
from .model_contract import (
    MAX_REJECTION_BYTES, ModelError, ModelRefusal, ModelUnclearRejection, rejection_diagnostic,
)


def failure_category(reason):
    text = reason.casefold()
    if "401" in text or "403" in text or "authentication" in text:
        return "credentials"
    if "429" in text or "quota" in text or "rate limit" in text:
        return "rate_limit"
    if "context" in text or "413" in text:
        return "context"
    if "schema" in text or "json" in text or "contract" in text or "envelope" in text:
        return "response_contract"
    if "connecttimeout" in text:
        return "connection_timeout"
    if "readtimeout" in text:
        return "read_timeout"
    if "timeout" in text or "time slice" in text:
        return "timeout"
    if any(code in text for code in ("400", "404", "422")):
        return "configuration"
    if re.search(r"\b5\d\d\b", text):
        return "provider_outage"
    if any(word in text for word in ("connect", "protocol", "network")):
        return "network"
    return "provider_error"


def context_rejection(status, body):
    return status in {400, 413, 422} and bool(re.search(
        r"context[_ -](?:length|window|limit)|too many tokens|maximum (?:input|prompt) (?:length|tokens)|"
        r"prompt (?:is )?too (?:long|large)|input (?:is )?too (?:long|large)", body, re.I,
    ))


def provider_rejection_category(body):
    """Return only a fixed diagnostic label, never provider-supplied text."""
    for category, pattern in (
        ("structured output", r"json[_ ]schema|structured output|response_format|json_validate_failed"),
        ("reasoning parameter", r"reasoning[_ ]effort|reasoning parameter"),
        ("output token limit", r"max_(?:completion_)?tokens|output token limit"),
        ("multimodal input", r"image_url|multimodal|vision input"),
        ("model selection", r"model_not_found|unsupported model"),
    ):
        if re.search(pattern, body, re.I):
            return category
    return None


def provider_reset_seconds(value):
    """Accept numeric seconds and provider durations such as 1m2.5s."""
    if not value or len(value) > 96:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return min(86400, float(value))
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", value)
    if parts and "".join(amount + unit for amount, unit in parts) == value:
        scale = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
        return min(86400, sum(float(amount) * scale[unit] for amount, unit in parts))
    return None


def quota_signals(headers, request_tokens):
    """Use the longest applicable window, even on errors or a malformed reply."""
    low, reset = False, 0
    for resource, threshold in (("requests", 1), ("tokens", request_tokens)):
        try:
            remaining = float(headers["x-ratelimit-remaining-" + resource])
        except (KeyError, ValueError):
            continue
        if not math.isfinite(remaining):
            continue
        low = low or remaining <= threshold
        if remaining <= 0:
            delay = provider_reset_seconds(headers.get("x-ratelimit-reset-" + resource))
            reset = max(reset, delay or 0)
    return low, reset


async def response_bytes(response):
    """A rejection can only be classified after reading its complete bounded body."""
    successful = response.status_code == 200
    limit = 2_000_000 if successful else MAX_REJECTION_BYTES
    raw = bytearray()
    try:
        async for chunk in response.aiter_bytes():
            if len(raw) + len(chunk) > limit:
                if not successful:
                    raise ModelUnclearRejection("Provider rejection exceeds inspection limit")
                raise ModelError("Model response exceeds size limit")
            raw.extend(chunk)
    except httpx.DecodingError:
        if not successful:
            raise ModelUnclearRejection("Provider rejection could not be decoded") from None
        raise ModelError("Invalid provider response envelope encoding") from None
    return raw


@dataclass(frozen=True, slots=True)
class Rejection:
    status: int
    generated: bool
    category: str | None = None
    feature: str | None = None
    context: bool = False

    @property
    def transient(self):
        return self.status in {408, 429} or self.status >= 500

    @property
    def uncertain_usage(self):
        # An unrecognized success status (e.g. accepted for processing)
        # cannot establish that the request was rejected before generation.
        return self.generated or self.status >= 500 or self.status == 408 or 200 <= self.status < 300

    @property
    def failure_category(self):
        if self.status == 408:
            return "timeout"
        if self.uncertain_usage and not self.transient and self.status not in {401, 403}:
            return "response_contract"
        return failure_category(self.reason)

    @property
    def reason(self):
        reason = f"Model provider returned HTTP {self.status}"
        if self.category:
            reason += f" (request rejection associated with {self.category})"
        return reason


def classify_rejection(status, raw, submitted, *, native):
    """A reply can carry a refusal or generation cost even when HTTP failed."""
    diagnostic, generated, blocked = rejection_diagnostic(raw, native=native)
    if blocked:
        raise ModelRefusal("Provider declined to return a usable response")
    # Contradictory size and generation signals give no safe basis for
    # refunding the attempt or learning a smaller permanent request limit.
    if not generated and (status == 413 or context_rejection(status, diagnostic)):
        return Rejection(status, generated, context=True)
    category = feature = None
    if status in {400, 403, 422}:
        category = provider_rejection_category(diagnostic)
        feature = rejected_feature(status, diagnostic, submitted)
        if feature:
            category = "reasoning parameter" if feature == "reasoning_parameter" else "structured output"
    return Rejection(status, generated, category, feature)


def validation_failure(exc, schema):
    """Describe malformed output without repeating unknown keys or untrusted input."""
    errors = []
    if isinstance(exc, ValidationError):
        errors = [
            {"field": error["loc"][0] if error["loc"] and error["loc"][0] in schema.model_fields else "$",
             "type": error["type"]}
            for error in exc.errors(include_input=False, include_context=False)[:5]
        ]
        reason = "Response schema validation failed: " + "; ".join(
            f"{error['field']} ({error['type']})" for error in errors
        )
    elif isinstance(exc, json.JSONDecodeError):
        reason = "Invalid JSON response"
    else:
        reason = "Invalid provider response envelope"
    malformed = isinstance(exc, (ValidationError, json.JSONDecodeError, KeyError, IndexError, TypeError))
    return reason, errors, malformed
