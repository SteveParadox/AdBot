"""Transient, single-task reading recommendations. No decision or action outputs.

Only the application verifier or the offline independent measurement host
constructs labels. There is no input format for importing labels, fitted
parameters or examples. No vocabulary, corpus or cache survives a task.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple, dataclass
from functools import cached_property
from math import exp, log, sqrt
import re
from typing import Literal
import unicodedata

from .logic import fingerprint

REVISION = "read-priority/2"
FEATURES = "local-words/1"
MAX_AGE = 3600
MAX_TRAIN = 256
MAX_ROWS = 1_024
MAX_FEATURES = 128
METHODS = ("direct", "few-shot", "nearest", "prototype", "linear")


@dataclass(frozen=True, slots=True)
class Cohort:
    owner: str
    workspace: str
    task: str
    evaluator: str
    policy: str
    model: str = REVISION
    schema: str = FEATURES

    def validate(self):
        if (
            any(type(v) is not str or not 1 <= len(v) <= 128 for v in astuple(self))
            or self.model != REVISION
            or self.schema != FEATURES
        ):
            raise ValueError("Invalid reading scope")


def identity(text):
    return " ".join(unicodedata.normalize("NFC", text.casefold()).split())


def _words(text):
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())[:MAX_FEATURES]


def _without_name(text, name):
    """Strip complete occurrences without retaining private names in the regex cache."""
    text, name = identity(text), identity(name)
    output = []
    pos = start = 0
    while (i := text.find(name, pos)) >= 0:
        end = i + len(name)
        if (i and (text[i - 1].isalnum() or text[i - 1] == "_")) or (
            end < len(text) and (text[end].isalnum() or text[end] == "_")
        ):
            pos = i + 1
            continue
        output.append(text[start:i])
        pos = start = end
    return " ".join((*output, text[start:]))


def _dot(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(val * b.get(key, 0.0) for key, val in a.items())


def _unit(vector):
    scale = sqrt(_dot(vector, vector)) or 1.0
    return {k: v / scale for k, v in vector.items()}


@dataclass(frozen=True)
class Card:
    entity: str
    source: str
    group: str
    template: str
    text: str
    at: int

    def __post_init__(self):
        if (
            any(
                type(value) is not str or not value.strip() or len(value) > 4096
                for value in (self.entity, self.source, self.group, self.template, self.text)
            )
            or type(self.at) is not int
            or self.at < 0
        ):
            raise ValueError("Missing observation lineage")

    @cached_property
    def digest(self):
        return fingerprint(astuple(self))

    @cached_property
    def words(self):
        return _words(_without_name(self.text, self.entity))

    @cached_property
    def shingles(self):
        tokens = self.words
        return frozenset(zip(tokens, tokens[1:], tokens[2:])) or frozenset([tuple(tokens)])

    @cached_property
    def vector(self):
        # Never include location, group, arrival time, record ID, actor or verifier.
        # Binary occurrence limits the influence of deliberate repetition.
        return _unit(dict.fromkeys(self.words, 1.0))


@dataclass(frozen=True, slots=True)
class Label:
    scope: Cohort
    card: str
    value: Literal["match", "nonmatch", "unknown", "conflict"]
    basis: Literal["human", "deterministic", "independent", "provisional", "unresolved"]
    verifier: str
    at: int
    references: tuple[str, ...]
    uncertain: bool = False
    subtask: Literal["all_conditions", "observed_fields"] = "all_conditions"

    def validate(self, scope, observation, now):
        if (
            self.scope != scope
            or self.subtask not in ("all_conditions", "observed_fields")
            or self.card != observation.digest
            or self.basis not in ("deterministic", "human", "independent")
            or self.value not in ("match", "nonmatch")
            or self.uncertain is not False
            or type(self.at) is not int
            or not observation.at <= self.at <= now
            or now - observation.at > MAX_AGE
            or type(self.verifier) is not str
            or not self.verifier.strip()
            or len(self.verifier) > 100
            or type(self.references) is not tuple
            or not 1 <= len(self.references) <= 32
            or any(type(r) is not str or not re.fullmatch("[a-f0-9]{64}", r) for r in self.references)
        ):
            raise ValueError("A binding, decisive independent verification is required")

    @property
    def positive(self):
        return self.value == "match"


def _labels(scope, pairs, now, *, limit=MAX_TRAIN):
    if type(now) is not int or now < 0 or len(pairs) > limit:
        raise ValueError("Invalid task label budget")
    entities = set()
    for c, proof in pairs:
        proof.validate(scope, c, now)
        name = identity(c.entity)
        if name in entities:
            raise ValueError("Do not count repeated or contradictory entities")
        entities.add(name)
    if len({proof.subtask for _, proof in pairs}) > 1:
        raise ValueError("Do not pool different label purposes")
    return tuple(pairs)


def independent(before, after):
    """Refuse to validate on related records, overlapping times or copied wording."""
    if not before or not after or max(y.at for _, y in before) >= min(c.at for c, _ in after):
        return False
    if len({p.subtask for _, p in (*before, *after)}) != 1:
        return False
    for key in ("entity", "group", "source", "template"):
        seen = {identity(getattr(c, key)) for c, _ in before}
        if any(identity(getattr(c, key)) in seen for c, _ in after):
            return False
    # Count the intersection once per predecessor containing each shingle.
    index = {}
    for i, (c, _) in enumerate(before):
        for item in c.shingles:
            index.setdefault(item, []).append(i)
    for c, _ in after:
        common = Counter(i for item in c.shingles for i in index.get(item, ()))
        if any(k >= 0.8 * (len(before[i][0].shingles) + len(c.shingles) - k) for i, k in common.items()):
            return False
    return True


def _sigmoid(x):
    return 1 / (1 + exp(-max(-32, min(32, x))))


def _predictor(pairs):
    # Full-batch regularized binary logistic regression on sparse vectors.
    # Intercept tracks class imbalance. No assumption that scores are calibrated.
    n = len(pairs)
    yes = sum(p.positive for _, p in pairs)
    intercept = log((yes + 1) / (n - yes + 1))
    weights = {}
    for _ in range(24):
        gradient = {}
        shift = 0.0
        for card, proof in pairs:
            diff = proof.positive - _sigmoid(intercept + _dot(weights, card.vector))
            shift += diff
            for token, x in card.vector.items():
                gradient[token] = gradient.get(token, 0.0) + diff * x
        rate = 2 / n
        intercept += rate * shift
        weights = {k: (weights.get(k, 0) + rate * g) / (1 + 0.25 * rate) for k, g in gradient.items()}
    return intercept, weights


def _calibrate(raw, truths):
    # Platt's logistic link with regularization. Never reverse an ordering
    # to hide a bad ranker. Refuse single-class or uninformative calibrations.
    if len(set(truths)) < 2 or len(set(raw)) < 2:
        return None
    n = len(truths)
    slope, offset = 1.0, 0.0
    for _ in range(80):
        differences = [y - _sigmoid(slope * x + offset) for x, y in zip(raw, truths, strict=True)]
        rate = 1.0 / (n + sum(x * x for x in raw))
        slope = max(0.0, slope + rate * (sum(x * d for x, d in zip(raw, differences, strict=True)) - 0.1 * (slope - 1)))
        offset += rate * sum(differences)
    return (slope, offset) if slope > 0 else None


def _centroid(group):
    totals = Counter()
    for card in group:
        totals.update(card.vector)
    return _unit(totals)


@dataclass(frozen=True, slots=True)
class Audit:
    revision: str
    allowed: bool
    reason: str
    affected: tuple[str, ...]
    brier: float | None
    concordance: float | None
    eligible: bool = False


def concordance(scores, truths):
    """Probability that a positive outranks a negative, with half credit for ties."""
    yes = [v for v, y in zip(scores, truths, strict=True) if y]
    no = [v for v, y in zip(scores, truths, strict=True) if not y]
    if not yes or not no:
        return None
    return sum((a > b) + 0.5 * (a == b) for a in yes for b in no) / (len(yes) * len(no))


def _brier(scores, truths):
    return sum((x - y) ** 2 for x, y in zip(scores, truths, strict=True)) / len(scores)


class Ranker:
    """In-process revision. Rebuild from authorized observations after interruption."""

    def __init__(self, scope, goal, pairs, method, now, calibration):
        scope.validate()
        if method not in METHODS or type(goal) is not str or not 1 <= len(goal) <= 24000:
            raise ValueError("Unknown task ranking configuration")
        self._scope = scope
        self._goal = goal
        self._query = _unit(dict.fromkeys(_words(goal), 1.0))
        self._pairs = _labels(scope, pairs, now)
        self._prior = self._pairs
        self._time = now
        self._expiry = min((c.at for c, _ in self._pairs), default=now) + MAX_AGE
        self._calibration = None
        negative, positive = ([c for c, y in self._pairs if y.positive == v] for v in (False, True))
        self.method = method if negative and positive else "direct"
        if self.method == "linear":
            self._intercept, self._weights = _predictor(self._pairs)
        elif self.method == "prototype":
            self._no, self._yes = _centroid(negative), _centroid(positive)
        elif self.method == "few-shot":
            # Fixed demonstration set. Distinct from a nearest-neighbor
            # search over the whole support population for each query.
            self._examples = negative[:2], positive[:2]
        if calibration:
            check = _labels(scope, calibration, now)
            if self.method != "linear" or not independent(self._pairs, check):
                raise ValueError("Require fresh, unrelated calibration observations")
            self._prior += check
            self._calibration = _calibrate([self._margin(c) for c, _ in check], [y.positive for _, y in check])
        self.revision = fingerprint(
            [astuple(scope), goal, method, self.method, [astuple(y) for _, y in self._prior], self._calibration]
        )
        self._allowed = True
        self.history = []
        self._used = set()

    @property
    def allowed(self):
        return self._allowed

    @property
    def calibrated(self):
        return bool(self._calibration)

    def _check(self, scope, goal, cards, now):
        if (
            self._scope != scope
            or self._goal != goal
            or type(now) is not int
            or not self._time <= now <= self._expiry
            or len(cards) > MAX_ROWS
            or any(not 0 <= now - c.at <= MAX_AGE for c in cards)
        ):
            raise ValueError("Expired observations or incompatible task model")

    def _margin(self, card):
        v = card.vector
        if self.method == "direct":
            return _dot(v, self._query)
        if self.method == "prototype":
            return _dot(v, self._yes) - _dot(v, self._no)
        if self.method == "linear":
            return self._intercept + _dot(v, self._weights)
        if self.method == "few-shot":
            no, yes = (max(_dot(v, c.vector) for c in group) for group in self._examples)
            return yes - no
        nearest = sorted(((_dot(v, c.vector), y.positive) for c, y in self._pairs), key=lambda item: -item[0])[:5]
        total = sum(x for x, _ in nearest)
        return sum(x * (1 if y else -1) for x, y in nearest) / total if total else 0.0

    def scores(self, scope, goal, cards, *, now):
        """Pairwise priorities in one revision only. Never qualification probabilities."""
        self._check(scope, goal, cards, now)
        if not self.allowed:
            return [0.0] * len(cards)
        return [self._margin(c) for c in cards]

    def order(self, scope, goal, cards, *, now):
        margins = self.scores(scope, goal, cards, now=now)
        if self.allowed and self.method != "direct":
            used = self._used.union(c.digest for c in cards)
            if len(used) > 2 * MAX_ROWS:
                raise ValueError("Reading history capacity exceeded")
            self._used = used
        return sorted(range(len(cards)), key=lambda i: -margins[i])

    def audit(self, scope, goal, check, *, now):
        """Retire after adverse independent observations, never learn from this monitor."""
        check = _labels(scope, check, now, limit=MAX_ROWS)
        cards = [c for c, _ in check]
        self._check(scope, goal, cards, now)
        if not self.allowed or not independent(self._prior, check) or len(self._prior) + len(check) > 2 * MAX_ROWS:
            raise ValueError("Require independent monitoring records")
        truths = [y.positive for _, y in check]
        margins = [self._margin(c) for c in cards]
        concord = concordance(margins, truths)
        direct = concordance([_dot(c.vector, self._query) for c in cards], truths)
        reason, brier = "ranking_only", None
        if self.calibrated:
            a, b = self._calibration
            brier = _brier([_sigmoid(a * x + b) for x in margins], truths)
            previous = [item.brier for item in self.history if item.brier is not None]
            if previous and brier > previous[0] + 0.05:
                reason = "calibration_loss"
        if concord is None:
            reason = "no_class_contrast"
        elif concord < 0.5 or concord < direct - 0.05:
            reason = "adverse_ordering"
        self._prior += check
        self._time = now
        self._allowed = reason == "ranking_only"
        affected = () if self.allowed else tuple(sorted(self._used.union(c.digest for c in cards)))
        item = Audit(self.revision, self.allowed, reason, affected, brier, concord)
        self.history.append(item)
        return item


def fit(scope, goal, pairs, *, method="linear", now, calibration=()):
    return Ranker(scope, goal, pairs, method, now, calibration)


@dataclass(frozen=True, slots=True)
class Pick:
    index: int
    mechanism: str


def choose(scope, goal, cards, pairs, *, policy, seed, now):
    """Return a position in the *current*, independently authorized pool."""
    if (
        not cards
        or len(cards) > MAX_ROWS
        or policy not in {"random", "diversity", "uncertainty", "disagreement", "mixed"}
    ):
        raise ValueError("Invalid sampling request")
    context = fit(scope, goal, pairs, method="prototype", now=now)
    context._check(scope, goal, cards, now)
    seen = {identity(c.entity) for c, _ in pairs}
    if any(identity(card.entity) in seen for card in cards):
        raise ValueError("Previously labelled candidate")
    n = len(pairs)
    trial = fingerprint([seed, n])
    mechanism = policy
    if policy == "mixed":
        schedule = ("random", "diversity", "positive", "negative", "uncertainty", "disagreement")
        mechanism = schedule[n % len(schedule)]
    if not n or context.method == "direct" and mechanism in {"uncertainty", "disagreement"}:
        mechanism = "random" if not n else "diversity"
    if mechanism == "random":
        return Pick(int(trial, 16) % len(cards), "random")
    if mechanism == "diversity":
        groups = Counter(c.group for c, _ in pairs)
        scores = [(-groups[card.group], -max(_dot(card.vector, c.vector) for c, _ in pairs)) for card in cards]
    else:
        margins = context.scores(scope, goal, cards, now=now)
        if mechanism == "uncertainty":
            scores = [-abs(x) for x in margins]
        elif mechanism == "disagreement":
            other = fit(scope, goal, pairs, method="nearest", now=now).scores(scope, goal, cards, now=now)
            scores = [(x * y < 0, abs(x - y)) for x, y in zip(margins, other, strict=True)]
        else:
            scores = margins if mechanism == "positive" else [-x for x in margins]
    highest = max(scores)
    tied = [i for i, s in enumerate(scores) if s == highest]
    return Pick(tied[int(trial, 16) % len(tied)], mechanism)


@dataclass(frozen=True, slots=True)
class Estimate:
    reason: str
    review_ceiling: int
    acquisition: int = 0
    monitoring: int = 0


def estimate(n, capacity, *, exhaustive):
    """Cap the pilot. It does not change the number of authorized reads."""
    window = min(n, max(0, capacity))
    if n < 200:
        return Estimate("small", window)
    if n > MAX_ROWS:
        return Estimate("capacity", window)
    if window < 12:
        return Estimate("no_amortization", window)
    if exhaustive and n <= window:
        return Estimate("full_review", window)
    # Verify a label from each read. A scarce pilot consumes at most half
    # the remaining reads. Keep periodic controls out of the fitting set.
    pilot = min(24, window // 2)
    return Estimate("investigate", window, pilot, max(1, (window - pilot) // 4))
