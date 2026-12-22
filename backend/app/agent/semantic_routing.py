"""Bounded lexical-semantic hints for read-only information requests.

These are advisory scores, not calibrated probabilities or permission grants.
Ambiguous or potentially side-effecting objectives retain their existing route.
"""
import re

_PATTERNS = {
    "research": (
        (r"^\s*(?:please\s+)?(?:suggest|recommend)\b", 4),
        (r"\b(?:help me choose|looking for|what would you suggest|what should i use|which .+ should i (?:use|choose))\b", 4),
        (r"\b(?:alternatives to|options for|suitable for|pros and cons of)\b", 2),
        (r"\b(?:evidence|sources|recommendations|reviews)\b", 1),
    ),
    "comparison": (
        (r"\b(?:how .+ (?:stack up|differ) (?:against|from)|how does .+ compare (?:to|with))\b", 4),
        (r"\b(?:trade.offs|differences|pros and cons)\b", 2),
    ),
    "informational": (
        (r"^\s*(?:please\s+)?(?:give|show|find|get|write|draft)\s+(?:me\s+)?(?:a\s+|an\s+)?(?:prompt(?:s|to|for)?|template|example)\b", 4),
        (r"^\s*(?:please\s+)?(?:i want to know|i would like to know|could you explain|can you explain|help me understand)\b", 4),
        (r"\b(?:meaning of|definition of|overview of)\b", 2),
    ),
}
# A deliberately conservative abstention list. This is not the action policy.
_MUTATION = re.compile(
    r"\b(?:click|fill|submit|send|register|sign\s+up|log\s+in|login|purchase|buy|pay|"
    r"delete|remove|upload|download|install|execute|run|publish|post|edit|update|"
    r"modify|change|schedule|book|cancel|follow|like|share|"
    r"credentials?|passwords?|accounts?)\b", re.I
)
# Metric names alone are ordinary research topics. Keep operational requests
# out of the read-only budget, including instructions after a research prompt.
_METRIC_ACTION = re.compile(
    r"(?:^|[.,!?;:]|\b(?:please|you|and|then|also|must|now))\s*"
    r"\b(?:generate|drive|deliver|create|boost|increase|inflate|simulate|produce)\s+"
    r"(?:[\w,.-]+\s+){0,5}(?:impressions?|traffic|engagement)\b", re.I,
)
_COMPLEX = re.compile(r"\b(?:then|afterwards|finally|every|all|exhaustive|entire)\b", re.I)


def semantic_hint(objective):
    text = " ".join(objective.split())
    if not text or len(text) > 600 or not read_only_candidate(text) or _COMPLEX.search(text):
        return {"category": None, "scores": {}, "ambiguous": True}
    scores = {category: sum(weight for pattern, weight in patterns if re.search(pattern, text, re.I))
              for category, patterns in _PATTERNS.items()}
    ranked = sorted(scores, key=scores.get, reverse=True)
    best, second = ranked[:2]
    ambiguous = scores[best] < 4 or scores[best] - scores[second] < 2
    return {"category": None if ambiguous else best, "scores": scores, "ambiguous": ambiguous}


def read_only_candidate(objective):
    """For adaptive budgets only; does not authorize browser activity."""
    # "I would like to know" is an informational idiom, not a like action.
    text = re.sub(r"\bi would like to know\b", "i want to know", objective, flags=re.I)
    return not (_MUTATION.search(text) or _METRIC_ACTION.search(text))
