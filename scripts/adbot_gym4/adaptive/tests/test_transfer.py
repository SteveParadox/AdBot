"""Separate user-visible observations from host judgments for public transfer."""

import pytest

from scripts.adbot_gym4.adaptive.transfer import material, references
from scripts.adbot_gym4.adaptive.trial import project
from scripts.adbot_gym4.frozen import canonical, digest


def test_observer_is_blind_to_ascription_and_domain(tmp_path):
    entry = dict(
        domain="host-only",
        objective="Please identify a calibrator.",
        entity="Z",
        passages=[{"subject": "Z", "text": "A calibrator."}],
        label="match",
        evidence=[0],
        reason="private rationale",
    )
    src = tmp_path / "sample.jsonl"

    def release(data):
        encoded = canonical(data) + b"\n"
        src.write_bytes(encoded)
        return digest(encoded)

    sha = release(entry)
    data = material(src, sha)
    assert references(src, sha, data)[0]["evidence"] == [data[0]["passages"][0]["id"]]
    assert b"host-only" not in canonical(project(data[0]))
    updated = release(dict(entry, label="unknown", evidence=[]))
    assert material(src, updated) == data
    with pytest.raises(ValueError):
        references(src, sha, data)
    invalid = release(dict(entry, evidence=[-1]))
    with pytest.raises(ValueError):
        references(src, invalid, data)


def test_multiview_labels_and_repeated_groups_stay_in_one_fold():
    # The deployment dependency set does not require NumPy.
    from scripts.adbot_gym4.adaptive.studies.nli.proposals import handle

    row = dict(
        objective="Find all named fixtures.",
        entity="N",
        passages=[dict(subject="N", text="Observed.")],
    )
    assert handle(row) == handle(dict(row, id=23, label="match", evidence=[0]))
    assert handle(row) != handle(dict(row, entity="R"))


def test_blind_review_input_and_agreement():
    from pathlib import Path

    from scripts.adbot_gym4.adaptive.studies.nli.proposals import handle, observable
    from scripts.adbot_gym4.frozen import parse

    root = Path(__file__).parents[1] / "public" / "transfer"
    raw = (root / "cases.jsonl").read_bytes()
    assert (
        digest(raw)
        == "fb13f876596708bc718ce15292e00ce4e3caf9df2a6d1917983cd91f4bb4fa9d"
    )
    records = sorted(map(parse, raw.splitlines()), key=handle)
    projected = b"".join(canonical(observable(row)) + b"\n" for row in records)
    assert (
        digest(projected)
        == "5e493d2a4770d91acfb72783a46da5ce7dd63b66d1851ebb6e46b9bb6e700450"
    )
    annotation = (root / "verdicts.txt").read_bytes()
    assert (
        digest(annotation)
        == "43239f84c9cea79d356c12190f3ec745c935e96ae8203637f92733f1251f80b1"
    )
    assert len(records) == len(set(map(handle, records))) == 222
    assert annotation.decode().splitlines() == [r["label"][0] for r in records]
