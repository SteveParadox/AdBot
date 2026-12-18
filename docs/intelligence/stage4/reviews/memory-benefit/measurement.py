"""Diagnostic follow-up only, outside the frozen Cabinet study.

Inspect whether an exact title and quote are sufficient to publish and retain
a physically incompatible measurement. Every example has a matching control.
"""
import asyncio
import json
import sys
from html import escape
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from experiment import run_task  # noqa: E402
from harness import application, website  # noqa: E402

SUBJECT = "Alpine Module"


async def exercise(output):
    with application() as (client, origin, _), output.open("x") as stream:
        from app.config import settings

        cfg = settings()
        cfg.ai_ollama_native = True
        cfg.ai_ollama_context_tokens = 16384
        cfg.ai_max_output_tokens = 1024
        cfg.ai_model = "simulated"
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            try:
                for label, valid, invalid in json.loads((HERE / "measurement.json").read_text()):
                    objective = f"What is the {label.lower()} of {SUBJECT}?"
                    for value in (valid, invalid):
                        site = website(client, origin)
                        text = f"{label}: {value}"
                        page = (f"<title>{SUBJECT}</title><main><h1>{SUBJECT}</h1>"
                                f"<p>{escape(text)}</p></main>")
                        record, _ = await run_task(client, browser, site, origin, objective, {"/desk": page}, 2)
                        print(json.dumps(record, separators=(",", ":")), file=stream, flush=True)
            finally:
                await browser.close()


if __name__ == "__main__":
    asyncio.run(exercise(Path(sys.argv[1])))
