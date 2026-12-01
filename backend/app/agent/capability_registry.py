"""Process-local bounded capability observations, not vendor guarantees."""
from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from time import monotonic
import re


@dataclass(frozen=True)
class CapabilityFact:
    state: str
    provenance: str
    expires_at: float


class CapabilityRegistry:
    def __init__(self, maximum=2048, *, clock=monotonic):
        if type(maximum) is not int or not 1 <= maximum <= 10000:
            raise ValueError("Invalid capability cache size")
        self.maximum = maximum
        self.clock = clock
        self._entries = OrderedDict()
        self._lock = RLock()

    def observe(self, scope, feature, *, supported):
        if feature not in {"json_schema", "json_mode", "reasoning_parameter"} or type(supported) is not bool:
            raise ValueError("Invalid capability observation")
        # Positive evidence means one validated response, not strict decoding.
        ttl = 900 if supported else 300
        key = (scope, feature)
        with self._lock:
            self._entries[key] = CapabilityFact(
                "supported" if supported else "unsupported",
                "validated_response" if supported else "explicit_request_rejection", self.clock() + ttl)
            self._entries.move_to_end(key)
            while len(self._entries) > self.maximum:
                self._entries.popitem(last=False)

    def get(self, scope, feature):
        key = (scope, feature)
        with self._lock:
            fact = self._entries.get(key)
            if fact is None or fact.expires_at <= self.clock():
                self._entries.pop(key, None)
                return CapabilityFact("unknown", "unknown", 0)
            self._entries.move_to_end(key)
            return fact


def rejected_feature(status, diagnostic, body):
    """Do not conflate malformed output, throttling or generic 400s with lack of support."""
    if status not in (400, 422) or not re.search(
        r"unsupported|not supported|does not support|unrecognized|unknown parameter|not allowed",
        diagnostic, re.I,
    ):
        return None
    if re.search(r"response_format|json.schema|structured output|json.object", diagnostic, re.I):
        return {"json_schema": "json_schema", "json_object": "json_mode"}.get(
            body.get("response_format", {}).get("type"))
    if re.search(r"reasoning.effort|reasoning parameter", diagnostic, re.I) and (
        "reasoning" in body or "reasoning_effort" in body
    ):
        return "reasoning_parameter"
    return None


registry = CapabilityRegistry()
