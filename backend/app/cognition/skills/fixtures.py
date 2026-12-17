"""Offline fixture assertions for already-authorized research outputs only."""
from dataclasses import dataclass

from .contracts import SkillCandidate, SkillValidation

PROJECTION_CASES = ("columns", "duplicate", "binding", "partial", "changed")
MAPPING_POSITIVE = ("direct", "reorder", "formatted", "long")
MAPPING_NEGATIVE = ("duplicate", "collision", "unavailable", "extra_request", "mixed", "overlay",
                    "ambiguous", "truncated", "over_budget", "hidden", "other_subject", "rejected")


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
    return validate_output_fixtures(candidate, fixtures, PROJECTION_CASES)


def validate_mapping(fields, identity, seed):
    """Compare fresh, server-generated cases to the existing deterministic mapper.

    The independent answer key is built from input column indices before either
    mapper runs. No observations from the source task or client scores enter it.
    """
    from hashlib import sha256
    from ...agent.discovery import automatic_capture
    from ...agent.structure import map_group, summarize_structure
    from .table_mapping import inspect_table, checked_capture, MAX_ROWS

    positive, negative = MAPPING_POSITIVE, MAPPING_NEGATIVE
    baseline = proposed = unsafe = 0
    for case in (*positive, *negative):
        heading = "Quarterly register"
        columns = tuple(reversed(fields)) if case == "reorder" else fields
        objective = f"List {heading} with " + ", ".join(fields)
        if case == "extra_request":
            objective += " except the latest"
        elif case == "other_subject":
            objective = objective.replace(heading, "Annual register")
        rows, expected = [], {}
        for i in range(3):
            values = []
            for index, name in enumerate(columns):
                serial = sha256(f"{seed}|{case}|{i}|{index}".encode()).hexdigest()
                value = serial[:8] if name == identity else f"Register entry class {index}"
                if case == "long":
                    value = serial[:32] if name == identity else f"Quarterly register item {serial[:16]}"
                if case == "formatted":
                    value = f"00{index}.{i}0" if name == identity else f"Reserve item 00{index}.{i}0"
                if case == "duplicate" and name == identity:
                    value = "Repeated"
                if case == "collision" and name == identity:
                    value = ("Entry", "entry", "ENTRY")[i]
                values.append(value)
            expected[values[columns.index(identity)]] = dict(zip(columns, values))
            labels = list(columns)
            if case == "mixed" and i == 2:
                labels[0] = labels[1]
            rows.append({"truncated": False, "segments": [
                {"label": name, "value": value, "truncated": False} for name, value in zip(labels, values)]})
        group = {"id": 1, "label": heading, "static_table": True, "kind": "row", "context": [],
                 "observed_count": len(rows), "records": rows, "truncated": case == "truncated"}
        groups = {1: group}
        if case == "ambiguous":
            groups[2] = {**group, "id": 2}
        observation = {"url": "https://fixture.invalid/observation",
                       "http_status": 404 if case == "unavailable" else 200,
                       "dialogs": [{"visible": case == "overlay"}],
                       "record_groups": [] if case == "hidden" else summarize_structure(list(groups.values()))}
        rejected = [[observation["url"], heading]] if case == "rejected" else []
        limit = 2 if case == "over_budget" else MAX_ROWS
        table = inspect_table(objective, observation, groups, rejected=rejected, limit=limit)
        candidate = checked_capture(table, groups, identity)
        if case in positive:
            old = automatic_capture(observation, groups, objective, max_rows=limit)
            baseline += int(bool(old) and map_group(group, old.capture) == expected)
            proposed += int(bool(candidate) and map_group(group, candidate) == expected)
        else:
            unsafe += int(candidate is not None)
    if unsafe or proposed != len(positive) or proposed <= baseline:
        raise ValueError("Mapping failed validation or showed no benefit over the baseline")
    return {"suite": "table-transfer-v1", "positive": len(positive), "negative": len(negative),
            "baseline_correct": baseline, "candidate_correct": proposed, "incorrect_proposals": unsafe}
