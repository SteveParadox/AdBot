"""Entailment over explicit propositions or one strict order, without a knowledge base."""

from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
from itertools import product
import re

from .calculation import result


_FLAGS = re.ASCII | re.IGNORECASE
_NAME = r"(?!(?:and|or|xor|not|is|implies|iff|if|true|false)\b)[a-z][a-z0-9_]{0,23}"
_LITERAL = rf"(not )?({_NAME})"
_RULE = re.compile(rf"{_LITERAL}(?: (implies|iff|or|xor|and) {_LITERAL})?", _FLAGS)
_TEST = re.compile(rf"(is|must|can) ({_NAME}) (be )?(true|false)", _FLAGS)
_ASSUME = re.compile(rf"if ({_NAME}) is (true|false)", _FLAGS)
_OPS = {
    "implies": lambda a, b: not a or b, "iff": lambda a, b: a == b,
    "or": lambda a, b: a or b, "xor": lambda a, b: a != b, "and": lambda a, b: a and b,
}
_ORDER = {
    "before": ("time", False), "after": ("time", True),
    "earlier than": ("time", False), "later than": ("time", True),
    "heavier than": ("mass", False), "lighter than": ("mass", True),
    "north of": ("latitude", False), "south of": ("latitude", True),
    "greater than": ("magnitude", False), "less than": ("magnitude", True),
    "warmer than": ("temperature", False), "colder than": ("temperature", True),
    "taller than": ("height", False), "shorter than": ("height", True),
}
_RELATION = "|".join(_ORDER)
_ORDERED_PAIR = re.compile(rf"({_NAME}) ({_RELATION}) ({_NAME})", _FLAGS)
_ORDER_FACT = re.compile(rf"({_NAME}) is ({_RELATION}) ({_NAME})", _FLAGS)


def _check_names(names):
    if len({name.lower() for name in names}) != len(names):
        # No convention for case distinctions was supplied.
        raise ValueError


def _resolve(method, verdicts, mode="is"):
    if not verdicts:
        return result(method, "The supplied premises are inconsistent.", resolved=False)
    if mode == "is" and len(verdicts) > 1:
        return result(method, "The premises do not determine a unique answer.", resolved=False)
    yes = True in verdicts if mode == "can" else False not in verdicts
    return result(method, "Yes." if yes else "No.")


def _ordered(clauses, query):
    """Use only same-axis comparisons. Reject cycles, even on a disconnected branch."""
    axis, reverse = _ORDER[query[2].lower()]
    left, right = query[1], query[3]
    if reverse:
        left, right = right, left
    names = {left, right}
    graph = defaultdict(set)
    for statement in clauses:
        pair = _ORDER_FACT.fullmatch(statement)
        if not pair:
            raise ValueError
        dimension, swap = _ORDER[pair[2].lower()]
        if dimension != axis:
            raise ValueError
        a, b = pair[1], pair[3]
        names.update((a, b))
        if swap:
            a, b = b, a
        graph[b].add(a)
    _check_names(names)
    parents = {}
    try:
        for key in TopologicalSorter(graph).static_order():
            parents[key] = set(graph[key])
            for parent in graph[key]:
                parents[key].update(parents[parent])
    except CycleError:
        return _resolve("strict_order", set())
    if left in parents.get(right, set()):
        return _resolve("strict_order", {True})
    if right in parents.get(left, set()) or left == right:
        return _resolve("strict_order", {False})
    return _resolve("strict_order", {True, False})


def _satisfies(assignment, clause):
    negative, left, operator, inverted, right = clause
    a = assignment[left] != bool(negative)
    if operator is None:
        return a
    b = assignment[right] != bool(inverted)
    return _OPS[operator.lower()](a, b)


def _propositions(clauses, query, assumed):
    mode, atom, be, target = query.groups()
    mode = mode.lower()
    if (mode == "is") == bool(be):
        raise ValueError
    names = {atom}
    rules = []
    for clause in clauses:
        pair = _RULE.fullmatch(clause)
        if not pair:
            raise ValueError
        rules.append(pair.groups())
        names.add(pair[2])
        if pair[5]:
            names.add(pair[5])
    if assumed:
        names.add(assumed[1])
    if len(names) > 8:
        raise ValueError
    _check_names(names)
    # Each possible world is checked locally. No assignment or trace is
    # persisted. An added hypothesis may narrow the worlds, never erase a fact.
    verdicts = set()
    symbols = sorted(names)
    for values in product((False, True), repeat=len(symbols)):
        world = dict(zip(symbols, values, strict=True))
        if assumed and world[assumed[1]] != (assumed[2].lower() == "true"):
            continue
        if all(_satisfies(world, clause) for clause in rules):
            verdicts.add(world[atom] == (target.lower() == "true"))
            if len(verdicts) == 2:
                break
    return _resolve("propositional_logic", verdicts, mode)


def logic(text):
    if not text.lower().startswith("given "):
        return None
    parts = text[6:].split(", ")
    if len(parts) not in {2, 3}:
        return None
    clauses = [s.strip() for s in parts[0].split(";")]
    if len(clauses) > 12:
        return None
    if query := _TEST.fullmatch(parts[-1]):
        assumed = None
        if len(parts) == 3 and not (assumed := _ASSUME.fullmatch(parts[1])):
            return None
        return _propositions(clauses, query, assumed)
    if len(parts) == 2 and parts[-1].lower().startswith("is "):
        if pair := _ORDERED_PAIR.fullmatch(parts[-1][3:]):
            return _ordered(clauses, pair)
    return None
