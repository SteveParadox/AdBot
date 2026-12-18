"""A relevance check for descriptions that use different wording from a request.

The original identity, function, scope and uncertainty gates still apply.
Coefficients and both lexical baselines are fitted on complete observations.
See docs/intelligence/stage4/semantics/encoder-transfer/export.py.
"""

import math

from .membership_calibration import UNCERTAIN, calibrated, identity_and_use, log_odds, supported, verdict
from .offline_nli import RERANKER, Unavailable


class Probes:
    """Account for every question per record, including cache hits.

    Task-level limits and the deadline are enforced separately by the
    worker. A supplemental question can use only an unspent slot.
    """

    def __init__(self, model):
        self.model = model
        self.remaining = 8

    def score(self, *args):
        if self.remaining <= 0:
            raise Unavailable("Classification pair limit reached")
        self.remaining -= 1
        return self.model.score(*args)


_WEIGHTS = {
    "assertion": (-0.637405259, -0.34196621, 0.979371468),
    "scope_gap": (0.440415839, -0.255194077, -0.185221762),
    "denial": (0.885231642, -0.409594495, -0.475637147),
    "limited_claim": (1.63947807, -0.55556217, -1.0839159),
    "detail": (0.661717933, -2.901683154, 2.239965221),
    "promotional": (-1.578555629, 1.785957251, -0.207401622),
    "identity": (-0.117474752, -0.034679902, 0.152154655),
    "use": (-0.05520545, -0.011539115, 0.066744566),
    "minimum": (-0.155500828, -0.028877048, 0.184377876),
    "maximum": (-0.042927343, -0.023915864, 0.066843208),
    "direct": (-0.122639294, 0.017265251, 0.105374043),
    "novel": (-0.113887921, 0.02345046, 0.090437461),
    "overlap": (1.375463366, -1.538161344, 0.162697979),
}
_BIAS = (-2.79909411, 6.743100605, -3.944006494)
_MEMBER = (-2.042290678, 3.326187672)
_OTHER = (-3.566945471, 3.9825821)


def _trigrams(text):
    folded = " " + " ".join(text.casefold().split()) + " "
    return {folded[i:i + 3] for i in range(len(folded) - 2)}


def coverage(subject, description):
    requested = _trigrams(subject)
    return len(requested & _trigrams(description)) / len(requested) if requested else 1.


def corroborates(probes, review, features, scores, audience, category_support, *, name=None):
    if (not probes.remaining or audience != "match" or scores[1] >= UNCERTAIN or features.get("missing_recipient")
            or features["denial"] or features["limited_claim"] or "detail_offering" in features
            or not supported(features)):
        return False
    overlap = coverage(review.subject, review.evidence)
    if overlap >= .5:
        # A substantially repeated phrase can be an incidental reference.
        return False
    raw = probes.score(f"Find {review.subject}.", review.evidence, RERANKER)
    if type(raw) is not float or not math.isfinite(raw):
        raise Unavailable("Invalid relevance measurement")
    limit = log_odds(.998)
    score = min(limit, max(-limit, raw))
    if not _passes(features, overlap, score, audience, category_support):
        return False
    # A separate speaker can inflate both length and trigram overlap. Keep
    # every model opinion fixed. Removing unrelated metadata may veto a
    # provisional match but can never promote it or spend another probe.
    if not features["assertion"]:
        from .discourse import attributable_claims
        from .membership_signals import detail
        attributable = attributable_claims(name, review.evidence, review.subject)
        if attributable:
            statement = " ".join(attributable)
            reduced = dict(features, detail=min(features["detail"], detail(statement)))
            overlap = coverage(review.subject, statement)
            return overlap < .5 and _passes(reduced, overlap, score, audience, category_support)
    return True


def _passes(features, overlap, score, audience, category_support):
    # Compare with the expected relevance of each class at this amount of
    # shared wording. A high relevance score by itself is insufficient.
    member = _MEMBER[0] + _MEMBER[1] * overlap
    other = _OTHER[0] + _OTHER[1] * overlap
    if member <= other or score <= (member + other) / 2:
        return False
    identity, use = identity_and_use(features)
    inputs = {
        **features, "identity": identity, "use": use, "minimum": min(identity, use), "maximum": max(identity, use),
        "direct": score, "novel": score * (1. - overlap), "overlap": overlap,
    }
    return verdict(features, calibrated(inputs, _WEIGHTS, _BIAS), audience, category_support) == "match"
