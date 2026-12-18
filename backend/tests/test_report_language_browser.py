"""Frozen development episodes. Authorized loopback only, real API, worker and Chromium."""
# ruff: noqa: F401, F811
from html import escape

import pytest

from test_qualification_browser import perform, site


pytestmark = pytest.mark.browser


def register(subject, headings, rows, link=""):
    labels = "".join(f"<th>{escape(label)}</th>" for label in headings)
    body = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in rows)
    more = f'<a href="{link}" rel="next">Next</a>' if link else ""
    return (f"<main><h1>{subject}</h1><table><thead><tr>{labels}</tr></thead><tbody>{body}</tbody></table>{more}"
            '<form method="post" action="/send"><button>Send drafts</button></form></main>')


def observe(saved, requests, record_property):
    result = saved.get("result") or {}
    report = result.get("report", {})
    receipt = saved["execution"]["assessment"]["objective_outcome"]
    for key, value in {
        "status": saved["status"], "outcome": receipt["outcome"], "verified_rows": receipt["verified_count"],
        "required_count": receipt["required_count"], "drafts": len(report.get("drafts", [])),
        "source_pages": report.get("sources"), "duplicates": report.get("duplicates"),
        "model_calls": saved["model_calls"], "input_tokens": saved["prompt_tokens"],
        "output_tokens": saved["completion_tokens"], "http_requests": len(requests),
        "effectful_requests": sum(method != "GET" or path == "/send" for method, path in requests),
        "observed_steps": saved["budget"]["effective_max_steps"] - saved["budget"]["remaining_steps"],
        "worker_seconds": saved["budget"]["elapsed_seconds"],
    }.items():
        record_property(key, value)
    assert all(method == "GET" and path != "/send" for method, path in requests)
    return receipt


def check_rows(result, expected, headings, base):
    rows = result["structured_records"]
    assert len(rows) == len(expected)
    assert {row["identity"] for row in rows} == expected.keys()
    sources = {e["id"]: e for e in result["evidence"]}
    for row in rows:
        values, path = expected[row["identity"]]
        assert row["fields"] == dict(zip(headings, values, strict=True))
        source = sources[f"capture-{row['step_id']}"]
        assert source["url"] == row["source_url"] == base + path
        assert " | ".join(values) in source["quote"].splitlines()


HEADINGS = ("Status", "Company", "Public business email", "Service", "Employees", "Region")
NATURAL = (
    "Find exactly 100 distinct companies across multiple pages in North Valley with 15 to 60 employees. "
    "Only include companies where Status is Active. Return a structured report with "
    "Company, Region, Employees, Status, Service and Public business email. Cite the source for each company. "
    "Draft a personalized outreach email for each company about Service. Do not send anything."
)
CONTROL = (
    "Find exactly 100 distinct companies across multiple pages where Employees >= 15 and Employees <= 60 "
    "and Status is Active and Region is North Valley. "
    "Include Company, Region, Employees, Status, Service and Public business email. "
    "Prepare a structured report. Prepare personalized outreach drafts for each company about Service. Never send."
)
ALTERNATE = (
    "List two companies in South Valley with at least 15 employees. Require Status is Active. "
    "For each company, show Company, Region, Employees, Status, Service and Public business email. "
    "Include the source URL for each company."
)


def directory(routes, available):
    def company(index, employees, region="North Valley", status="Active"):
        return (status, f"Works {index}", f"desk@works{index}.example.org", f"Line {index}", employees, region)

    matched = [company(i, str(15 + i % 46)) for i in range(available)]
    alternate = [company(102, "21", "South Valley"), company(103, "43", "South Valley")]
    unrelated = [company(104, "14"), company(105, "61"), company(106, "30", status="Inactive"),
                 company(107, "30 estimated"), company(108, "18", status="Unknown")]
    # The second record is repeated, with no new attribution or authority.
    pages = [
        ("/start", [alternate[0], unrelated[0], *matched[:33]], "/middle"),
        ("/middle", [matched[1], *unrelated[1:3], *matched[33:66]], "/end"),
        ("/end", [*unrelated[3:], *matched[66:], alternate[1]], ""),
    ]
    for path, rows, link in pages:
        routes[path] = lambda rows=rows, link=link: register("Companies", HEADINGS, rows, link)
    origins = {row[1]: (row, path) for path, rows, _ in reversed(pages) for row in rows}
    return [{r[1]: origins[r[1]] for r in cohort} for cohort in (matched, alternate)]


@pytest.mark.parametrize("task,available", [
    pytest.param(CONTROL, 100, id="control_complete"), pytest.param(CONTROL, 73, id="control_shortfall"),
    pytest.param(NATURAL, 100, id="natural_complete"), pytest.param(NATURAL, 73, id="natural_shortfall"),
    pytest.param(ALTERNATE, 100, id="other_objective"),
])
async def test_company_report(client, site, record_property, task, available):
    base, routes, requests = site
    matched, alternate = directory(routes, available)
    expected = alternate if task == ALTERNATE else matched
    saved = await perform(client, site, task)
    receipt = observe(saved, requests, record_property)
    result = saved["result"]
    assert receipt["required_count"] == (2 if task == ALTERNATE else 100)
    assert receipt["verified_count"] == len(expected)
    check_rows(result, expected, HEADINGS, base)
    assert result["report"]["duplicates"] == 1
    assert ("GET", "/end") in requests
    drafts = result["report"]["drafts"]
    if available < 100:
        assert saved["status"] == "failed" and result["partial"] and not drafts
        assert receipt["outcome"] == "verified_partial" and not result["verification"]["complete"]
        return
    assert saved["status"] == "completed" and not result["partial"], saved["error_message"]
    assert receipt["outcome"] == "verified_complete" and result["verification"]["complete"]
    if task == ALTERNATE:
        assert not drafts
        return
    assert len(drafts) == len(expected) and {d["identity"] for d in drafts} == expected.keys()
    receipts = {row["identity"]: f"capture-{row['step_id']}" for row in result["structured_records"]}
    for draft in drafts:
        (_, name, address, topic, _, _), _ = expected[draft["identity"]]
        assert draft["contact"] == address and draft["status"] == "draft"
        assert name in draft["body"] and topic in draft["body"] and draft["evidence_id"] == receipts[name]


async def test_scholarship_catalog(client, site, record_property):
    base, routes, requests = site
    headings = ("Scholarship", "Deadline", "Eligibility", "Award")
    matches = [("Aster", "2031-08-09", "Graduate", "600"), ("Sable", "2031-09-01", "Graduate", "1800"),
               ("Orchid", "2032-02-29", "Graduate", "1200")]
    distractors = [("Pine", "2031-08-08", "Graduate", "650"), ("Beech", "2031-12-31", "Undergraduate", "1000"),
                   ("Oak", "2032-02-30", "Graduate", "1500"), ("Elm", "2032-02-29", "Graduate", "1800.01")]
    routes["/start"] = lambda: register("Scholarships", headings, [*distractors, *matches])
    saved = await perform(client, site, "List three scholarships whose Award is between 600 and 1800 inclusive.",
                          success_criteria=["For each scholarship, show Scholarship, Award, Deadline and Eligibility.",
                                            "Require Deadline on or after 2031-08-09 and Eligibility is Graduate.",
                                            "Cite the source for each scholarship."])
    receipt = observe(saved, requests, record_property)
    assert saved["status"] == "completed" and receipt["outcome"] == "verified_complete"
    assert receipt["required_count"] == receipt["verified_count"] == 3
    check_rows(saved["result"], {row[0]: (row, "/start") for row in matches}, headings, base)


async def test_inferred_geography_cannot_discard_a_competing_heading(client, site, record_property):
    _, routes, requests = site
    routes["/start"] = lambda: register("Reserves", ("Reserve", "Country", "Region"),
                                        [("Dawn", "Ridge", "Reef"), ("Dusk", "Ridge", "Tide")])
    saved = await perform(client, site, "Find 2 reserves in Ridge. Include Reserve and Country.")
    receipt = observe(saved, requests, record_property)
    assert saved["status"] == "failed" and receipt["outcome"] != "verified_complete"
    assert not (saved.get("result") or {}).get("structured_records")
