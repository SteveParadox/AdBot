"""Bounded semantic scoring of a concrete description.

The frozen coefficients are calibrated from catalog-separated examples.
They have no feature for an entity, term, category, site, or data source.
See docs/intelligence/stage4/semantics/calibration-v3/ for the estimator.
"""

import math

# Columns are different offering, unresolved and member respectively.
_WEIGHTS = {
    "assertion": (-0.542179191, -0.150380296, 0.692559487),
    "scope_gap": (0.423741954, -0.048995809, -0.374746145),
    "denial": (0.226471901, -0.412977952, 0.18650605),
    "limited_claim": (0.919628601, -0.267224413, -0.652404188),
    "detail": (0.476176982, -2.446787533, 1.970610551),
    "promotional": (-1.657298949, 2.721200852, -1.063901904),
    "offering": (-0.081902869, -0.059922567, 0.141825436),
    "function": (-0.109831702, -0.025959942, 0.135791645),
    "role_contradiction": (0.038329974, -0.040811735, 0.002481761),
    "role_entailment": (0.010996098, -0.173068983, 0.162072885),
    "role_neutral": (-0.045614778, 0.078472619, -0.03285784),
    "reverse_contradiction": (0.087249354, -0.0320906, -0.055158753),
    "reverse_entailment": (-0.16509536, 0.187122664, -0.022027304),
    "reverse_neutral": (-0.043212713, -0.012915867, 0.056128579),
    "suffix_contradiction": (0.038616561, 0.01366741, -0.052283972),
    "suffix_entailment": (-0.037071036, -0.03045153, 0.067522566),
    "suffix_neutral": (-0.037921086, 0.001958936, 0.03596215),
    "focus_contradiction": (0.086975615, -0.086821482, -0.000154133),
    "focus_entailment": (-0.025555115, -0.048126424, 0.073681539),
    "focus_neutral": (-0.075678623, 0.11086751, -0.035188887),
}
_BIAS = (-1.47379693, 4.721469719, -3.24767279)
UNCERTAIN = .55


def log_odds(signal: float) -> float:
    # Limit any one observation, including saturated quantized logits.
    p = min(.998, max(.002, signal))
    return math.log(p / (1 - p))


def calibrated(features, weights, intercept):
    logits = [
        bias + math.fsum(values[i] * features[key] for key, values in weights.items())
        for i, bias in enumerate(intercept)
    ]
    scores = [math.exp(x - max(logits)) for x in logits]
    return tuple(x / sum(scores) for x in scores)


def distribution(features: dict[str, float]) -> tuple[float, ...]:
    return calibrated(features, _WEIGHTS, _BIAS)


def identity_and_use(features):
    return (max(features["offering"], features["role_entailment"]),
            max(features["function"], features["suffix_entailment"]))


def supported(features):
    return bool(features["assertion"] or min(identity_and_use(features)) >= log_odds(.03))


def verdict(features, scores, audience="match", category_support=False):
    """Reject ungrounded proposals even when the category frame scores high."""
    if features.get("missing_recipient"):
        return "unknown"
    different, unresolved, member = scores
    if unresolved >= UNCERTAIN:
        if category_support and different < .10:
            return "match"
        return "unknown"
    # Require some evidence both for the full identity and for the
    # function. A shared attribute cannot on its own satisfy both tests.
    if not supported(features):
        decision = "nonmatch"
    elif member >= .55:
        decision = "match" if audience == "match" else "unknown"
    else:
        decision = "nonmatch" if different >= member else "unknown"

    if "detail_offering" not in features:
        return decision
    # An explicit alternate identity and an incidental use can outweigh
    # the actual capability in a long description. Require the supporting
    # claims to stand on their own. Never promote from a fragment.
    offered, usable = features["detail_offering"], features["detail_function"]
    if decision == "match":
        if max(offered, usable) < 0:
            return "nonmatch"
        if offered < 0 or max(usable, features["function"]) < log_odds(.10):
            return "unknown"
    if decision == "nonmatch" and min(offered, usable) >= 0:
        return "unknown"
    return decision
