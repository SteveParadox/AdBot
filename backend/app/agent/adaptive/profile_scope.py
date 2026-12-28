"""Which detached text can leave an independently bound profile intact?

This is a veto. No adjacent assertion, repeated name or lesser reference
can supply the field or the owner of the field. Retain the original DOM text.
"""

import unicodedata

from .annotations import Frame, ambiguity, argument, nominal_note, possible, valency
from .assertions import heading_scope, sentence_ends
from .language import tags, tokenize
from .predicates import forms


def echo(text, read):
    """A single exact restatement of an existing identity or beneficiary."""
    from .joins import _IDENTITY, _PROVENANCE

    rows = read.get("rows", ())
    if len(rows) != 1 or rows[0].get("role") != "profile":
        return False
    title = read.get("heading")
    if not title or title != rows[0].get("name"):
        return False
    words = tokenize(text)
    if words and words[-1].value == ".":
        words.pop()
    names = [w.raw for w in tokenize(title)]
    if (
        not names
        or [w.raw for w in words[-len(names) :]] != names
        or not all(n.isalpha() and n[0].isupper() for n in names)
    ):
        return False
    prefix = words[: -len(names)]
    if prefix and prefix[0].value in {"the", "this"}:
        prefix = prefix[1:]
    if len(prefix) >= 3 and prefix[0].value not in _PROVENANCE | _IDENTITY and "JJ" in tags(prefix[0].value):
        if ambiguity(prefix[0].value) & 2 or heading_scope(prefix[:1]):
            return False
        prefix = prefix[1:]
    if len(prefix) not in (2, 3):
        return False
    relation = [w.value for w in prefix[1:]]
    if prefix[0].value in _IDENTITY:
        return relation in (["is"], ["should", "be"])
    return prefix[0].value in _PROVENANCE and relation == ["is", "for"]


def descriptive(word, *, exact=False):
    """Check the argument type of a source mention, not the truth of its contents."""
    frame = valency(word)
    if not frame & Frame.TRANSITIVE or frame & (Frame.OPPOSITION | Frame.ACTION | Frame.PROPOSITION):
        return False
    if exact and frame & Frame.STATIVE and not frame & (Frame.COGNITIVE | Frame.CHANGE | Frame.CONTACT):
        return True
    return bool(
        frame & Frame.DECLARATIVE
        and frame & Frame.CONTACT
        or frame & Frame.STATIVE
        and frame & Frame.COGNITIVE
        and frame & Frame.CHANGE
    )


def _unrelated(words, scales):
    from .quantities import bounds, interval, scalar_unit

    v = [w.value for w in words]
    if len(v) == 2 and v[1].isdecimal():
        return "P" in possible(v[0])
    if len(v) == 2 and all("N" in possible(x) and not set(possible(x)) & {"V", "A"} for x in v):
        return nominal_note(words) and not any(heading_scope([w]) for w in words)
    if len(v) not in (3, 4) or v[1] not in {":", "="}:
        return False
    frame = argument(v[0])
    if not frame & Frame.ATTRIBUTE or (frame & Frame.INFORMATION and not frame & Frame.OBJECT):
        return False
    if len(v) == 3 and v[-1].isalpha():
        return nominal_note(words[2:]) or words[2].raw.istitle()
    quantities = bounds(" ".join(w.raw for w in words[2:]))
    return bool(
        scales
        and v[2].isdecimal()
        and len(quantities) == 1
        and scalar_unit(quantities[0].unit)
        and interval(quantities[0])[0] not in scales
    )


def _attribution(words, owner):
    from .joins import _IDENTITY, _PROVENANCE, _PUNCTUATION

    v = [w.value for w in words]
    if not owner or len(v) <= len(owner) or v[-len(owner) :] != owner:
        return False
    v = v[: -len(owner)]
    if v and v[0] in {"the", "this", "these", "our"}:
        v = v[1:]
    if not v:
        return False
    roles = _IDENTITY | _PROVENANCE | {"data"}
    if len(v) >= 2 and v[0] not in roles and forms(v[1]) & roles:
        if ambiguity(v[0]) & 2 or not ({"JJ", "VBN"} & set(tags(v[0]))) or heading_scope(tokenize(v[0])):
            return False
        v = v[1:]
    leader, *connection = v
    if connection and connection[-1] in _PUNCTUATION:
        if forms(leader) & roles and connection[:-1] in ([], ["for"]):
            return True
    if not connection:
        return False
    if not forms(leader) & roles:
        return len(connection) == 1 and "N" in possible(leader) and descriptive(connection[0])
    if connection == ["for"]:
        return True
    if "RB" in tags(connection[0]) and not heading_scope(tokenize(connection[0])):
        connection = connection[1:]
    if len(connection) == 1:
        return descriptive(connection[0], exact=True)
    if len(connection) == 2 and connection[1] == "to":
        reading = valency(connection[0])
        return bool(reading & Frame.STATIVE and reading & Frame.PREPOSITIONAL and not reading & Frame.OPPOSITION)
    return bool(
        len(connection) == 6
        and connection[1] == "data"
        and connection[3] == "by"
        and connection[-1] == "for"
        and "VBN" in tags(connection[2])
        and not heading_scope(tokenize(" ".join(connection)))
        and valency(connection[0]) & Frame.TRANSITIVE
    )


def contested(text, read, scales):
    if echo(text, read):
        return False
    start = 0
    text = unicodedata.normalize("NFKC", text)
    owner = [w.value for w in tokenize(read.get("heading", ""))]
    for end in sentence_ends(text):
        words = tokenize(text[start:end])
        start = end
        if words and words[-1].value == ".":
            words.pop()
        if not words:
            continue
        if heading_scope(words):
            return True
        if not (_unrelated(words, scales) or _attribution(words, owner)):
            return True
    return start < len(text.rstrip())
