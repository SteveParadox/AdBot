"""Additional eligible-budget controls for the independently frozen panel.

These are separate from the original transfer comparison. One fresh site per
cohort, observations after the first snapshot, and normal worker verification.
"""

import argparse
import asyncio
import json
import os
import resource
import sys
import tempfile
import time
from pathlib import Path

from report import PANEL_SHA, load_panel


def order(c):
    # The default full harness tests adverse cases with twelve admissions.
    # A two-step job only has capacity for an approved observation when the
    # model admission limit is two. Check that exact boundary.
    yield "stalled_2", "stalled", 2, False
    yield "bad_citation_2", "bad_citation", 2, False
    yield "changed_2", "changed", 2, False
    if c["control"] == "link":
        yield "redirect_2", "redirect", 2, False
        yield "same_status_2", "redirect", 2, True
        yield "same_status_12", "redirect", 12, True
    yield "fresh_2", "fresh", 2, False


async def run(client, panel, emit):
    from recovery_transfer_probe import attempt, discover, loopback, register, review

    async with loopback() as web:
        for i, c in enumerate(panel):
            site = register(client, web)
            active = None

            async def check(item, phase, diagnostic, *, case="fresh", cap=12, same=False):
                cohort = dict(c, redirect=c["signal"]) if same else c
                r = await attempt(
                    client,
                    web,
                    site,
                    cohort,
                    item,
                    phase,
                    case=case,
                    limit=cap,
                    policy="worker",
                    memory=True,
                    step_cap=2,
                    prefer_link=same,
                )
                versions = discover(client, site)
                r.update(
                    cohort=i,
                    candidates=len(versions),
                    registry=[(v["state"], v["uses"]) for v in versions],
                    diagnostic=diagnostic,
                    same_status=same,
                    prefer_link=same,
                    review_available=bool(active),
                    activation="active"
                    if active
                    else "unavailable"
                    if phase == "fallback"
                    else "pending",
                )
                emit(r)

            for j, record in enumerate(c["teachers"]):
                await check(record, f"teacher-{j}", f"teacher-{j}")
            proposals = discover(client, site)
            if (
                len(proposals) == 1
                and proposals[0]["compatible"]
                and proposals[0]["state"] == "candidate"
            ):
                active = review(client, proposals[0], "approve")
            for label, case, cap, same in order(c):
                await check(
                    c["targets"][0],
                    "approved" if active else "fallback",
                    label,
                    case=case,
                    cap=cap,
                    same=same,
                )
            if active:
                review(client, active, "retire")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tree",
        type=Path,
        default=Path.cwd(),
        help="Clean checkout of the candidate runtime and harness",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    tree = args.tree.resolve()
    out = args.out.resolve()
    panel = load_panel()
    sys.path.insert(0, str(tree / "scripts"))
    from benchmark_stage4_memory import configure

    started = time.monotonic()
    with out.open("x") as target, tempfile.TemporaryDirectory(prefix="held-controls-") as folder:
        config = configure(tree, Path(folder))
        config.update(
            models="simulated",
            tokenizer="ceiling of UTF-8 JSON bytes divided by four",
            browser="Chromium over loopback HTTP",
            real_calls=0,
            paid_calls=0,
        )
        from app.main import app
        from fastapi.testclient import TestClient

        sys.path.insert(0, str(tree / "backend" / "tests"))

        def emit(item):
            print(
                json.dumps(item, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
                file=target,
                flush=True,
            )

        emit(dict(suite="tight-controls-v1", mode="controls", panel_sha256=PANEL_SHA, environment=config))
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})
            asyncio.run(run(client, panel, emit))
        emit(
            dict(
                peak_rss_os_units=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                elapsed_ms=round((time.monotonic() - started) * 1000, 3),
            )
        )


if __name__ == "__main__":
    main()
