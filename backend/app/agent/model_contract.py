"""Provider wire contracts. Validate untrusted envelopes before accepting model content."""
import copy
from functools import lru_cache
import hashlib
from itertools import chain
import json
import math
import re


class ModelError(RuntimeError):
    pass


class ModelContextExceeded(ModelError):
    def __init__(self, message, components=None):
        super().__init__(message)
        self.components = components or {}


class ModelRefusal(ModelError):
    """An explicit refusal is terminal. Never retry it through a different provider."""


class ModelUnclearRejection(ModelError):
    """A rejection exceeded the inspection bound and may contain a refusal."""


MAX_REJECTION_BYTES = 64 * 1024


def unique_fields(pairs):
    result = {}
    for field, value in pairs:
        if field in result:
            raise ValueError("Duplicate JSON response fields are ambiguous")
        result[field] = value
    return result


def _number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Invalid JSON number")
    return number


def _json(raw):
    return json.loads(raw, object_pairs_hook=unique_fields, parse_constant=_number, parse_float=_number)


@lru_cache(maxsize=32)
def response_schema(schema):
    document = schema.model_json_schema()

    def compact(node):
        if isinstance(node, dict):
            # Display labels repeat property names and consume context without
            # changing validation. Preserve properties actually named "title".
            if isinstance(node.get("title"), str):
                node.pop("title")
            for value in node.values():
                compact(value)
        elif isinstance(node, list):
            for value in node:
                compact(value)

    compact(document)
    return document


@lru_cache(maxsize=64)
def contract_id(purpose, schema):
    """A class name alone is not a stable response contract across tasks."""
    inputs = [purpose, schema.__module__, schema.__qualname__, response_schema(schema)]
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@lru_cache(maxsize=32)
def structured_response_format(schema):
    """Require the full wire shape; local validators still enforce action semantics."""
    document = copy.deepcopy(response_schema(schema))

    def has_open_mapping(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and (
                "properties" not in node or node.get("additionalProperties") not in (None, False)
            ):
                return True
            return any(has_open_mapping(value) for value in node.values())
        return isinstance(node, list) and any(has_open_mapping(value) for value in node)

    # Extraction dictionaries have caller-defined keys. Do not close or discard
    # those keys merely to satisfy a provider's strict-object subset.
    if has_open_mapping(document):
        return {"type": "json_object"}

    def constrain(node):
        if isinstance(node, dict):
            node.pop("default", None)
            if node.get("type") == "object" and "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            for value in node.values():
                constrain(value)
        elif isinstance(node, list):
            for value in node:
                constrain(value)

    constrain(document)
    return {"type": "json_schema", "json_schema": {
        "name": schema.__name__, "strict": True, "schema": document,
    }}


def validate_response(message, schema):
    """Treat null optional collections as omitted, without relaxing required fields."""
    # Only a complete standalone JSON fence is formatting; never invent fields.
    if isinstance(message, str):
        fenced = re.fullmatch(r"\s*```(?:json)?\s*\n([\s\S]*?)\n```\s*", message, re.I)
        if fenced:
            message = fenced[1]
    value = _json(message)
    if isinstance(value, dict):
        for name, field in schema.model_fields.items():
            if name in value and value[name] is None and not field.is_required():
                default = field.get_default(call_default_factory=True)
                if isinstance(default, (list, dict)):
                    value.pop(name)
    # Keep JSON-mode validation and all semantic/citation/permission validators.
    return schema.model_validate_json(json.dumps(value, allow_nan=False))


def _invalid_metadata(raw):
    """Preserve repeated fields only for refusal and generated-cost signals.

    No output, capability hints or usage counts from this path can be accepted.
    Skip numeric conversion entirely, including oversized integers.
    """
    def discard(_):
        return None

    try:
        return json.loads(raw, object_pairs_hook=tuple,
                          parse_constant=discard, parse_float=discard, parse_int=discard)
    except (ValueError, RecursionError):
        return None


def _fields(value, *names):
    # Strict JSON objects are dicts. The read-only metadata pass uses tuples
    # of pairs to retain every occurrence without conflating them with arrays.
    if isinstance(value, dict):
        for name in names:
            if name in value:
                yield value[name]
    elif isinstance(value, tuple):
        for name, item in value:
            if name in names:
                yield item


def parse_envelope(raw, *, native=False):
    try:
        data = _json(raw)
    except ValueError:
        if explicit_refusal(_invalid_metadata(raw), native=native):
            raise ModelRefusal("Model declined to return a usable response") from None
        raise
    if not isinstance(data, dict) or (data.get("error") is not None and not explicit_refusal(data, native=native)):
        raise TypeError("Invalid model response envelope")
    return data


def _blocked(value):
    return isinstance(value, str) and value.strip().casefold() in {
        "content_filter", "content_policy_violation", "safety", "blocked", "refusal", "refused",
    }


def _possible_charge(value, depth=0):
    """Only explicit zero counters can rule out spend in a usage record."""
    if type(value) is int:
        return value != 0
    # Unknown structure or unexpectedly deep details cannot prove a refund.
    if depth >= 4 or not isinstance(value, (dict, tuple)):
        return True
    # The metadata recovery parser keeps repeated keys in an ordered tuple.
    items = value.items() if isinstance(value, dict) else value
    return any(_possible_charge(counter, depth + 1) for _, counter in items)


def _generated(value):
    for item in chain((value,), _fields(value, "error")):
        if any(code in ("tool_use_failed", "json_validate_failed") for code in _fields(item, "code")):
            return True
        if any(True for _ in _fields(item, "failed_generation", "generation", "output", "completion")):
            return True
        # A provider can return a failure status after processing input
        # or producing an answer. Even malformed counters can prevent a
        # refund. They cannot supply a reported cost or prove a capability.
        if any(isinstance(choices, list) and choices for choices in _fields(item, "choices")):
            return True
        if any(_fields(item, "response", "tool_calls", "function_call")):
            return True
        if any(any(_fields(message, "content", "tool_calls", "function_call", "thinking",
                            "reasoning", "reasoning_content")) for message in _fields(item, "message")):
            return True
        direct = _fields(item, "prompt_eval_count", "eval_count", "input_tokens", "output_tokens",
                         "prompt_tokens", "completion_tokens", "total_tokens")
        usage = _fields(item, "usage", "usageMetadata", "usage_metadata")
        if any(_possible_charge(value) for value in chain(direct, (entry for entry in usage if entry is not None))):
            return True
    return False


def rejection_diagnostic(raw, *, native=False):
    """Separate endpoint diagnostics from arbitrary generated text in an error.

    Only use complete, bounded error metadata. The returned text is transient
    and must never be emitted to a log, event or another model.
    """
    if len(raw) > MAX_REJECTION_BYTES:
        raise ModelUnclearRejection("Provider rejection exceeds inspection limit")
    if not raw:
        return "", False, False

    try:
        value = _json(raw)
    except (ValueError, RecursionError):
        markers = _invalid_metadata(raw)
        if explicit_refusal(markers, native=native):
            return "", False, True
        if _generated(markers):
            return "", True, False
        # Several compatible endpoints use plain text for unsupported parameters.
        text = raw.decode("utf-8", errors="replace").strip()
        return (text if len(text) <= 512 and not any(c in text for c in "{}[]\n") else ""), False, False
    if not isinstance(value, dict):
        return "", False, False
    error = value.get("error", value)
    if explicit_refusal(value, native=native):
        return "", False, True
    if isinstance(error, dict) and error.get("code") in ("tool_use_failed", "json_validate_failed"):
        return error["code"], True, False
    if _generated(value):
        return "", True, False
    if not isinstance(error, dict):
        return "", False, False
    fields = (error.get(k) for k in ("code", "type", "param", "message"))
    return " ".join(value for value in fields if isinstance(value, str) and len(value) <= 512), False, False


def _declined(item):
    return any(_fields(item, "refusal")) or any(
        _blocked(token) for token in _fields(item, "status", "code", "type", "reason", "finish_reason", "done_reason")
    )


def explicit_refusal(data, *, native):
    """Check both endpoint and gateway metadata, never parse the generated text."""
    for envelope in chain((data,), _fields(data, "error")):
        choices = (item for group in _fields(envelope, "choices") if isinstance(group, list) for item in group)
        # Check the configured shape first. A valid response in that shape
        # cannot override a refusal attached by a proxy in the other shape.
        candidates = chain((envelope,), choices) if native else chain(choices, (envelope,))
        for candidate in candidates:
            if _declined(candidate):
                return True
            for message in _fields(candidate, "message"):
                if _declined(message):
                    return True
                for content in _fields(message, "content"):
                    if isinstance(content, list) and any(_declined(part) for part in content):
                        return True
    return False


def completion_text(data, *, native):
    """Return a single terminal answer, never a tool request or a streamed fragment."""
    if explicit_refusal(data, native=native):
        raise ModelRefusal("Model declined to return a usable response")
    if data.get("status") not in (None, "completed", "success", "ok"):
        raise ValueError("Unfinished model envelope")
    if native:
        if data.get("done", True) is not True:
            raise ValueError("Incomplete native response")
        choice, stop = data, data.get("done_reason")
    else:
        choices = data.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise TypeError("Expected one model choice")
        choice, stop = choices[0], choices[0].get("finish_reason")
    message = choice.get("message")
    if stop == "length":
        # The transport may retry within the existing output ceiling.
        return None
    if (stop not in (None, "stop", "end_turn", "eos_token") or not isinstance(message, dict)
            or message.get("role", "assistant") != "assistant"
            or message.get("status") not in (None, "completed")
            or message.get("tool_calls") or message.get("function_call")
            or not isinstance(message.get("content"), str)):
        raise ValueError("Expected a completed textual response")
    return message["content"]


def record_usage(data, totals, *, native, estimated_input, estimated_output, require_nonzero=False):
    """Account each dimension separately. Unknown values retain their reservation."""
    usage = data if native else data.get("usage", {})
    if not isinstance(usage, dict):
        raise ModelError("Invalid model usage metadata")
    input_key, output_key = (("prompt_eval_count", "eval_count") if native
                             else ("prompt_tokens", "completion_tokens"))
    prompt = usage.get(input_key, estimated_input)
    output = usage.get(output_key, estimated_output)
    # Bound untrusted integers before SQL settlement. Even 100k UTF-8 characters,
    # the wire schema and a thumbnail fit comfortably within this guard.
    if any(type(value) is not int or not 0 <= value <= 1_000_000 for value in (prompt, output)):
        raise ModelError("Invalid model usage metadata")
    if not native and "total_tokens" in usage:
        total = usage["total_tokens"]
        known = usage.get(input_key, 0) + usage.get(output_key, 0)
        if (type(total) is not int or not known <= total <= 2_000_000
                or input_key in usage and output_key in usage and total != known):
            raise ModelError("Inconsistent model usage total")
        # In a partial receipt a total can raise but never erase the missing
        # dimension's estimate. No inferred dimension is called reported.
        if input_key in usage:
            output = max(output, total - prompt)
        else:
            prompt = max(prompt, total - output)
    subsets = {}
    for key, field, limit in (("completion_tokens_details", "reasoning_tokens", output),
                              ("prompt_tokens_details", "cached_tokens", prompt)):
        detail = usage.get(key)
        if detail is not None and not isinstance(detail, dict):
            raise ModelError("Invalid model usage detail")
        value = (detail or {}).get(field)
        if value is not None:
            if type(value) is not int or not 0 <= value <= limit:
                raise ModelError("Invalid model usage subset")
            subsets[field] = value
    if require_nonzero:
        # Both the prompt and requested answer contain text. A zero
        # dimension is unconfirmed usage, never credit for further calls.
        usage = {k: v for k, v in usage.items() if k not in (input_key, output_key) or v}
        prompt, output = prompt or estimated_input, output or estimated_output
    # Validate the entire receipt before modifying even one aggregate.
    totals["reported_input" if input_key in usage else "estimated_input"] += prompt
    totals["reported_output" if output_key in usage else "estimated_output"] += output
    for field, value in subsets.items():
        totals[field] += value
    return prompt, output
