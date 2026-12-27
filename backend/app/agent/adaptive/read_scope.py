"""Negative capability checks independent of whether an entity would qualify.

An adaptive inventory authorizes a read of the selected target. Relative
eligibility clauses restrict rows. A separate instruction limiting what the
agent may use needs clarification before the first read. No language finding
is a positive grant. The destination and browser policy remain mandatory.
"""

from .language import (
    AUXILIARY,
    DETERMINER,
    RELATIVE,
    tags,
    tokenize,
    possible_prohibition,
)


def _parts(words):
    """Keep nested directives, mask quoted literals, never reassign a quoted instruction."""
    result = []
    quote = None
    for word in words:
        v = word.value
        if quote:
            if v == quote:
                quote = None
        elif v in {'"', "'", "“", "‘"} and not (
            v == "'" and result and word.start == result[-1].end and result[-1].value.endswith("s")
        ):
            quote = {"“": "”", "‘": "’"}.get(v, v)
        elif v in {"[", "]", "(", ")", ".", "!", "?", ";", "\n", ":", "—"}:
            if result:
                yield result
                result = []
        else:
            result.append(word)
    if result:
        yield result


def _uncertain(words):
    if possible_prohibition(words):
        return True
    values = [w.value for w in words]
    if values[0] in {"only", "no", "never", "not", "without", "except"}:
        return True
    # A reference to a restricted part of the reading environment is not
    # a display column. Without a separate grant we cannot interpret a
    # deictic restriction as permission to follow observed links.
    locations = {
        "page",
        "pages",
        "document",
        "documents",
        "source",
        "sources",
        "link",
        "links",
        "text",
        "tab",
        "tabs",
        "site",
        "sites",
        "website",
        "websites",
        "domain",
        "domains",
        "url",
        "urls",
    }
    if "here" in values or "elsewhere" in values:
        return True
    for i, word in enumerate(values):
        if word in locations and (
            set(values[max(0, i - 3) : i])
            & {
                "this",
                "other",
                "these",
                "current",
                "first",
                "additional",
                "further",
                "external",
                "another",
                "outside",
                "single",
            }
            or set(values) & {"solely", "only", "alone", "exclusively"}
        ):
            return True
    if len(words) > 1 and values[1].endswith("ing") and "VB" in tags(values[0]):
        # An imperative with a gerund complement can itself limit how we act.
        # A gerund modifying the requested head noun stays inside the noun phrase.
        if len(values) > 2 and values[2] in DETERMINER | {"my", "our", "any", "your"}:
            return True
    for i, v in enumerate(values):
        head = values[:i]
        if v == "only" and (i == len(words) - 1 or i + 1 < len(words) and "VB" in tags(values[i + 1])):
            return True
        if v in {"without", "no"}:
            j = i + 1
            while j < len(words) and values[j] in DETERMINER | {"any", "further", "even", "ever", "additional"}:
                j += 1
            if j < len(words) and values[j].endswith("ing"):
                return True
        if v in {"not", "never"} or v.endswith("n't"):
            relative = max((j + 1 for j, part in enumerate(head) if part in RELATIVE), default=0)
            if set(head[relative:]) & {"i", "we", "my", "our", "you", "your"}:
                return True
            if (i and values[i - 1] in AUXILIARY or v.endswith("n't")) and not relative:
                return True
    return False


def restriction(documents):
    for index, document in enumerate(documents):
        for words in _parts(tokenize(document)):
            if _uncertain(words):
                subject = "instruction" if not index else f"criterion {index}"
                return {
                    "detail": f"Does the {subject} allow the agent to read the selected website and save task evidence? "
                    "State any exclusions as conditions on the requested items.",
                    "quote": document[words[0].start : words[-1].end][:200],
                    "category": "clarify",
                }
    return None
