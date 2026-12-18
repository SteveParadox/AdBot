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


def private_text(text):
    if not any(c in text for c in (":", "=", "%", "&", "@")) and "bearer" not in text.lower() and text.isascii():
        return False
    decoded = unicodedata.normalize("NFKC", unquote(html.unescape(text)))
    return (redact_text(decoded) != decoded or bool(_AUTHORITY.search(decoded))
            or any(credential_name(name) for name in _PARAMETER.findall(decoded)))


def private_fields(value):
    """Check bounded JSON, including metadata, lists and unnormalized originals."""
    if isinstance(value, str):
        return private_text(value)
    if isinstance(value, dict):
        return any(key == "_private_control" or credential_name(key) or private_text(key)
                   or private_fields(child) for key, child in value.items())
    return isinstance(value, list) and any(private_fields(item) for item in value)


def require_public(source, fields):
    if sensitive_url(source) or private_fields(fields):
        raise PrivateObservation()


def public_evidence(text):
    """Keep original substrings available for exact quotes, withholding private lines."""
    clean = redact_text(text)
    if private_text(clean):
        # A line boundary could separate a credential name from its value.
        # Removing only one side would still send the value to the model.
        if re.search(r"[:=]\s*[\r\n]|[\r\n]\s*[:=]", clean):
            raise PrivateObservation()
        clean = "\n".join("[redacted]" if private_text(line) else line for line in clean.splitlines())
        if private_text(clean):
            raise PrivateObservation()
    if clean != text and not clean.replace("[redacted]", "").strip():
        raise PrivateObservation()
    return clean
