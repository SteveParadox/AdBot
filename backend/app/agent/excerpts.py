"""Bounded exact quote selection over observations, preserving local context."""
import re

from ..document_status import usable_document
from ..research.integrity import qualifiers
from .research import field_excerpt, rendered_context, terms

_END = re.compile(r"""(?<=[.!?])["'’”)]*\s+|\r?\n[ \t]*\r?\n""")
_LINE = re.compile(r"\r?\n")
_MAX = 4000  # Decision.source_quote


def _statement(value, hit):
    """Keep the statement around the hit, or refuse if it cannot fit intact.

    A requested substring can reverse the meaning of a longer observation.
    Include conditions, denials, units and surrounding punctuation in the
    actual citation. Unqualified single-line headings are separate in DOM
    text. Treat a line break within a qualified sentence as whitespace.
    """
    start, end = hit.span()
    left, right = max(0, start - _MAX - 1), min(len(value), end + _MAX + 1)
    for boundary in _END.finditer(value, left, start):
        left = boundary.end()
    after = _END.search(value, end, right)
    if after:
        right = after.end()
    for line in _LINE.finditer(value, left, start):
        preceding = value[left:line.start()].strip()
        if qualifiers(preceding) or preceding.endswith((",", ":", "-")) or re.search(
            r"\b(?:denied|rejects?|refuted|contradicted|except|whether|unless|disputed|debunked)$", preceding, re.I
        ):
            break
        left = line.end()
    following = value[end:right]
    line = _LINE.search(following)
    if line and not qualifiers(following) and not following.lstrip().startswith((",", ":", "-")):
        right = end + line.start()
    quote = value[left:right].strip()
    if len(quote) <= _MAX:
        return quote
    return None


class Selection:
    """A single EXTRACT request can cite at most eight separate passages."""

    def __init__(self, decision):
        text = decision.text.strip()
        self.requested = (decision.source_quote or text).strip()
        if not self.requested:
            raise ValueError("Provide source text for the evidence")
        parts = [part.strip() for part in re.split(
            r"\s*(?:\.{3}|\u2026|\n\s*\n)\s*|(?<=[.!?])\s+(?!\.{3}|\u2026)", self.requested,
        ) if part.strip()] if decision.source_quote else []
        self.oversized = len(parts) > 8
        self.parts = parts if 2 <= len(parts) <= 8 else []
        self.patterns = {part: re.compile(r"\s+".join(map(re.escape, part.split())), re.IGNORECASE)
                         for part in [self.requested, *self.parts]}
        self.query = {word[:6] for word in terms(text) if len(word) > 2} if not decision.source_quote else set()
        self.best = (0.0, None)
        self.found = {}
        self.context = {}

    def _match(self, source, identifier, quote):
        """Attach only a whole, unambiguous rendered field from the matching step.

        Browser innerText separates cells with tabs. The observer folds
        that whitespace and records the individual cells. Never recover
        context by searching a different observation of the same URL.
        """
        url = source["url"]
        literal = " ".join(quote.split())
        rows = [row for row in source.get("research_chunks", ())
                if row["quote"] == literal and field_excerpt(row)]
        if not rows:
            return url, identifier, quote
        key = (url, identifier, literal)
        self.context[key] = rendered_context(rows[0], source.get("title", "")) if len(rows) == 1 else None
        return key

    def metadata(self, match):
        if (context := self.context.get(match, {})) is None:
            raise ValueError("Source field is ambiguous across observed records")
        return context

    def add(self, source, identifier):
        url = source.get("url", "")
        if not url.startswith(("http://", "https://")) or not usable_document(source.get("http_status")):
            return
        candidates = [source.get("text"), source.get("quote")]
        candidates.extend(chunk["quote"] for chunk in source.get("research_chunks", []))
        candidates.append(source.get("viewport_text"))
        for value in filter(None, candidates):
            for part, pattern in self.patterns.items():
                if part not in self.found and (hit := pattern.search(value)):
                    quote = _statement(value, hit)
                    if quote:
                        self.found[part] = self._match(source, identifier, quote)
            if len(self.query) < 2:
                continue
            for passage in re.split(r"(?<=[.!?])\s+|(?:\r?\n){2,}", value):
                excerpt = passage.strip()
                if not 0 < len(excerpt) <= 700:
                    continue
                overlap = self.query & {word[:6] for word in terms(excerpt)}
                score = len(overlap) / len(self.query)
                if len(overlap) >= 2 and score >= .4 and score > self.best[0]:
                    self.best = score, (url, identifier, excerpt)

    def resolved(self):
        if self.requested in self.found:
            return [self.found[self.requested]]
        if self.parts and all(part in self.found for part in self.parts):
            return [self.found[part] for part in self.parts]
        return []

    def finish(self):
        if matches := self.resolved():
            return matches
        if self.best[1]:
            return [self.best[1]]
        if self.oversized:
            raise ValueError("Extract at most eight source passages at a time")
        raise ValueError("Source text was not found in this task's authorized observations; cite exact passages separately")
