"""Render small, reversible premise and query views for independent review.

A reordered question is a reading aid. It never replaces the original in the
evaluator or the approval. All source offsets point to observations in input
order. An omitted premise is a diagnostic intervention, never new evidence.
"""

from __future__ import annotations

from dataclasses import dataclass

from .language import (
    AUXILIARY,
    CONDITIONAL,
    DETERMINER,
    LOGICAL,
    NEGATIVE,
    prefix,
    tags,
    tokenize,
)


def _invert(words):
    """Locate the first predicate after a subject in a polar question."""
    aux = words[0].value
    for i in range(2, len(words)):
        prev, w = words[i - 1], words[i]
        if (
            prev.value in DETERMINER
            and not (len(prev.raw) == 1 and prev.raw.isupper())
            or prev.value in LOGICAL
            or tags(prev.value)[:1] == ["JJ"]
        ):
            continue
        pos = tags(w.value)
        if (
            w.value in NEGATIVE
            or "VB" in pos
            or pos[:1]
            in (
                ["VBN"],
                ["VBG"],
                ["VBD"],
                ["JJ"],
                ["RB"],
                ["IN"],
                ["MD"],
            )
            or (i == len(words) - 1 and w.value not in LOGICAL)
        ):
            # Retain tense and scope when English requires the auxiliary.
            move = "" if aux in {"does", "do"} and w.value not in NEGATIVE else aux + " "
            return prev.end, w.start, move
    return None


def hypothesis(instruction: str) -> str:
    """Propose one reading with the user's own content words in source order."""
    text = instruction.strip()
    words = tokenize(text)
    if not words:
        return ""
    clean = text[:-1].rstrip() if text.endswith("?") else text
    if words[0].value in AUXILIARY | {"did", "had"} and text.endswith("?") and len(words) > 3:
        if words[1].value != "you":
            edge = _invert(words[:-1])
            if edge:
                end, start, aux = edge
                return f"{text[words[1].start : end]} {aux}{clean[start:]}" + "."
        return clean
    begin = prefix(words)
    if begin:
        if words[begin].value in {"whether", "if"} and begin + 1 < len(words):
            begin += 1
        if not set(w.value for w in words[:begin]) & (NEGATIVE | LOGICAL | (CONDITIONAL - {"if"})) and not any(
            w.value.endswith("n't") for w in words[:begin]
        ):
            return clean[words[begin].start :]
    return clean


@dataclass(frozen=True, slots=True)
class View:
    premise: str
    hypothesis: str
    indices: tuple[int, ...]


def views(instruction: str, entity: str, passages) -> dict[str, View]:
    """Complete context, single witnesses and leave-one-out interventions.

    Refuse oversize evidence as a unit. Clipping could change a claim's polarity.
    Caller must check role, provenance and time separately.
    """
    if (
        not entity.strip()
        or not instruction.strip()
        or len(instruction) > 8192
        or len(entity) > 1024
        or len(passages) > 64
    ):
        return {}
    ids = tuple(i for i, p in enumerate(passages) if p["subject"] == entity and p["text"].strip())
    if not ids or len(ids) > 15 or sum(len(passages[i]["text"]) for i in ids) > 16384:
        return {}
    goal = hypothesis(instruction)

    def build(refs, claim=goal):
        return View("\n".join(passages[i]["text"] for i in refs), claim, refs)

    result = {"statement": build(ids), "request": build(ids, instruction)}
    if len(ids) > 1:
        for i in ids:
            result[f"only.{i}"] = build((i,))
            result[f"without.{i}"] = build(tuple(j for j in ids if j != i))
    return result
