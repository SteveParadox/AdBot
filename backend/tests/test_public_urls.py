"""Only invented markers on reserved test domains. No network traffic."""
import pytest

from app.public_urls import redact_text, redact_url, sensitive_url


@pytest.mark.parametrize("path", [
    "?access_token=value", "#sessionId=value", "#/route?auth=value",
    "?signature=value", "?a=b&signature=value", "?X-Amz-Signature=value",
    "?api%5Fkey=value", "?a=b;passcode=value", "#token=value",
])
def test_durable_and_display_urls_do_not_keep_access_parameters(path):
    target = "https://example.invalid/catalog" + path
    assert sensitive_url(target)
    assert redact_url(target) == "[redacted]"
    assert redact_text("See " + target) == "See [redacted]"


def test_url_projection_preserves_ordinary_navigation_and_distinct_public_queries():
    for path in ("?page=2", "#reviews", "?keynote=talk", "?status=granted", "?q=signatures"):
        url = "https://example.invalid/" + path
        assert not sensitive_url(url)
        assert redact_text(url) == redact_url(url) == url
    for value in ("about:blank", "about:srcdoc"):
        assert not sensitive_url(value)


def test_incomplete_or_redacted_urls_cannot_be_restored():
    for value in (None, "", "[redacted]", "https://", "not a url", "https://user@example.invalid"):
        assert sensitive_url(value)
