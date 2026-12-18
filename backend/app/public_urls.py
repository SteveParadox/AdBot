"""Projection rules for URLs at public observation and persistence boundaries.

Never use a sanitized URL to authorize or send a request. Reject the original
for durable use, or replace the entire URL in a display-only projection.
"""
import re
from urllib.parse import unquote, urlsplit


# Keep this expression compatible with both Python and the DOM capture code.
CREDENTIAL_PATTERN = (
    r"(?:^|[-_.])(?:api[-_]?key|(?:access|refresh|auth|id)?[-_]?token|pass[-_]?(?:word|wd|code)|secret|"
    r"otp|pin|one[-_]?time[-_]?code|"
    r"session(?:[-_]?id)?|sid|sig(?:nature)?|credential|authorization|auth|csrf|xsrf|private[-_]?key)$"
)
_CREDENTIAL = re.compile(CREDENTIAL_PATTERN, re.I)


def credential_name(name: str) -> bool:
    """Use the same parameter restrictions in structured and URL observations."""
    return bool(_CREDENTIAL.search(name.strip()))


def sensitive_url(url: str) -> bool:
    """Flag credential-bearing destinations before admission to public history."""
    if not isinstance(url, str) or not url or "[redacted]" in url or any(c in url for c in "\r\n\t"):
        return True
    try:
        page = urlsplit(url)
        if page.scheme not in {"https", "http"}:
            return url not in {"about:blank", "about:srcdoc"}
        if page.username is not None or page.password is not None:
            return True
        if not page.hostname or page.port == 0:
            return True
        # Check fragment parameters too, including client-side routing and
        # percent-encoded names. Never serialize values for these destinations.
        for component in (page.query, page.fragment):
            if not component:
                continue
            for name in re.findall(r"(?:^|[?&;#])([^?&;#=]+)=", unquote(component)):
                if credential_name(name):
                    return True
        return False
    except ValueError:
        return True


def redact_url(url: str) -> str:
    return "[redacted]" if sensitive_url(url) else url


def redact_text(text):
    if "://" in text:
        text = re.sub(r"""(?i)https?://[^\s"'<>]+""", lambda match: redact_url(match[0]), text)
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~-]{12,}", r"\1[redacted]", text)
    text = re.sub(r"(?i)(\bauthorization\s*[:=]\s*)(?:(?:basic|bearer|token)\s+)?[^\s,;]+",
                  r"\1[redacted]", text)
    return re.sub(r"(?i)((?:(?:api|private)[_-]?key|pass[_-]?(?:word|wd|code)|token|secret|session(?:[_-]?id)?|"
                  r"\b(?:otp|pin|one[-_ ]?time[-_ ]?code)|"
                  r"signature|credential)\s*[:=]\s*)[^\s,;]+", r"\1[redacted]", text)
