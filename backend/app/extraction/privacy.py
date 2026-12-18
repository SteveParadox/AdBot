"""Fail closed on private fields before enrichment and again before storage."""

import html
import re
import unicodedata
from urllib.parse import unquote

from ..public_urls import credential_name, redact_text, sensitive_url


class PrivateObservation(ValueError):
    def __init__(self):
        super().__init__("Extraction omitted a private observation")


# Include relative links, fragment parameters and quoted object keys. Do not
# submit a scrubbed URL as a substitute for a real observation or destination.
_PARAMETER = re.compile(r"""(?:^|[?&;#\s"'{}])([\w.-]+)["']?\s*[:=]""")
_AUTHORITY = re.compile(r"""(?<!:)//[^\s/"'?#]*@""")
# Plain fields and dates need no decoding. Keep all assignment markers,
# escape sequences, user information and bearer prefixes on the full path.
_POSSIBLE = re.compile(r"[@=%&]|[^\d]:|bearer\s", re.I | re.ASCII)


def private_text(text):
    offset = text.index(":") + 1 if text.startswith(("http://", "https://")) else 0
    if text.isascii() and not _POSSIBLE.search(text, offset):
        return False
    decoded = unicodedata.normalize("NFKC", unquote(html.unescape(text)))
    return (redact_text(decoded) != decoded or bool(_AUTHORITY.search(decoded))
            or any(credential_name(name) for name in _PARAMETER.findall(decoded)))


def private_fields(value):
    """Check bounded JSON, including metadata, lists and unnormalized originals."""
    if isinstance(value, str):
        return private_text(value)
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str) or key == "_private_control" or credential_name(key):
                return True
            if (not key.isidentifier() and private_text(key)) or private_fields(child):
                return True
        return False
    return isinstance(value, list) and any(private_fields(item) for item in value)


def require_public(source, fields):
    if sensitive_url(source) or private_fields(fields):
        raise PrivateObservation()


def public_evidence(text):
    """Keep exact public substrings. A following line could continue a private value."""
    if not private_text(text):
        return text
    offset = 0
    for line in text.splitlines(keepends=True):
        if private_text(line):
            # Locate the boundary before redaction can hide the assignment.
            # Without a trustworthy terminator the remaining text is unsafe.
            clean = redact_text(line)
            prefix = text[:offset] + ("[redacted]" if private_text(clean) else clean)
            if private_text(prefix) or not prefix.replace("[redacted]", "").strip():
                raise PrivateObservation()
            return prefix
        offset += len(line)
    # An assignment spanning multiple lines wasn't attributable to one line.
    raise PrivateObservation()
