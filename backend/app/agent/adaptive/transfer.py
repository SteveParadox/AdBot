"""Reuse a way to investigate a condition, never its answer.

The only transferable hypothesis here is that *within this sort of task*,
summaries of records with similar measured outcomes might form clusters.
No weights, words, thresholds, entities or prior labels are transferable.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from . import learning
from .logic import fingerprint

REVISION = "contrastive-reading/2"
MIN_ANCHORS = 4
MAX_ANCHORS = 24
WINDOW = 2
MAX_SUGGESTIONS = 3


def structure(spec):
    """Forget quantities, field names and subjects. Retain the actual logical operators."""
    if spec.issues or not spec.target or spec.additional_fields:
        return None

    def signature(index):
        node = spec.nodes[index]
        if node.op == "atom":
            return [node.kind, node.negative, [v.comparison for v in node.bounds], node.governed_by is not None]
        return [node.op, [signature(i) for i in node.children]]

    if len(spec.atoms) < 2:
        return None
    return fingerprint([REVISION, learning.REVISION, learning.FEATURES, spec.syntax, signature(spec.root)])


def _bound(scope, spec, pairs, now):
    scope.validate()
    if spec.identity != scope.evaluator or not structure(spec):
        raise ValueError("The current evaluator must describe a supported reading strategy")
    pairs = learning._labels(scope, pairs, now)
    if len({y.verifier for _, y in pairs}) > 1 or len({ref for _, y in pairs for ref in y.references}) != sum(
        len(y.references) for _, y in pairs
    ):
        raise ValueError("An observation cannot verify two different records")
    return pairs


def _contrast(pairs):
    """Require current two-sided contrast without self-matches, even for approved advice."""
    if not MIN_ANCHORS <= len(pairs) <= MAX_ANCHORS:
        return False
    votes = [y.positive for _, y in pairs]
    if min(sum(votes), len(votes) - sum(votes)) < 2:
        return False
    margins = []
    for i, (card, _) in enumerate(pairs):
        rest = pairs[:i] + pairs[i + 1 :]
        yes, no = (learning._centroid(c for c, y in rest if y.positive == side) for side in (True, False))
        margins.append(learning._dot(card.vector, yes) - learning._dot(card.vector, no))
    return (learning.concordance(margins, votes) or 0) > 0.5


def rank(scope, spec, prior, pairs, cards, *, now):
    """A permutation of *current* tied cards, or no suggestion.

    A positive margin is required to displace the default next lead.
    No investigative action is issued here. The complete list is retained.
    """
    if prior is None or prior != structure(spec) or len(cards) < 2:
        return None
    checked = _bound(scope, spec, pairs, now)
    if not _contrast(checked):
        return None
    names = {learning.identity(c.entity) for c, _ in checked}
    names.update(learning.identity(c.entity) for c in cards)
    if len(names) != len(cards) + len(checked):
        raise ValueError("A repeated subject cannot be its own anchor")
    model = learning.fit(scope, spec.instruction, checked, method="prototype", now=now)
    values = model.scores(scope, spec.instruction, cards, now=now)
    if max(values) <= 0:
        return None
    # Once the largest remaining margin is nonpositive the live
    # strategy stops. Preserve direct order for that entire suffix.
    return sorted(range(len(cards)), key=lambda i: -max(0, values[i]))


def recommend(scope, spec, prior, pairs, cards, *, now):
    order = rank(scope, spec, prior, pairs, cards, now=now)
    if not order or order[0] == 0:
        return None
    return order[0]


@dataclass(frozen=True, slots=True)
class Study:
    structure: str
    records: int
    anchors: int
    examined: int
    direct: int
    guided: int
    improved: int
    worse: int
    eligible_blocks: int
    first_direct: int
    first_guided: int
    earlier_hits: int
    later_hits: int

    @property
    def useful(self):
        return (
            self.eligible_blocks == WINDOW
            and self.improved > 0
            and not self.worse
            and self.guided > self.direct
            and self.first_guided <= self.first_direct
            and self.earlier_hits > 0 and not self.later_hits
        )

    def report(self):
        return {**asdict(self), "useful": self.useful}


def compare(scope, spec, pairs, *, now):
    """A source-only retrospective control. Never train on the probe rows.

    Compare two later, non-overlapping sections at half coverage. If a
    section has no known contrast it cannot motivate even a trial. Rows
    from a single inventory may be correlated. Only rank after review.
    """
    checked = _bound(scope, spec, pairs, now)
    k = min(MAX_ANCHORS, len(checked) // 3)
    if k < MIN_ANCHORS:
        raise ValueError("Too few reads to replay and check a strategy")
    shape = structure(spec)
    examined = direct = guided = gained = lost = blocks = before = after = 0
    prefix = checked[:k]
    split = k + (len(checked) - k) // WINDOW
    for group in (checked[k:split], checked[split:]):
        cards = [c for c, _ in group]
        order = rank(scope, spec, shape, prefix, cards, now=now)
        truth = [y.positive for _, y in group]
        new = [truth[i] for i in order] if order else truth
        if order and len(set(truth)) == 2:
            blocks += 1
        depth = len(group) // 2
        examined += depth
        left, right = sum(truth[:depth]), sum(new[:depth])
        direct += left
        guided += right
        first = truth.index(True) + 1 if any(truth) else len(truth)
        next_first = new.index(True) + 1 if any(new) else len(new)
        before += first
        after += next_first
        gained += right > left
        lost += right < left or next_first > first
    # A favorable average across small probes can hide a costly first
    # choice from the full pool. Replay every stopping depth, including
    # the live displacement cap and the first adverse result.
    suffix = checked[k:]
    ranked = rank(scope, spec, shape, prefix, [c for c, _ in suffix], now=now)
    early = late = 0
    if ranked:
        truth = [y.positive for _, y in suffix]
        direct_hits = guided_hits = actions = 0
        pending = list(range(len(suffix)))
        for i, index in enumerate(ranked):
            if actions == MAX_SUGGESTIONS:
                index = pending[0]
            if index != pending[0]:
                actions += 1
                if not truth[index]:
                    actions = MAX_SUGGESTIONS
            pending.remove(index)
            direct_hits += truth[i]
            guided_hits += truth[index]
            early += guided_hits > direct_hits
            late += guided_hits < direct_hits
    return Study(shape, len(checked), k, examined, direct, guided, gained, lost, blocks, before, after, early, late)
