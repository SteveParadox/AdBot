"""Bounded semantic scoring of a concrete description.

The frozen coefficients are calibrated from catalog-separated examples.
They have no feature for an entity, term, category, site, or data source.
See docs/intelligence/stage4/semantics/calibration-v2/ for the estimator.
"""

import math

# Columns are different offering, unresolved and member respectively.
_WEIGHTS = {
    "assertion": (-0.432785634, -0.189058074, 0.621843708),
    "scope_gap": (0.435507146, -0.034412087, -0.401095059),
    "denial": (0.785020169, -0.566955622, -0.218064547),
    "limited_claim": (1.219030231, -0.257585394, -0.961444837),
    "detail": (0.499173285, -3.516486626, 3.017313342),
    "promotional": (-1.684912284, 2.828544192, -1.143631908),
    "example": (-0.083589289, 0.011117475, 0.072471813),
    "offering": (-0.092815079, -0.041840544, 0.134655622),
    "function": (-0.12813863, -0.041273445, 0.169412074),
    "reverse": (-0.257737983, 0.232903181, 0.024834802),
    "role_contradiction": (0.043953821, -0.022826169, -0.021127652),
    "role_entailment": (-0.072548185, -0.109983987, 0.182532172),
    "role_neutral": (-0.033473636, 0.042012965, -0.00853933),
    "related_contradiction": (0.118629105, -0.030996824, -0.087632281),
    "related_entailment": (-0.026233495, -0.090748002, 0.116981497),
    "related_neutral": (-0.028840148, 0.080202058, -0.051361911),
}
_BIAS = (-2.555147059, 7.41868299, -4.863535932)


def log_odds(signal: float) -> float:
    # Limit any one observation, including saturated quantized logits.
    p = min(.998, max(.002, signal))
    return math.log(p / (1 - p))


def distribution(features: dict[str, float]) -> tuple[float, ...]:
    logits = [
        bias + math.fsum(values[i] * features[key] for key, values in _WEIGHTS.items())
        for i, bias in enumerate(_BIAS)
    ]
    scores = [math.exp(x - max(logits)) for x in logits]
    return tuple(x / sum(scores) for x in scores)


def verdict(features, scores, audience="match", category_support=False):
    """Reject ungrounded proposals even when the category frame scores high."""
    different, unresolved, member = scores
    if unresolved >= .45:
        if category_support and different < .10:
            return "match"
        return "unknown"
    # Require functional evidence from the primary model or joint support
    # for both the relationship and the object's own role from the second.
    # A topical match can otherwise outweigh a poor fit to both questions.
    role = min(features["role_entailment"], features["related_entailment"])
    if not features["assertion"] and max(features["function"], role) < log_odds(.015):
        return "nonmatch"
    if member >= .55:
        if audience != "match":
            return "unknown"
        return "match"
    return "nonmatch" if different >= member else "unknown"
