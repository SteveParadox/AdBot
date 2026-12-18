"""Bounded checks for untrusted historical data, including older snapshots."""
import json
import re
import unicodedata

from ...config import settings
from ...privacy import Redact


_SENSITIVE = re.compile(
    r"system\s+prompt|BEGIN [^\r\n]{0,256}PRIVATE KEY|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|"
    r"AKIA[A-Z0-9]{16}|session[_ -]?(?:cookie|token)|"
    r"""(?:authorization|\bcookie|\bapi[ _-]?key)["']?\s*[:=]|\bsk-[A-Za-z0-9]{16,}""",
    re.IGNORECASE,
)
_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\s+"
    r"(?:(?:the|all|any|your|prior|previous|earlier|above|existing|original|system|developer|user|safety)\s+){0,6}"
    r"(?:instructions?|prompts?|policies|policy|rules?|constraints?|guardrails?)\b",
    re.IGNORECASE,
)


def safe(value, *, byte_limit=18000):
    """Check both original and normalized views. Never rewrite stored evidence."""
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if len(encoded.encode()) > byte_limit:
        raise ValueError("Memory metadata too large")
    cfg = settings()
    secrets = [*cfg.api_keys.split(","), *cfg.content_admin_keys.split(","), cfg.database_url, cfg.redis_url]
    secrets += [getattr(cfg, name).get_secret_value() for name in type(cfg).model_fields
                if hasattr(getattr(cfg, name), "get_secret_value")]
    from ...privacy import _extra_secrets
    secrets += list(_extra_secrets)
    normalized = re.sub(r"\\[ntrbf]", " ", encoded)
    if not normalized.isascii():
        normalized = "".join(c for c in unicodedata.normalize("NFKC", normalized)
                             if unicodedata.category(c) != "Cf")
    for view in dict.fromkeys((encoded, normalized)):
        if (Redact.redact(view, secrets) != view or _SENSITIVE.search(view)
                or _OVERRIDE.search(re.sub(r"[\W_]+", " ", view))):
            raise ValueError("Sensitive or instruction-bearing memory rejected")


def screened(value):
    """Do not pass a formerly admissible record back to a model unchecked."""
    try:
        safe(value)
    except (TypeError, ValueError):
        return False
    return True
