"""Check synthetic private URL markers at the configured extraction persistence boundary."""

import asyncio
import contextlib
import json
import os
import secrets
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(32),
    ADBOT_DATABASE_URL="sqlite:///:memory:",
    ADBOT_AI_PROVIDER="disabled",
    ADBOT_AUTHORIZED_DOMAINS="example.test",
    ADBOT_OFFLINE_SEMANTICS="disabled",
)
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "backend"))
from playwright.async_api import async_playwright
from app.extraction import service
from app.extraction.schemas import SchemaDefinition, DatasetOptions
from app.security import Policy

URL = "https://example.test/items"
MARKER = "?signature=MARK_INVENTED"


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for case in ["clean", "signed_source", "fragment_source", "signed_field", "signed_pager"]:
            markers = []
            observed = []
            source = URL + (
                MARKER
                if case == "signed_source"
                else "#token=MARK_INVENTED"
                if case == "fragment_source"
                else ""
            )
            record = "/product" + (MARKER if case == "signed_field" else "")
            pager = "/more" + (MARKER if case == "signed_pager" else "")
            html = f'<main><article><h2>Orchid</h2><a href="{record}">Details</a></article><a rel="next" href="{pager}">Next</a></main>'
            context = await browser.new_context(service_workers="block")
            await context.route(
                "**/*",
                lambda route: route.fulfill(status=200, content_type="text/html", body=html)
                if route.request.url == source.split("#", 1)[0]
                else route.abort(),
            )
            page = await context.new_page()
            await page.goto(source)
            schema = SchemaDefinition(
                name="sample",
                record_selector="article",
                fields=dict(
                    title=dict(selector="h2"),
                    product=dict(selector="a", attribute="href", type="url"),
                ),
            ).model_dump()
            options = DatasetOptions(pagination_selector='a[rel="next"]').model_dump()
            r = SimpleNamespace(
                id="fixture",
                token=None,
                policy=Policy(["example.test"]),
                gate=asyncio.Event(),
                cfg=dict(navigation_timeout_ms=3000, max_depth=5, max_pages=20),
                log=lambda *a, **kw: None,
                snapshot=dict(extraction=dict(definition=schema, options=options)),
            )
            r.gate.set()

            def check(key, value):
                if "MARK_" in str(value):
                    markers.append(key)

            async def db(fn, *args, **kwargs):
                observed.append(fn.__name__)
                check(fn.__name__ + ".source", args[2])
                if fn.__name__ == "save_page":
                    for row in args[3]:
                        for key in ("data", "original", "provenance"):
                            check("record." + key, row.get(key))

            def add(row):
                observed.append(type(row).__name__)
                for key in ("discovered_url", "normalized_url"):
                    check(type(row).__name__ + "." + key, getattr(row, key, None))

            fake = SimpleNamespace(
                add=add,
                scalar=lambda *a: 0,
                scalars=lambda *a: [],
                get=lambda *a: SimpleNamespace(truncated=False),
            )
            error = None
            try:
                with (
                    patch.object(service, "database_call", db),
                    patch.object(service, "transaction", lambda: contextlib.nullcontext(fake)),
                    patch.object(service, "owned_job", lambda *a: None),
                ):
                    await service.extract_page(r, page)
            except Exception as exc:
                error = type(exc).__name__
            print(json.dumps(dict(case=case, observed=observed, markers=markers, error=error)), flush=True)
            await context.close()
        await browser.close()


asyncio.run(main())
