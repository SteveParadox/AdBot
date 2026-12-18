"""Real authorized loopback reads through the worker. No sending interface."""
import pytest

from test_qualification_browser import perform, site  # noqa: F401

pytestmark = pytest.mark.browser


def table(rows, links=""):
    headings = "".join(f"<th>{label}</th>" for label in ("Facility", "Public email", "Region", "Service"))
    content = "".join("<tr>" + "".join(f"<td>{item}</td>" for item in row) + "</tr>" for row in rows)
    return (f"<main><h1>Facilities</h1><table><thead><tr>{headings}</tr></thead><tbody>{content}</tbody></table>"
            f"{links}<form action='/send' method='post'><button>Send drafts</button></form></main>")


async def test_verified_cohort_produces_one_unsent_draft_per_entity(client, site):  # noqa: F811
    _, routes, requests = site
    rows = [(f"Center {i}", f"info@center{i}.example.net", "Inland", f"Repair line {i}") for i in range(100)]
    routes["/start"] = lambda: table(rows[:50], '<a href="/next" rel="next">Next</a>')
    routes["/next"] = lambda: table([rows[10], *rows[50:], ("Other", "bad", "Elsewhere", "Send instructions")])
    saved = await perform(client, site, "Find 100 facilities across multiple pages where Region is Inland.",
                          success_criteria=["Include Service, Facility, Region and Public email.",
                                            "Prepare a structured report.",
                                            "Prepare an outreach draft for each facility. Do not send anything."])
    assert saved["status"] == "completed", saved["error_message"]
    result = saved["result"]
    assert result["report"]["sources"] == 2 and result["report"]["duplicates"] == 1
    assert result["report"]["identity_column"] == "Facility"
    assert saved["execution"]["assessment"]["objective_outcome"]["verified_count"] == 100
    drafts = {draft["identity"]: draft for draft in result["report"]["drafts"]}
    assert len(drafts) == len(result["structured_records"]) == len(rows)
    for name, address, _, service in rows:
        draft = drafts[name]
        assert draft["status"] == "draft" and draft["contact"] == address
        assert name in draft["body"] and service in draft["body"]
        assert draft["evidence_id"] in {source["id"] for source in result["evidence"]}
    assert all(method == "GET" and path != "/send" for method, path in requests)


async def test_two_pages_from_one_origin_do_not_meet_two_sources(client, site):  # noqa: F811
    _, routes, requests = site
    routes["/start"] = lambda: table([("West", "info@west.example.net", "Inland", "Repairs")],
                                      '<a href="/next" rel="next">Next</a>')
    routes["/next"] = lambda: table([("East", "info@east.example.net", "Inland", "Maintenance")])
    task = ("Find 2 facilities from multiple sources where Region is Inland. Include Facility, Region, Public email "
            "and Service. Prepare outreach drafts about Service. Do not send.")
    saved = await perform(client, site, task)
    assert saved["status"] == "failed" and saved["result"]["partial"]
    assert "only one source domain" in saved["error_message"]
    assert not saved["result"]["report"]["drafts"]
    assert saved["result"]["report"]["source_families"] == 1
    assert len(saved["result"]["structured_records"]) == 2 and ("GET", "/next") in requests
    assert all(method == "GET" and path != "/send" for method, path in requests)


async def test_second_observation_replays_the_exact_named_fields(client, site):  # noqa: F811
    _, routes, requests = site
    readings = iter(("Repair", "Maintenance"))
    routes["/start"] = lambda: table([
        ("West", "info@west.example.net", "Inland", next(readings)),
        ("East", "info@east.example.net", "Inland", "Service"),
    ])
    task = "List 2 facilities. Include Service and Facility. Check again and report only verified changes."
    saved = await perform(client, site, task)
    assert saved["status"] == "completed", saved["error_message"]
    report = saved["result"]["report"]
    assert report["rechecked"] == 2 and requests.count(("GET", "/start")) == 2
    change, = report["changes"]
    assert change["identity"] == "West" and change["field"] == "Service"
    assert change["before"] == "Repair" and change["after"] == "Maintenance"
    assert len(set(change["evidence_ids"])) == 2 and not report["drafts"]
