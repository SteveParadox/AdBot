"""Distinguish subordinate noun phrases from possible assertions.

A reading in the dictionary is never evidence for a class or property.
This module can only prevent a secondary list from being ignored during
a join. Positive findings still require a separately bound statement.
"""

from base64 import b64decode
from bisect import bisect_left
from enum import IntFlag
from functools import lru_cache
import json
from hashlib import sha256
from pathlib import Path

from .language import UNIVERSAL, tags
from .predicates import FUNCTION, PREPOSITION, finite, forms

_DIGEST = "9d71a0613c6a5fa723744de3540799764bbbcc5c32b180e72afb0c42503ad542"


@lru_cache(maxsize=1)
def _readings():
    """Verify the exact JSON file before loading the immutable sorted terms."""
    try:
        with Path(__file__).with_name("grammatical.json").open("rb") as stream:
            raw = stream.read(1024 * 1024)
        if sha256(raw).hexdigest() == _DIGEST:
            return tuple(json.loads(raw)["readings"])
    except OSError:
        pass
    return ()


@lru_cache(maxsize=1)
def _numbers():
    try:
        with Path(__file__).with_name("number.json").open("rb") as stream:
            raw = stream.read(96 * 1024)
        if sha256(raw).hexdigest() == "4b5f546b14f5ed88bdda6f8f032302b8fd5c460a94db7f4930e095701eedf370":
            table = json.loads(raw)
            if table["index"] == _DIGEST and len(table["numbers"]) == len(_readings()):
                return table["numbers"]
    except OSError:
        pass
    return ""


@lru_cache(maxsize=1)
def _ambiguities():
    try:
        with Path(__file__).with_name("ambiguity.json").open("rb") as stream:
            raw = stream.read(96 * 1024)
        if sha256(raw).hexdigest() == "c8cfb72a50872a3aaba7d0957cb0c81c5d77fcc4f780d7c854520ec71d223114":
            table = json.loads(raw)
            if table["index"] == _DIGEST and len(table["flags"]) == len(_readings()):
                return table["flags"]
    except OSError:
        pass
    return ""


def ambiguity(value):
    if not possible(value) or not (flags := _ambiguities()):
        return 7
    return int(flags[bisect_left(_readings(), value + ":")])


class Frame(IntFlag):
    TRANSITIVE = 1
    CONTACT = 2
    PROPOSITION = 4
    STATIVE = 8
    DECLARATIVE = 16
    COGNITIVE = 32
    OPPOSITION = 64
    ACTION = 128
    STATE = 256
    EVENT = 512
    CHANGE = 1024
    PREPOSITIONAL = 2048
    OBJECT = 4096
    ATTRIBUTE = 8192
    INFORMATION = 16384


@lru_cache(maxsize=1)
def _valencies():
    try:
        with Path(__file__).with_name("valency.json").open("rb") as stream:
            raw = stream.read(192 * 1024)
        if sha256(raw).hexdigest() == "03c269a5f217c526c0d00ed821e78d38784de02aa21469e73200ef09fff9d73a":
            table = json.loads(raw)
            frames = b64decode(table["frames"], validate=True)
            if table["index"] == _DIGEST and len(frames) == 2 * len(_readings()):
                return frames
    except OSError:
        pass
    return b""


def valency(word):
    """Require a single attested reading of the inflected verb stem.

    Frames are possibilities across all senses, never evidence that an
    action took place or a role applies to any individual.
    """
    data = _valencies()
    stems = [v for v in forms(word) if "V" in possible(v)]
    if len(stems) != 1 or not data:
        return Frame(0)
    return argument(stems[0])


def argument(value):
    data = _valencies()
    if not data or not possible(value):
        return Frame(0)
    i = 2 * bisect_left(_readings(), value + ":")
    return Frame(int.from_bytes(data[i : i + 2], "little"))


def attributive_noun(value):
    """Veto competing count readings or adjectival scope in a short complement.

    Singular-only evidence in a finite paradigm table is an incomplete
    signal. It cannot assign a class or replace the explicit predicate.
    """
    if possible(value) not in {"CNP", "CNPV"} or not (flags := _numbers()):
        return False
    index = bisect_left(_readings(), value + ":")
    return flags[index] == "s"


def possible(value):
    if not 2 <= len(value) <= 32 or not value.isascii():
        return ""
    prefix = value + ":"
    data = _readings()
    i = bisect_left(data, prefix)
    if i < len(data) and data[i].startswith(prefix):
        return data[i][len(prefix) :]
    return ""


def _phrase(words, incidental):
    if not words:
        return False
    for i, w in enumerate(words):
        if not w.isalpha() or w in UNIVERSAL | PREPOSITION | FUNCTION | {"only"}:
            return False
        variants = forms(w) if w.endswith("s") else {w}
        observed = tags(w)
        readings = "".join(possible(x) for x in variants)
        noun = any(t in {"NN", "NNS"} for x in variants for t in tags(x))
        nominal = (
            noun
            or "N" in readings
            and ("A" not in readings or w.endswith("s") and "P" in readings and "Q" not in readings)
        )
        literal = (
            "P" in possible(w) and "Q" not in possible(w) and (observed[:1] in (["NN"], ["NNS"]) or "VBD" in observed)
        )
        if i == len(words) - 1:
            # Two concrete nominals may look like an adjective or
            # a third-person singular form in isolation. Resolve this
            # only inside a list, with a strongly nominal modifier.
            pair = (
                incidental
                and i == 1
                and "P" in possible(words[0])
                and "Q" not in possible(words[0])
                and "C" in readings
                and "Q" not in readings
            )
            # A subordinate list of abstract claims could change the
            # applicability of the entire entry. Require a concrete
            # reading of each head. An adjective with only weak
            # nominal support is still ambiguous in predicate position.
            if incidental and ("C" not in readings or i and "P" not in readings and not pair):
                return False
            # Even when an underlying verb is a noun it is unsafe to
            # erase a possible disavowal after the subject.
            if (w.endswith("ed") and not literal) or not (nominal or pair):
                return False
            if finite(w):
                if pair and "P" in readings and "VBZ" in observed and w.endswith("s"):
                    return True
                # An irregular past form can be a separate lexical
                # noun after an adjective, never a free-standing head.
                return bool(i == 1 and "VBD" in observed and "N" in possible(w) and "A" in possible(words[0]))
        else:
            adjective = "A" in readings or "JJ" in observed
            if (finite(w) and (i or not literal)) or not (nominal or adjective):
                return False
            if incidental and any(ambiguity(x) & 2 for x in variants if "A" in possible(x)):
                return False
            if incidental and adjective and not _ambiguities():
                return False
            if incidental and "Q" in readings and (not noun or "P" not in readings):
                return False
            if w.endswith("ed") and not literal and not (adjective and "Q" not in readings and not i):
                return False
            # NNS can hide a third-person present, especially between
            # two nouns. A sentence cannot be dropped as decoration.
            if i and (any("V" in possible(x) for x in variants - {w}) or "VBZ" in observed):
                return False
    return True


def nominal_note(tokens, *, incidental=False):
    """Require each coordinated part to have a compatible head."""
    if not 1 <= len(tokens) <= 6 or not _readings():
        return False
    from .assertions import restricted_header

    if restricted_header(tokens, allow_participles=True):
        return False
    start = 0
    values = [w.value for w in tokens]
    for i, value in enumerate(values):
        if value == "and":
            if not _phrase(values[start:i], incidental):
                return False
            start = i + 1
    return _phrase(values[start:], incidental)
