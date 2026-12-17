"""Offline fixture assertions for already-authorized research outputs only."""
from dataclasses import dataclass

from .contracts import SkillCandidate, SkillValidation


@dataclass(frozen=True)
class OutputFixture:
    fixture_id: str
    expected: tuple[tuple[str, str], ...]
    actual: tuple[tuple[str, str], ...]
    evidence_verified: bool

    def __post_init__(self):
        if (not isinstance(self.fixture_id, str) or not self.fixture_id.strip()
                or type(self.evidence_verified) is not bool):
            raise ValueError("Invalid fixture identity or evidence flag")
        for values in (self.expected, self.actual):
            if (not isinstance(values, tuple) or len(values) > 100
                    or any(not isinstance(pair, tuple) or len(pair) != 2
                           or any(not isinstance(value, str) or len(value) > 4000 for value in pair)
                           or not pair[0].strip() for pair in values)
                    or len({pair[0] for pair in values}) != len(values)):
                raise ValueError("Invalid structured fixture output")
        if not self.expected:
            raise ValueError("Fixture requires expected output")

    def passed(self) -> bool:
        return self.evidence_verified and dict(self.expected) == dict(self.actual)


def validate_output_fixtures(candidate: SkillCandidate, fixtures: tuple[OutputFixture, ...],
                             expected_ids: tuple[str, ...]) -> SkillValidation:
    """Build a review artifact without running, approving or activating skills."""
    if (not isinstance(candidate, SkillCandidate)
            or not isinstance(fixtures, tuple) or not 1 <= len(fixtures) <= 1000
            or any(not isinstance(item, OutputFixture) for item in fixtures)
            or not isinstance(expected_ids, tuple)
            or any(not isinstance(key, str) or not key.strip() for key in expected_ids)):
        raise ValueError("Invalid fixture suite")
    ids = {fixture.fixture_id for fixture in fixtures}
    if len(ids) != len(fixtures) or len(ids) != len(expected_ids) or ids != set(expected_ids):
        raise ValueError("Fixture manifest mismatch")
    return SkillValidation(candidate.skill_id, candidate.version, len(fixtures),
                           sum(not fixture.passed() for fixture in fixtures),
                           all(fixture.evidence_verified for fixture in fixtures),
                           candidate.workspace_id, candidate.content_digest())


def validate_projection(candidate, fields):
    """Run the server's fixed acceptance cases, never requester-provided scores."""
    import json
    from .projection import project

    def scenario(name, *, duplicate=False, wrong_url=False, unverified=False, changed=False):
        url = "https://fixture.invalid/list"
        cells = [f"field {i}: 001.50" for i in range(len(fields))]
        row = {"fields": dict(zip(fields, cells)), "source_url": url, "step_id": 1}
        evidence = {"id": "capture-1", "step_id": 1, "url": url + ("/other" if wrong_url else ""),
                    "quote": " | ".join(cells), "verification_status": "verified"}
        if changed:
            row["fields"][fields[0]] += "0"
        result = {"structured_records": [row, row] if duplicate else [row], "evidence": [evidence],
                  "verification": {"complete": not unverified, "checks": [{"met": True, "evidence_ids": ["capture-1"]}]}}
        reject = wrong_url or unverified or changed
        expected = "rejected" if reject else json.dumps({
            "columns": list(fields), "source_rows": 2 if duplicate else 1, "distinct_rows": 1,
            "rows": [{"values": cells, "evidence_ids": ["capture-1"], "record_indices": [0, 1] if duplicate else [0]}],
        }, sort_keys=True)
        try:
            actual = json.dumps(project(result, fields).model_dump(), sort_keys=True)
        except ValueError:
            actual = "rejected"
        return OutputFixture(name, (("result", expected),), (("result", actual),), expected == actual)

    fixtures = (scenario("columns"), scenario("duplicate", duplicate=True), scenario("binding", wrong_url=True),
                scenario("partial", unverified=True), scenario("changed", changed=True))
    return validate_output_fixtures(candidate, fixtures, ("columns", "duplicate", "binding", "partial", "changed"))
