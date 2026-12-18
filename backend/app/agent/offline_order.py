"""Decide which observed descriptions to examine first, never whether they qualify."""
import re
from dataclasses import dataclass

from .membership import prepare, role_claim, Review
from .offline_nli import COUNTER, Unavailable


def _words(value):
    return {token.removesuffix("s") for token in re.findall(r"\w+", (value or "").casefold())}


@dataclass(frozen=True, slots=True)
class Candidate:
    item: dict
    review: Review
    overlap: int


def partition(items, *, model):
    """Fixed decisions and typed labels are cheaper than description review."""
    fixed, labels, prose = [], [], []
    for item in items:
        if model.cancelled.is_set():
            break
        review = prepare(item)
        if not isinstance(review, Review):
            fixed.append(review)
        elif review.label_only:
            labels.append(item)
        else:
            overlap = len(_words(review.subject) & (_words(review.evidence) | _words(item.get("label"))))
            prose.append(Candidate(item, review, overlap))
    return fixed, labels, prose


def shortlist(count, allowance):
    """Use at most a quarter of the remaining pairs for reusable role readings."""
    if count < 4 or allowance < 3 * count or allowance >= 6 * count:
        return 0
    return min(count, allowance // 4)


def role_scores(batch, *, model):
    """The full assessment reuses the exact same pair from this job's cache."""
    scores = []
    for row in batch:
        if model.cancelled.is_set() or model.limit == 0:
            break
        review = row.review
        try:
            _, support, _ = model.score(review.evidence, role_claim(review.subject), COUNTER)
        except Unavailable:
            model.usage["unavailable"] += 1
            support = -1
        scores.append(support)
    return scores


def prioritize(prose, scores):
    """An unscreened record stays eligible. Unknowns cannot close coverage."""
    ranked = sorted(zip(scores, prose[:len(scores)], strict=True), key=lambda pair: -pair[0])
    return [entry.item for _, entry in ranked] + [entry.item for entry in prose[len(scores):]]
