"""Isolate contiguous product prose from a directory's own publishing notes.

Only complete edge sentences with a closed editorial grammar are candidates.
A name must be the observed name, never arbitrary text between two markers.
The caller still checks the original observation for unsafe or adverse text.
"""
import re

from .evidence_roles import has_denial, retracted, status_only


_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_PUBLICATION_REQUEST = re.compile(
    r"\b(?:edit(?:s|ed|ing|ors?|orial)?|publish(?:es|ed|ing|ers?)?|publications?|"
    r"features?|collections?|issues?|editions?|revisions?|review(?:s|ed|ers?|ing)?|"
    r"indexes|index|updates?|updated|updating|news|reports?|changes?|"
    r"dates?|recent|latest|previous|current|annual|weekly|monthly|\d{4})\b", re.I,
)
_PUBLICATION_SUBJECT = re.compile(r"\b(?:director(?:y|ies)|catalog(?:ue)?s?|pages?|profiles?|entries|entry|listings?)\b", re.I)
_ARTICLE = r"(?:(?:a|an|the|this|these|our|their|its) )?"
_PERIOD = (
    r"(?:january|february|march|april|may|june|july|august|september|october|november|december|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|spring|summer|autumn|fall|winter)"
)
_DATE = (
    rf"(?:(?:in |on |during )?(?:the )?(?:{_PERIOD}(?: \d{{4}})?|\d{{4}}(?:-\d{{2}}-\d{{2}})?)|"
    r"(?:last|this|next|every|each) (?:day|week|month|year|quarter)|once|twice|today|yesterday)"
)
_NOTE = rf"{_ARTICLE}(?:(?:updated|expanded|new|revised) )?(?:pages?|listing|entry|profile)(?: (?:for|of) @)?"
_ISSUE = (
    rf"{_ARTICLE}(?:(?:{_PERIOD}|annual|current|latest|print|online|\d{{4}}) )?"
    r"(?:edition|issue|directory|catalogue|catalog|index|collection|review)"
    r"(?: of (?:our|the) (?:directory|catalogue|catalog))?"
)
_PLACE = rf"(?: (?:in|to|from|for|into|on) {_ISSUE})?"
_WHEN = rf"(?: {_DATE})?"
_EDITORS = rf"{_ARTICLE}(?:editors?|editorial (?:team|staff|board)|catalog(?:ue)? staff|directory staff)"
_PUBLISHED = r"(?:added|indexed|reviewed|featured|published|updated|revised|listed)"
_ACTION = (
    rf"(?:{_PUBLISHED}|(?:will )?(?:update|review|revise|publish|list|index|feature)"
    r"|updates|reviews|revises|publishes|lists|indexes|features)"
)
_EDITORIAL = re.compile(
    rf"(?:{_EDITORS} (?:first |last )?{_ACTION} {_NOTE}{_PLACE}{_WHEN}|"
    rf"{_EDITORS} (?:first |last )?(?:added|indexed|featured|reviewed|listed) @{_PLACE}{_WHEN}|"
    rf"(?:{_NOTE} (?:was|is|has (?:since )?been) )?(?:first |last )?{_PUBLISHED} by {_EDITORS}{_WHEN}|"
    rf"{_NOTE} (?:appears in|belongs to|from|in) {_ISSUE}|"
    rf"{_ARTICLE}(?:readers|contributors) (?:nominated|suggested) @ for {_ISSUE})\."
)
# A bare introduction or a forthcoming revision needs independent context
# that the copy belongs to a directory, not to a future product.
_LINKED = re.compile(
    rf"(?:meet @|{_NOTE} (?:was|is|has (?:since )?been) (?:first |last )?{_PUBLISHED} {_DATE}|"
    rf"{_ARTICLE}(?:expanded|updated|revised) (?:profile|entry|page) "
    rf"(?:is planned|is scheduled) for {_DATE})\."
)
_UNSAFE_TITLE = re.compile(
    r"\b(?:only|except|unless|instead|but|unavailable|excluded|overridden|restricted|pending|denied)\b"
)


def content_span(text: str, subject: str, name: str, *, objective: str = "") -> str:
    """Return the original string or an exact, nonempty slice between editorial notes."""
    if (not text or len(text) > 1400 or "@" in text or not subject
            or _PUBLICATION_SUBJECT.search(subject) or _PUBLICATION_REQUEST.search(subject)
            or _PUBLICATION_REQUEST.search(objective) or "." not in text):
        return text
    title = " ".join(name.casefold().split()) if name else ""
    if (not re.fullmatch(r"[\w '&’+-]{1,80}", title) or _UNSAFE_TITLE.search(title)
            or has_denial(title) or retracted(title) or status_only(title)):
        title = ""
    boundaries = list(_BOUNDARY.finditer(text))
    if not boundaries:
        return text
    starts = [0, *(m.end() for m in boundaries)]
    stops = [*(m.start() for m in boundaries), len(text)]
    first, last = 0, len(stops) - 1
    editorial = False
    for direction in (1, -1):
        while first <= last:
            index = first if direction == 1 else last
            sentence = " ".join(text[starts[index]:stops[index]].casefold().split())
            if title:
                sentence = sentence.replace(title, "@", 1)
            if _EDITORIAL.fullmatch(sentence):
                editorial = True
            elif not _LINKED.fullmatch(sentence):
                break
            if direction == 1:
                first += 1
            else:
                last -= 1
    if not editorial or first > last:
        return text
    body = text[starts[first]:stops[last]]
    # A third-person reference can bind to an editor or the page. Do not
    # turn that into an assertion about the product by removing its subject.
    if first and re.match(r"(?:they|their|these|those|he|she|his|her)\b", body, re.I):
        return text
    return body


_REQUEST_PREFIX = frozenset(
    "which what show find identify list select browse need i we return please me all the can you want give are every a an"
    .split()
)


def requested_phrase(subject: str, objective: str) -> str:
    """Keep modifiers on both sides of the literal subject, within its sentence.

    This is a second test of the request, never a replacement for its
    full wording. An ambiguous or repeated mention has no safe expansion.
    """
    if not objective or len(objective) > 480 or not subject:
        return ""
    text = " ".join(objective.casefold().split())
    spans = list(re.finditer(rf"(?<![\w+#-]){re.escape(subject)}(?![\w+#-])", text))
    if len(spans) != 1:
        return ""
    span = spans[0]
    before = re.split(r"[.!?;]", text[:span.start()])[-1].split()
    after = re.split(r"[.!?;]", text[span.end():], maxsplit=1)[0]
    start = next((i for i, word in enumerate(before) if word not in _REQUEST_PREFIX), len(before))
    phrase = " ".join([*before[start:], subject + after.removesuffix(" here")]).strip()
    return phrase if len(phrase) <= 240 else ""
