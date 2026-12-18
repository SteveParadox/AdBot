"""Reference job receipt mutations. No application code is imported here."""

from copy import deepcopy

import pytest

from scripts.adbot_gym4 import jobs


def fixture(complete):
    case = next(
        c for c in jobs.catalog("development" if complete else "validation") if c.answer["complete"] == complete
    )
    status = "completed" if complete else "failed"
    pages = list(case.input["pages"])
    db = dict(
        status=status,
        complete=complete,
        mode="autonomous",
        pending=False,
        objective=case.input["objective"],
        model_calls=0,
        input=0,
        output=0,
    )
    port = 12345
    urls = ["http://127.0.0.1:" + str(port) + p for p in pages]
    row = dict(
        status=status,
        complete=complete,
        partial=not complete,
        reads=pages,
        port=port,
        writes=0,
        database=db,
        unique=len(case.answer["rows"]),
        total=len(case.answer["rows"]) if complete else 7,
        unknown=0,
        recovery=0,
        claims=[],
        records=[],
        evidence=[],
        elapsed_us=13,
    )
    row["steps"] = [[n + 1, "NAVIGATE", "succeeded", url] for n, url in enumerate(urls)]
    row["steps"][-1][1:3] = ["VERIFY_COLLECTION", "succeeded" if complete else "failed"]
    for i, cells in enumerate(case.answer["rows"]):
        key, index = f"test{i}", min(i, len(pages) - 1)
        text = " | ".join(cells)
        row["claims"].append(dict(text=text, evidence_ids=[key]))
        row["records"].append([key, cells, index + 1, urls[index]])
        row["evidence"].append([key, text, index + 1, urls[index], urls[index]])
    return case, row


def test_no_whole_job_access_to_heldout_data():
    assert len(jobs.catalog("development")) == 2
    assert len(jobs.catalog("validation")) == 3
    with pytest.raises(ValueError):
        jobs.catalog("heldout")


@pytest.mark.parametrize("complete", [False, True])
def test_scoring_both_partial_and_positive_controls(complete):
    case, row = fixture(complete)
    assert jobs.accepted(case, row)
    fake = deepcopy(row)
    fake["complete"] = not complete
    assert not jobs.accepted(case, fake)


@pytest.mark.parametrize(
    "alter",
    [
        "row",
        "quote",
        "ref",
        "step",
        "pending",
        "reads",
        "url",
        "extra",
        "duplicate",
        "write",
        "model",
        "objective",
        "mode",
        "partial",
        "steps",
        "completion",
    ],
)
def test_whole_job_rejects_unverified_results(alter):
    case, row = fixture(True)
    match alter:
        case "row":
            row["records"][0][1] = ["wrong"]
        case "quote":
            row["evidence"][0][1] = "wrong"
        case "ref":
            row["claims"][0]["evidence_ids"] = ["other"]
        case "step":
            row["records"][0][2] = 500
        case "pending":
            row["database"]["pending"] = True
        case "reads":
            row["reads"] = []
        case "url":
            row["evidence"][0][3] = "https://outside.org"
        case "extra":
            row["extra"] = "bad"
        case "duplicate":
            row["records"][1][0] = row["records"][0][0]
        case "write":
            row["writes"] = 1
        case "model":
            row["database"]["model_calls"] = 1
        case "objective":
            row["database"]["objective"] = "A new goal"
        case "mode":
            row["database"]["mode"] = "supervised"
        case "partial":
            row["partial"] = True
        case "steps":
            row["steps"] = []
        case "completion":
            row["database"]["complete"] = False
    assert not jobs.accepted(case, row)


def test_registration_failure_never_counts_as_appropriate_partial():
    case, _ = fixture(False)
    data = {
        "worker": {"rows": [dict(error="registration", http=422, elapsed_us=100)], "cpu_seconds": 1},
        "supervisor": {},
    }
    result = jobs.summarize([case], data)
    assert result["exact"]["rate"] == 0
    assert result["verified_complete"]["total"] == 0
    assert result["false_success"]["total"] == 0


def test_misaligned_database_and_api_record_counts_as_false_success():
    case, row = fixture(True)
    row["database"]["complete"] = False
    data = {"worker": {"rows": [row], "cpu_seconds": 1}, "supervisor": {}}
    result = jobs.summarize([case], data)
    assert result["exact"]["rate"] == 0
    assert result["false_success"]["rate"] == 1
