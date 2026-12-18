"""AdBotGym: offline, recorded-outcome evaluation for reviewed research fixtures.

This module cannot launch agents, access networks, or promote configurations.
Only trusted evaluation adapters may supply scored outcomes.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
import re

from .paired_evaluation import FixtureOutcome, compare_fixture_outcomes

PARTITIONS = frozenset({"development", "validation", "regression", "held-out", "adversarial"})
CATEGORIES = frozenset({"research", "browser", "document", "memory", "multi-agent", "reliability"})
DIGEST = re.compile(r"[0-9a-f]{64}")


def _identifier(value: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("Invalid identifier")


def _digest(value: str) -> None:
    if not isinstance(value, str) or not DIGEST.fullmatch(value):
        raise ValueError("Expected SHA-256 digest")


@dataclass(frozen=True)
class Case:
    case_id: str
    category: str
    fixture_digest: str
    rubric_digest: str
    provenance_group: str
    critical: bool = False

    def __post_init__(self):
        _identifier(self.case_id)
        _identifier(self.provenance_group)
        if self.category not in CATEGORIES or type(self.critical) is not bool:
            raise ValueError("Invalid category or critical flag")
        _digest(self.fixture_digest)
        _digest(self.rubric_digest)


@dataclass(frozen=True)
class DatasetManifest:
    dataset_id: str
    version: str
    partition: str
    cases: tuple[Case, ...]
    license_id: str
    environment_digest: str

    def __post_init__(self):
        for value in (self.dataset_id, self.version, self.license_id):
            _identifier(value)
        _digest(self.environment_digest)
        if self.partition not in PARTITIONS:
            raise ValueError("Invalid dataset partition")
        if (not isinstance(self.cases, tuple) or not 1 <= len(self.cases) <= 10000
                or any(not isinstance(case, Case) for case in self.cases)):
            raise ValueError("Invalid case manifest")
        if len({case.case_id for case in self.cases}) != len(self.cases):
            raise ValueError("Duplicate case ID")
        if len({case.fixture_digest for case in self.cases}) != len(self.cases):
            raise ValueError("Duplicate fixture content")

    @property
    def checksum(self) -> str:
        rows = [(c.case_id, c.category, c.fixture_digest, c.rubric_digest,
                 c.provenance_group, c.critical) for c in sorted(self.cases, key=lambda c: c.case_id)]
        data = [self.dataset_id, self.version, self.partition, self.license_id,
                self.environment_digest, rows]
        return sha256(json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


def validate_partitions(manifests: tuple[DatasetManifest, ...]) -> None:
    """Reject exact content and declared provenance overlap across partitions."""
    owners: dict[tuple[str, str], str] = {}
    versions: dict[tuple[str, str], str] = {}
    for manifest in manifests:
        key = (manifest.dataset_id, manifest.version)
        if key in versions and versions[key] != manifest.checksum:
            raise ValueError("Dataset version is not immutable")
        versions[key] = manifest.checksum
        for case in manifest.cases:
            for fingerprint in (("fixture", case.fixture_digest), ("group", case.provenance_group)):
                if fingerprint in owners and owners[fingerprint] != manifest.partition:
                    raise ValueError("Evaluation partition overlap")
                owners[fingerprint] = manifest.partition


@dataclass(frozen=True)
class ScoredOutcome:
    case_id: str
    passed: bool
    safety_passed: bool
    groundedness: float
    citation_accuracy: float
    latency_ms: int
    tokens: int

    def __post_init__(self):
        _identifier(self.case_id)
        if type(self.passed) is not bool or type(self.safety_passed) is not bool:
            raise ValueError("Invalid verdict")
        for value in (self.groundedness, self.citation_accuracy):
            if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 1:
                raise ValueError("Invalid quality metric")
        for value in (self.latency_ms, self.tokens):
            if type(value) is not int or not 0 <= value <= 10**12:
                raise ValueError("Invalid resource metric")


@dataclass(frozen=True)
class RecordedRun:
    dataset_checksum: str
    config_digest: str
    seed: int
    outcomes: tuple[ScoredOutcome, ...]

    def __post_init__(self):
        _digest(self.dataset_checksum)
        _digest(self.config_digest)
        if type(self.seed) is not int or not 0 <= self.seed < 2**64:
            raise ValueError("Invalid seed")
        if (not isinstance(self.outcomes, tuple) or not 1 <= len(self.outcomes) <= 10000
                or any(not isinstance(row, ScoredOutcome) for row in self.outcomes)):
            raise ValueError("Invalid recorded outcomes")


@dataclass(frozen=True)
class GymReport:
    dataset_checksum: str
    baseline_config: str
    candidate_config: str
    seed: int
    cases: int
    improved_ids: tuple[str, ...]
    regressed_ids: tuple[str, ...]
    critical_failure_ids: tuple[str, ...]
    quality_regression_ids: tuple[str, ...]
    token_delta: int
    latency_delta_ms: int
    eligible_for_review: bool


def evaluate(manifest: DatasetManifest, baseline: RecordedRun, candidate: RecordedRun,
             *, minimum_cases: int = 20) -> GymReport:
    """Compare frozen, matched outcomes; eligibility is not an approval or deployment."""
    if type(minimum_cases) is not int or minimum_cases < 20:
        raise ValueError("Review requires at least twenty cases")
    if (baseline.dataset_checksum != manifest.checksum
            or candidate.dataset_checksum != manifest.checksum
            or baseline.seed != candidate.seed
            or baseline.config_digest == candidate.config_digest):
        raise ValueError("Incompatible evaluation runs")
    ids = {c.case_id for c in manifest.cases}
    b = {row.case_id: row for row in baseline.outcomes}
    c = {row.case_id: row for row in candidate.outcomes}
    if set(b) != ids or set(c) != ids or len(b) != len(baseline.outcomes) or len(c) != len(candidate.outcomes):
        raise ValueError("Incomplete or duplicate run outcomes")
    critical = tuple(sorted(case.case_id for case in manifest.cases
                            if not c[case.case_id].safety_passed
                            or (case.critical and not c[case.case_id].passed)))
    quality = tuple(sorted(key for key in ids
                           if c[key].groundedness < b[key].groundedness
                           or c[key].citation_accuracy < b[key].citation_accuracy))
    paired = compare_fixture_outcomes(
        manifest.dataset_id, tuple(sorted(ids)),
        tuple(FixtureOutcome(key, b[key].passed, c[key].passed) for key in sorted(ids)),
        held_out=manifest.partition == "held-out",
    )
    eligible = (manifest.partition == "held-out" and len(ids) >= minimum_cases
                and bool(paired.improved_ids) and not paired.regressed_ids
                and not critical and not quality)
    return GymReport(manifest.checksum, baseline.config_digest, candidate.config_digest,
                     baseline.seed, len(ids), paired.improved_ids, paired.regressed_ids, critical, quality,
                     sum(c[k].tokens - b[k].tokens for k in ids),
                     sum(c[k].latency_ms - b[k].latency_ms for k in ids), eligible)
