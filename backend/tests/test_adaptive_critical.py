"""Public development checks from the independent adversarial review.

Repeated changes to spelling, order or one bound probe the same mechanism.
These are fixture regressions and have no place in a final estimate of accuracy.
"""

from pathlib import Path
import json

import pytest

from app.agent.adaptive.adjudication import review, verify_review
from app.agent.adaptive.evidence import Passage
from app.agent.adaptive.logic import Status
from app.agent.adaptive.requirements import compile_request

_ROWS = [
    json.loads(r) for r in (Path(__file__).with_name("fixtures") / "adaptive_critical.jsonl").read_text().splitlines()
]
_CODE = {Status.SUPPORTED: "Y", Status.CONTRADICTED: "N", Status.UNKNOWN: "?", Status.CONFLICT: "X"}


def material(row):
    actor, clock = row["entity"], row["now"]
    observations = []
    value = row["facts"]
    for i, fact in enumerate(value if isinstance(value, list) else [value]):
        record = {"subject": actor, "source": f"https://s{i}.invalid/record", "observed_at": clock - 50}
        record.update({"text": fact} if isinstance(fact, str) else fact)
        if "replace" in record:
            record["supersedes"] = observations[record.pop("replace")].reference
        observations.append(Passage(**record))
    return (compile_request(row["goal"]), actor, observations), clock


@pytest.mark.parametrize("row", _ROWS, ids=lambda r: r["name"])
def test_challenge(row):
    args, now = material(row)
    judged = review(*args, now=now)
    assert _CODE[judged.decision.status] in row["expected"], row["note"]
    assert verify_review(*args, judged, now=now)
    for c in judged.controls:
        assert c.expected == c.observed


_INQUIRIES = [
    json.loads(line)
    for line in (Path(__file__).parent / "fixtures" / "adaptive_questions.jsonl").read_text().splitlines()
]


@pytest.mark.parametrize("case", _INQUIRIES, ids=[r["code"] for r in _INQUIRIES])
def test_reviewers_questions(case):
    spec = compile_request(case["request"])
    rows = []
    for i, item in enumerate(case["observations"]):
        data = {"text": item} if isinstance(item, str) else item
        rows.append(Passage(**({"subject": case["entity"], "source": f"x{i}"} | data)))
    expected = case["expected"].split("|")
    for study in (rows, rows[::-1]) if len(rows) > 1 else (rows,):
        judgment = review(spec, case["entity"], study, now=case["now"])
        assert judgment.decision.status.value in expected, case["reason"]
        assert verify_review(spec, case["entity"], study, judgment, now=case["now"])
