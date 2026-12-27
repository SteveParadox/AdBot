"""Public document and scale diagnostics. All network requests aborted."""

import asyncio
import json
import os
import time
import sys
import secrets
from pathlib import Path
from playwright.async_api import async_playwright

os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(32),
    ADBOT_DATABASE_URL="sqlite:///:memory:",
    ADBOT_ENVIRONMENT="development",
)
from app.agent.semantic_observer import Observer
from app.agent.adaptive.observe import verify_render
from statistics import median


async def main():
    async with async_playwright() as pw:
        browser = await getattr(pw, sys.argv[1]).launch()
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda r: r.abort())
            for partition in ("smoke", "development"):
                n = errors = samples = fields = links = pages = 0
                lat = []
                for case in (
                    (Path(__file__).parent / "workflows" / partition / "inputs.jsonl")
                    .read_text()
                    .splitlines()
                ):
                    for doc in json.loads(case)["pages"]:
                        await page.set_content(
                            doc["html"].replace(
                                "<head>", '<head><base href="https://source.invalid/">'
                            )
                        )
                        observer = Observer()
                        t = time.perf_counter()
                        result = await observer.observe(
                            page, "t1", structure="adaptive"
                        )
                        lat.append((time.perf_counter() - t) * 1e3)
                        inv = result["inventory"]
                        assert verify_render(json.loads(json.dumps(inv)), result["url"])
                        n += 1
                        if inv["uncertain"] or not inv["rows"]:
                            errors += 1
                            print("incomplete", partition, n, inv["uncertain"])
                        source = " ".join(
                            (await page.locator("body").inner_text()).split()
                        )
                        for item in inv["rows"]:
                            assert item["quote"] in source, (item["quote"], source)
                            assert all(
                                value in item["quote"]
                                for value in item["fields"].values()
                            )
                            fields += len(item["fields"])
                            links += len(item["links"])
                        pages += len(inv["pages"])
                        samples += len(inv["rows"])
                print(
                    sys.argv[1],
                    partition,
                    "pages",
                    n,
                    "incomplete",
                    errors,
                    "rows",
                    samples,
                    "fields",
                    fields,
                    "links",
                    links,
                    "pagination",
                    pages,
                    "p50_ms",
                    round(median(lat), 2),
                    "p95_ms",
                    round(sorted(lat)[int(len(lat) * 0.95)], 2),
                    flush=True,
                )
            for body in (
                "<main><article><h1>Bay</h1><p>Observed.</p></article></main>",
                "<main><h1>Bay</h1><article><p>Observed.</p></article></main>",
            ):
                await page.set_content(body)
                result = await Observer().observe(page, "t1", structure="adaptive")
                read = result["inventory"]
                assert verify_render(read, result["url"]) and not read["truncated"]
                (row,) = read["rows"]
                assert row["role"] == "profile" and row["quote"] == "Bay Observed."
            print("standalone article wrappers", 2)
            if sys.argv[1] != "chromium":
                return
            for n in [10, 100, 250, 300, 1000]:
                for linked in (False, True):

                    def card(i):
                        title = (
                            f'<a href="/profiles/{i}">Unit {i}</a>'
                            if linked
                            else f"Unit {i}"
                        )
                        return f"<article><h2>{title}</h2><p>A genuine measurement. An earlier report was corrected.</p><dl><dt>Scale</dt><dd>{i * 2}</dd></dl></article>"

                    await page.set_content(
                        '<base href="https://source.invalid/"><main><h1>Series</h1><p>'
                        + str(n)
                        + " units</p>"
                        + "".join(card(i) for i in range(n))
                        + "</main>"
                    )
                    observer = Observer()
                    t = time.perf_counter()
                    result = await observer.observe(page, "t1", structure="adaptive")
                    duration = round((time.perf_counter() - t) * 1e3, 2)
                    inv = result["inventory"]
                    assert verify_render(inv, result["url"])
                    assert len(inv["rows"]) == min(n, 250)
                    assert (n > 250) == inv["truncated"]
                    print(
                        n,
                        linked,
                        len(inv["rows"]),
                        inv["total"],
                        inv["uncertain"],
                        duration,
                        len(json.dumps(result)),
                        flush=True,
                    )
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
