"""Paired evaluation statistics, not an automatic promotion decision."""
from dataclasses import dataclass
from statistics import mean, median

from .gym import evaluate


@dataclass(frozen=True)
class PairedStatistics:
    cases: int
    seeds: int
    mean_success_delta: float
    minimum_success_delta: float
    median_token_delta: float
    median_latency_delta_ms: float
    all_review_eligible: bool


def summarize(manifest, pairs):
    """Repeat distinct seeds; do not treat repeat observations as independent cases."""
    if not isinstance(pairs, tuple) or not 1 <= len(pairs) <= 30:
        raise ValueError("Expected one to thirty paired runs")
    reports = tuple(evaluate(manifest, b, c) for b, c in pairs)
    if len({r.seed for r in reports}) != len(reports):
        raise ValueError("Duplicate seed")
    if len({(r.baseline_config, r.candidate_config) for r in reports}) != 1:
        raise ValueError("Incompatible configuration snapshots")
    deltas = [(len(r.improved_ids) - len(r.regressed_ids)) / r.cases for r in reports]
    # Repeated seeds share fixtures; no independence assumption or p-value.
    return PairedStatistics(reports[0].cases, len(reports), mean(deltas), min(deltas),
                            median(r.token_delta for r in reports),
                            median(r.latency_delta_ms for r in reports),
                            all(r.eligible_for_review for r in reports))
