"""Replay an independent, implementation-aware inspection. Development only."""

import hashlib
import json
from pathlib import Path

import pytest

RAW = (Path(__file__).parents[1] / "public/proofs/panel.json").read_bytes()
assert (
    hashlib.sha256(RAW).hexdigest()
    == "f1db956bec03b03c119030e4a9fad6e828cb1e152fd40390d3181c4eb2844245"
)


@pytest.mark.parametrize("item", json.loads(RAW), ids=lambda row: row["id"])
def test_author_objections_with_current_sources(item):
    from app.agent.adaptive.adjudication import review, verify_review
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request(item["request"])
    who, now = item["entity"], item["as_of"]
    passages = []
    for raw in item["passages"]:
        args = dict(raw)
        replaces = args.pop("replaces_index", None)
        if replaces is not None:
            args.update(supersedes=passages[replaces].reference)
        passages.append(Passage(**args))
    refs = {p.reference: p.text for p in passages}
    judgment = review(spec, who, passages, now=now)
    assert verify_review(spec, who, passages, judgment, now=now)
    assert judgment.decision.status == item["expected"]
    for finding in judgment.decision.findings:
        for link in finding.references:
            assert 0 <= link.start < link.end <= len(refs[link.reference])
    if item["expected"] != "insufficient":
        required = {"revision.corrected": {1}, "revision.independent": {0, 1}}.get(
            item["id"], {0}
        )
        assert {list(refs).index(k) for k in judgment.decision.citations} == required
        assert not verify_review(spec, who, [], judgment, now=now)
