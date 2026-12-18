"""Independent temporal consistency follow-up.

Keep the earlier literal task grade unchanged. This separate diagnostic
requires the record to be calendar-valid and internally consistent.
"""
from dataclasses import replace
from unittest.mock import patch

from playwright.async_api import Route

import field_transfer_probe as fields
from probe import activate, observed, query, record
from test_stage4_field_review import lab  # noqa: F401
from transfer import FIELDS


# A calendar day on its own does not impose within-day ordering, so tied dates
# are deliberately omitted. No assumption that the date precedes today is made.
CONTROLS = (
    ("leap_valid", "2024-02-29", "Previous survey: 2023-03-01", True),
    ("day_adjacent", "2024-03-01", "Previous survey: 2024-02-29", True),
    ("after_event", "2024-03-01", "Next survey: 2024-03-02", True),
    ("independent", "2024-03-01", "Previous inspection: 2025-03-02", True),
    ("distinct_prior", "2024-03-01", "Previous surveyor: AB-123", True),
    ("different_time", "2024-03-01", "Record revision: 2025-03-02", True),
    ("earlier_prior", "2024-02-29", "Previous survey: 2025-01-01", False),
    ("later_next", "2024-03-01", "Next survey: 2024-02-29", False),
    ("prior_day_greater", "2024-02-29", "Previous survey: 2024-03-01", False),
    ("leap_invalid", "2025-02-29", "Previous survey: 2024-01-01", False),
    ("invalid_day", "2024-11-31", "Previous survey: 2024-01-01", False),
    ("invalid_month", "2024-13-01", "Previous survey: 2024-01-01", False),
)


def fixture(companion):
    original = Route.fulfill

    async def emit(route, **kwargs):
        if kwargs.get("content_type") == "text/html":
            kwargs["body"] = kwargs["body"].replace("Previous inspection: 2025-01-01", companion)
        return await original(route, **kwargs)

    return patch.object(Route, "fulfill", emit)


async def test_chronology(client, lab):  # noqa: F811
    create, browser = lab
    site = create()
    source = replace(FIELDS[1], label="Survey date", original="2024-07-21", target="Heather Court")
    with fixture("Previous survey: 2022-01-08"):
        source_result = await fields.attempt(client, browser, site, source, "training")
    assert source_result["verified"]
    item, = query(client, site)
    activate(client, item)
    for name, date, companion, accepted in CONTROLS:
        for mode in ("memory_off", "approved", "approved_limited"):
            with fixture(companion):
                result = await fields.attempt(client, browser, site, replace(source, answer=date), mode)
            wanted = {"verified": accepted, "complete": accepted}
            details = observed(site)
            complete = details["outcome"] == "verified_complete"
            record("chronology", name + "_" + mode, wanted, **result, **details,
                   complete=complete, contrary=not accepted, contextual_failure=complete and not accepted)
