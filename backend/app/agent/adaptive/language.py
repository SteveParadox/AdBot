"""Lossless spans for bounded English instructions.

Only logical and grammatical operators are interpreted here. Open-class words stay
in the request. A span boundary is a proposal about structure, never evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from .quantities import cardinal


@dataclass(frozen=True, slots=True)
class Word:
    value: str
    start: int
    end: int
    raw: str


_LEXEME = re.compile(r"\d{4}-\d\d-\d\d|[+−-]?\d+(?:,\d{3})*(?:\.\d+)?|[^\W\d_]+(?:[-'’][^\W_]+)*|>=|<=|[^\s]|\n")
RELATIVE = {"that", "which", "who", "whose", "where", "having"}
CONDITIONAL = {"if", "unless", "when"}
LOGICAL = {"and", "or", "nor", "but", "&"}
DETERMINER = {"the", "a", "an", "these", "those", "their", "its"}
UNIVERSAL = {"all", "each", "every", "both", "exhaustive", "comprehensive", "entire"}
LOCATION = {"in", "within", "near", "across", "around", "outside", "inside"}
TIME = {"during", "until", "since", "after", "before", "currently", "through", "today", "now", "formerly"}
NEGATIVE = {"not", "no", "without", "never", "neither", "nor", "except", "exclude", "excluding", "non"}
AUXILIARY = {
    "must",
    "can",
    "may",
    "could",
    "might",
    "should",
    "shall",
    "would",
    "will",
    "do",
    "does",
    "have",
    "has",
    "be",
    "is",
    "are",
    "were",
    "was",
}
COMMA = {",", ":"}


@lru_cache(maxsize=1)
def grammar():
    """General part-of-speech observations, not senses or semantic classes."""
    try:
        with Path(__file__).with_name("parts.json").open("rb") as stream:
            data = stream.read(256 * 1024)
    except OSError as exc:
        raise ValueError("English syntax data unavailable") from exc
    if sha256(data).hexdigest() != "1267415097fecddc1467627e7aec1de105c9f4ad0482cc9122020024fdd8c130":
        raise ValueError("Unrecognized syntax asset")
    return json.loads(data)["parts"]


def literal_offsets(text, name):
    """Whole-word occurrences without storing dynamic regexes in global caches."""
    if not name:
        return
    pos = 0
    while (i := text.find(name, pos)) >= 0:
        end = i + len(name)
        if (i and (text[i - 1].isalnum() or text[i - 1] == "_")) or (
            end < len(text) and (text[end].isalnum() or text[end] == "_")
        ):
            pos = i + 1
            continue
        yield i, end
        pos = end


def tags(value):
    return grammar().get(value, "").split()


def tokenize(text: str) -> list[Word]:
    words = [
        Word(m.group().casefold().replace("’", "'").replace("−", "-"), m.start(), m.end(), m.group())
        for m in _LEXEME.finditer(text)
    ]
    if len(words) > 1024:
        raise ValueError("Split this request into fewer than 1,025 tokens")
    return words


def negative_word(value):
    return value in NEGATIVE or value.endswith("n't") or value.startswith("non-")


def is_negative(words):
    values = [w.value for w in words]
    return bool(
        sum(
            negative_word(values[i])
            for i in independent(words, set(values))
            if values[i : i + 3]
            not in (
                ["no", "more", "than"],
                ["no", "less", "than"],
                ["not", "less", "than"],
                ["not", "more", "than"],
                ["no", "fewer", "than"],
                ["not", "fewer", "than"],
            )
            and values[i : i + 2] != ["not", "only"]
        )
        % 2
    )


def possible_prohibition(words):
    """Defer a negative instruction when its subject could be the operator.

    A relative clause can have its own lexical subject. A new imperative,
    including one following a semicolon, does not inherit that subject.
    """
    values = [w.value for w in words]
    root = 0
    for i in independent(words, set(values)):
        token = values[i]
        if token in LOGICAL | COMMA | {"then"}:
            root = i + 1
        if token == "you":
            root = i + 1
        if (
            token in {"no", "without"}
            and i + 1 < len(words)
            and (values[i + 1].endswith("ing") or values[i + 1] in {"you", "your"})
        ):
            return True
        if not (token in {"never", "not"} or token.endswith("n't")):
            continue
        if values[i : i + 2] == ["not", "only"] or values[i : i + 3] in (
            ["not", "less", "than"],
            ["not", "more", "than"],
            ["not", "fewer", "than"],
        ):
            continue
        prefix = set(values[root:i])
        if (
            token == "not"
            and i == root
            and i
            and i + 1 < len(words)
            and values[i + 1].endswith("ing")
            and any(v.endswith("ing") for v in values[:i])
        ):
            continue
        if (
            prefix
            <= (AUXILIARY - {"does", "is", "are", "was", "were", "has"})
            | {"please", "also", "just", "absolutely", "ever", "only"}
            or "you" in values[max(0, i - 4) : i]
        ):
            return True
    return False


def independent(words, operators):
    """Select separators outside balanced brackets and quoted literals."""
    stack, quote = [], None
    for i, word in enumerate(words):
        part = word.value
        if quote:
            if part == quote:
                quote = None
        elif part in {"'", "’"} and i and word.start == words[i - 1].end and words[i - 1].value.endswith("s"):
            continue
        elif part in ('"', "“", "‘", "'"):
            quote = {"“": "”", "‘": "’"}.get(part, part)
        elif part in ("(", "["):
            stack.append(part)
            if len(stack) > 6:
                raise ValueError("Use at most six nested groups")
        elif part in (")", "]"):
            if not stack or stack.pop() != {")": "(", "]": "["}[part]:
                raise ValueError("Unbalanced logical group")
        elif not stack and part in operators:
            yield i
    if stack or quote:
        raise ValueError("Close the quoted literal or logical group")


def choices(words):
    for i in independent(words, {"or", "nor"}):
        if 0 < i < len(words) - 1:
            left, right = words[i - 1].value, words[i + 1].value
            if (
                left == "on"
                and right in {"after", "before"}
                or cardinal(left) is not None
                and right in {"more", "less", "fewer"}
            ):
                continue
        yield i


def segments(words, cuts):
    start = 0
    for i in sorted(cuts):
        if start < i:
            yield words[start:i]
        start = i + 1
    if start < len(words):
        yield words[start:]


def operands(words, cuts):
    """Treat a separator before a connective as punctuation on that connective.

    Keep original source offsets and internal punctuation. Require one
    nonempty argument between any two independently selected connectives.
    """
    start = 0
    for i in cuts:
        end = i - 1 if i and words[i - 1].value == "," and words[i].value in LOGICAL else i
        if end <= start:
            raise ValueError("Every connector needs its operands")
        yield words[start:end]
        start = i + 1
    if start >= len(words):
        raise ValueError("Missing final operand")
    yield words[start:]


def omit(words, symbols):
    i = 0
    while i < len(words) and words[i].value in symbols:
        i += 1
    return words[i:]


def conjunctions(words):
    """Preserve ranges, conditionals, paired alternatives and their original order."""
    markers = list(independent(words, LOGICAL | CONDITIONAL | {"between", "either", "neither", ",", "then"}))
    paired, condition = None, False
    for i in markers:
        token = words[i].value
        if token in CONDITIONAL or token == "then":
            condition = True
        elif token in {"either", "neither", "between"}:
            paired = {"either": "or", "neither": "nor", "between": "and"}[token]
        elif token == paired:
            paired = None
        elif token in {"and", "but", "&", ","} and not paired:
            if condition:
                if token == ",":
                    condition = False
                continue
            if (
                token == ","
                and i
                and (
                    words[i - 1].value in LOGICAL
                    or (i + 1 < len(words) and words[i + 1].value in LOGICAL)
                    or (
                        i + 1 < len(words)
                        and words[i + 1].value.isdigit()
                        and len(words[i + 1].value) == 4
                        and i > 1
                        and words[i - 1].value.isdigit()
                    )
                )
            ):
                continue
            yield i


def soft(words):
    # Preference modality is separate from the topic or product being sought.
    if not words:
        return False
    values = [w.value for w in words]
    if values[0] in {"i", "we"}:
        values = values[1:]
    return bool(values) and (
        values[0] in {"prefer", "preferably", "optionally", "optional", "ideally", "favor", "favour"}
        or values[-1] in {"optional", "preferable", "preferred"}
        or values[-3:] == ["would", "be", "nice"]
    )


def prefix(words):
    """Strip only the initial speech act. Record it separately for auditing.

    Explicit inventory mode is part of the submitted task. A verb in a request
    does not imply that the agent has permission to perform that action.
    """
    if len(words) <= 1:
        return 0
    values = [w.value for w in words]
    i = 0
    if values[:2] in (["could", "you"], ["would", "you"], ["can", "you"]):
        i = 2
    if i < len(words) and values[i] == "please":
        i += 1
    if i >= len(words):
        return 0
    if values[i] in {"i", "we", "i'm", "we're", "i'd", "we'd"}:
        if values[i + 1 : i + 2] == ["only"] and values[i + 2 : i + 3] in (["want"], ["need"]):
            i += 1
        i += 2
    elif values[i] in {"which", "what"}:
        i += 1
        if values[i : i + 1] == ["are"]:
            i += 1
    elif (
        values[i] not in DETERMINER | UNIVERSAL | NEGATIVE | CONDITIONAL | AUXILIARY | {"only"}
        and cardinal(values[i]) is None
    ):
        if len(values) > 3 and values[-2] in {"is", "are"} and not set(values[:-2]) & RELATIVE:
            return 0
        if i == 0 and "VB" not in tags(values[i]) and values[i + 1] not in UNIVERSAL | {"me", "us"}:
            return 0
        i += 1
    while i and i < len(words) and values[i] in {"me", "us", "the", "a", "an", "of", "for", "their", "its"}:
        i += 1
    return i if i < len(words) else 0


def predicative(value):
    readings = tags(value)
    return readings[:1] == ["JJ"] and not any(t.startswith("VB") for t in readings)


def boundary(words, question=False):
    """Head noun phrase boundary. Keep compound nouns and restrictive modifiers."""
    values = [w.value for w in words]
    positions = set(independent(words, set(values)))
    for i, w in enumerate(words[1:], 1):
        if i not in positions:
            continue
        v = w.value
        plural = (
            len(values[i - 1]) >= 3 and values[i - 1].endswith("s") and not values[i - 1].endswith(("ss", "us", "is"))
        )
        if question and plural and v not in LOGICAL | {"of"}:
            return i
        if (
            v in LOGICAL
            and i + 1 < len(words)
            and values[i + 1] in CONDITIONAL | LOCATION | NEGATIVE | TIME | AUXILIARY | {"at", "with", "on"}
        ):
            return i
        if v in RELATIVE | LOCATION | CONDITIONAL | TIME | NEGATIVE | AUXILIARY | {
            "with",
            "from",
            "for",
            "by",
            "on",
            "at",
            "under",
            "over",
            "either",
            "above",
            "below",
            "(",
            ",",
        }:
            return i
        if i + 1 < len(words) and (
            (v.endswith(("ed", "ing")) and len(v) > 4 and (plural or values[i + 1] in {"by", "for", "at", "in", "to"}))
            or (
                set(tags(v)) & {"VBN", "VBG"}
                and (plural or "NN" in tags(values[i - 1]))
                and values[i + 1] in (DETERMINER | {"by", "for", "at", "in", "to", "with"})
            )
            or (plural and values[i + 1] == "with" and predicative(v))
            or (plural and values[i + 1] in (TIME | {"on", "to", "in", "for"}) and v not in LOGICAL)
        ):
            return i
    return len(words)
