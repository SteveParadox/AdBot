"""Check references across separately scoped records without lending support."""

from __future__ import annotations

from collections import defaultdict
import re

from .evidence import identity
from .language import literal_offsets
from .predicates import finite, negative


def _index(text: str) -> str:
    # Short identifiers need their case. In particular a letter used
    # as an article in another sentence need not be an item reference.
    return text if len(text) == 1 else text.casefold()


def _words(text: str):
    return re.finditer(r"\w+|[^\s]", text)


def _subject(text: str, source: str):
    # The heading names the source and does not itself name another item.
    # An exact mention in a second sentence still matters.
    text = identity(text)
    if text.startswith(source + " "):
        return text[len(source) :]
    if text.endswith(" " + source):
        return text[: -len(source)]
    return "" if text == source else text


class Mentions:
    """Local to a read and rebuilt on recovery.

    Index each incoming name and passage once. Match by the rarest token
    in a new name when looking backwards. A reference can invalidate a
    previous finding, even when the other record was never a usable lead.
    References cannot qualify subjects or grant access to a URL.
    """

    def __init__(self):
        self.seen = set()
        self.names = set()
        self.first = defaultdict(set)
        self.documents = {}
        self.words = defaultdict(list)
        self.disputed = defaultdict(set)

        self.proper = {}

    def _check(self, target, content, step):
        query = _index(target)
        visible = content if len(query) == 1 else content.casefold()
        for start, end in literal_offsets(visible, query):
            # Another complete proper name can contain the target.
            # Only an exact, longer name on this very page can resolve
            # a prefix. Never mask the start of a predicate, quantity,
            # joined name or clause, nor use a name seen on a later read.
            if len(visible) == len(content) and content[start:end] == target:
                tail = content[start : start + 241]
                candidates = self.proper.get(step, {}).get(target.split()[0], ())
                if any(
                    len(other) > len(target)
                    and tail.startswith(other)
                    and (len(other) == len(tail) or not tail[len(other)].isalnum())
                    for other in candidates
                ):
                    continue
            self.disputed[target].add(step)
            return

    def _titles(self, sheet):
        by_first = defaultdict(set)
        for row in getattr(sheet, "read", {}).get("rows", ()):
            full = identity(row["name"])
            words = full.split()
            if (
                2 <= len(words) <= 6
                and all(w.istitle() or w.isupper() for w in words)
                and all(
                    w.isalpha()
                    and not finite(w.casefold())
                    and not negative(w.casefold())
                    and w.casefold() not in {"and", "or", "but"}
                    for w in words[1:]
                )
            ):
                by_first[words[0]].add(full)
        return by_first

    def add(self, name, sheet, row):
        ref = (sheet.step, row["binding"])
        if ref in self.seen:
            return
        self.seen.add(ref)
        if sheet.step not in self.proper:
            self.proper[sheet.step] = self._titles(sheet)
        if name not in self.names:
            parts = list(_words(name))
            if not parts:
                self.disputed[name].add(sheet.step)
                return
            words = {w[0].casefold() for w in parts}
            rare = min(words, key=lambda w: len(self.words.get(w, ())))
            for other in self.words.get(rare, ()):
                content = self.documents[other]
                self._check(name, content, other[0])
            self.names.add(name)
            self.first[parts[0][0].casefold()].add(name)

        content = _subject(row["quote"], name)
        if not content:
            return
        self.documents[ref] = content
        keys = {x[0].casefold() for x in _words(content)}
        for token in keys:
            self.words[token].append(ref)
            for target in self.first.get(token, ()):
                if target != name:
                    self._check(target, content, sheet.step)
