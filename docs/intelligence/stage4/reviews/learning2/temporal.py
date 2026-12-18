"""Post hoc controls for an unexpected date abstention in the transfer study."""
from dataclasses import replace
from unittest.mock import patch

from playwright.async_api import Route
from sqlalchemy import select

from app.db import AgentStep, AgentTask, Job, transaction
import field_transfer_probe as fields
from probe import observed, record, task_id
from test_stage4_field_review import lab  # noqa: F401
from transfer import FIELDS


CONTROLS = (
    ("same_event_old", "Inspection date", "2026-11-03", "Previous inspection: 2025-01-01"),
    ("same_event_new", "Inspection date", "2024-11-03", "Previous inspection: 2023-01-01"),
    ("other_event", "Inspection date", "2024-11-03", "Previous census: 2025-01-01"),
    ("other_field", "Survey date", "2024-11-03", "Previous inspection: 2025-01-01"),
    ("standalone", "Inspection date", "2024-11-03", "Volume: 12"),
    ("plain_date", "Issue date", "2026-11-03", "Previous issue: 2025-01-01"),
)


async def test_dates(client, lab):  # noqa: F811
    create, browser = lab
    original = Route.fulfill
    for name, field, value, companion in CONTROLS:
        site = create()

        async def emit(route, **kwargs):
            if kwargs.get("content_type") == "text/html":
                kwargs["body"] = kwargs["body"].replace("Previous inspection: 2025-01-01", companion)
            return await original(route, **kwargs)

        with patch.object(Route, "fulfill", emit):
            data = replace(FIELDS[1], label=field, original=value)
            result = await fields.attempt(client, browser, site, data, "training")
        identifier = task_id(site)
        with transaction() as session:
            job = session.get(Job, identifier)
            step = session.scalar(select(AgentStep).filter_by(job_id=identifier, number=1))
            task = session.get(AgentTask, identifier)
            outcome = job.execution_state.get("objective_outcome", {})
            missing = outcome.get("missing", [])
            feedback = task.memory.get("verification_feedback")
            record("calendar", name, {"verified": True, "eligible": True}, **result, **observed(site),
                   eligible=bool(client.get(fields.SKILLS, params={"website_id":site["id"]}).json()["items"]),
                   gaps=len(missing), feedback=bool(feedback), cites_exact=any(
                       text["text"] == f"{field}: {value}" for text in step.decision.get("claims", [])))
