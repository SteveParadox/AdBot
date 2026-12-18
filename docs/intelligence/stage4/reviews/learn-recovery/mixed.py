"""Replay nested navigation with a model-led link and a second inferred link.

A named detail link is visible only after navigating to the index. One
model choice, one rule-based navigation and the final evidence step fit in
three steps. Synthesis and verification consume the other two admissions.
"""
import hashlib
from pathlib import Path
from unittest.mock import patch

import multihop
import probe


async def run(client, emit, baseline):
    import recovery_transfer_probe as harness

    original = harness.attempt

    async def attempt(*args, **kwargs):
        if kwargs.get("case") != "redirect":
            return await original(*args, **kwargs)
        make_pages = harness.site_content

        def pages(cohort, record, case):
            html = make_pages(cohort, record, case)
            html["/reference/index"] = html["/reference/index"].replace(
                "See details", record["subject"] + " " + record["field"].lower())
            return html

        with patch.object(harness, "site_content", pages):
            return await original(*args, limit=3, **kwargs)

    emit(dict(mixed_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    with patch.object(harness, "attempt", attempt):
        await multihop.exercise(client, emit, baseline)


if __name__ == "__main__":
    probe.run = run
    probe.main()
