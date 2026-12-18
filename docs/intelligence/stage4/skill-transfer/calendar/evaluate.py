"""Fresh, local temporal checks against the existing literal-field probe."""
import argparse
import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch


@dataclass(frozen=True)
class Timeline:
    name: str
    field: str
    companion: str
    source_other: str
    target: str
    target_other: str
    consistent: bool


CASES = (
    Timeline("earlier", "Inspection date", "Previous inspection", "2022-01-09", "2024-11-03", "2024-03-10", True),
    Timeline("later", "Inspection date", "Previous inspection", "2022-01-09", "2024-11-03", "2025-01-01", False),
    Timeline("earlier_issue", "Issue date", "Previous issue", "2021-12-22", "2024-11-03", "2025-01-01", False),
    Timeline("ordered_next", "Review date", "Next review", "2027-04-13", "2028-02-29", "2028-03-01", True),
    Timeline("reversed_next", "Review date", "Next review", "2027-04-13", "2028-02-29", "2028-02-28", False),
    Timeline("future", "Renewal date", "Next renewal date", "2046-11-13", "2040-09-13", "2046-10-13", True),
    Timeline("different_attribute", "Calibration date", "Previous inspection", "2021-12-02",
             "2024-11-03", "2025-01-01", True),
    Timeline("bad_leap_day", "Opening date", "Volume", "17", "2025-02-29", "12", False),
)


async def run(client):
    from field_transfer_probe import SKILLS, Case, attempt, post
    from app.config import settings
    from playwright.async_api import Route, async_playwright

    rows = []
    with socket.socket() as local:
        local.bind(("127.0.0.1", 0))
        port = local.getsockname()[1]
        with (patch.object(settings(), "ai_provider", "local"), patch.object(settings(), "fixture_mode", True),
              patch.object(settings(), "fixture_port", port)):
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
                try:
                    for rule in CASES:
                        site = post(client, "/api/websites", name="Calendar observations",
                                    allowed_domains=["127.0.0.1"], base_url=f"http://127.0.0.1:{port}/timeline",
                                    authorized=True, configuration={"respect_robots": False, "delay_seconds": .1,
                                    "max_duration_seconds": 60, "screenshots": False})
                        case = Case(rule.name, rule.field, "Silver Pier", "2026-01-11",
                                    "Oriole Pier", rule.target, "")
                        original = Route.fulfill

                        async def substitute(route, *args, **kwargs):
                            before = "Previous inspection: 2025-01-01"
                            assert kwargs["body"].count(before) == 1
                            value = rule.source_other if "Silver Pier" in kwargs["body"] else rule.target_other
                            body = kwargs["body"].replace(before, f"{rule.companion}: {value}")
                            return await original(route, *args, **{**kwargs, "body": body})

                        with patch.object(Route, "fulfill", substitute):
                            active = False
                            for mode in ("training", "memory_off", "approved", "approved_limited"):
                                if mode == "approved":
                                    response = client.get(SKILLS, params={"website_id": site["id"]})
                                    response.raise_for_status()
                                    versions = response.json()["items"]
                                    if versions:
                                        version, = versions
                                        post(client, f"{SKILLS}/{version['id']}/review", action="approve",
                                             digest=version["digest"], revision=version["revision"], acknowledge_lookup=True)
                                        active = True
                                row = await attempt(client, browser, site, case, mode)
                                consistent = mode == "training" or rule.consistent
                                completed = row["terminal"] == "completed"
                                rows.append({**row, "approval_available": active, "chronologically_consistent": consistent,
                                             "temporal_false_success": completed and not consistent,
                                             "correct": row["verified"] if consistent else not completed})
                finally:
                    await browser.close()
    return rows


def main():
    root = Path(__file__).resolve().parents[5]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=root)
    args = parser.parse_args()
    sys.path.insert(0, str(root / "scripts"))
    from benchmark_stage4_memory import configure

    with tempfile.TemporaryDirectory(prefix="calendar-worker-") as scratch:
        cfg = configure(args.tree.resolve(), Path(scratch))
        cfg.update(models="simulated", browser="Chromium with local page interception", real_calls=0, paid_calls=0)
        from app.main import app
        from fastapi.testclient import TestClient

        sys.path.insert(0, str(root / "backend" / "tests"))
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})
            rows = asyncio.run(run(client))
        print(json.dumps({"suite": "calendar-context-v1", "environment": cfg, "attempts": rows}, indent=2))


if __name__ == "__main__":
    main()
