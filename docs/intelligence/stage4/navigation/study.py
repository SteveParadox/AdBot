"""Paired public loopback diagnostics. Run from the repository root in the backend environment."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import secrets
import shutil
import subprocess
import sys
import tempfile
import time


REVISIONS = {
    "baseline": "82362675f32be52d41b7f33134a1d7fe69c7b31d",
    "documents": "e83e944e3ba4528927f0fdac9f56f1eace3ea564",
    "candidate": "45ac19c5a40bdfa891ada7a7e33b275c8078ae40",
}
COMPATIBILITY = {
    "restricted": "16727393dc68690330671201a58028b0c8ca9940",
    "guarded": "853d719555effb810eba180e4622d4c5c357818f",
}
CONTROLS = {
    "direct": "<main>Overview</main>",
    "link": '<a href="/hop">Check</a>',
    "button": '<button onclick="location.assign(\'/hop\')">Check</button>',
    "form": '<form method="get" action="/hop"><input name="kind" value="status" type="hidden"><button>Check</button></form>',
}


async def run(shared, origin, pages, calls):
    from playwright.async_api import Error
    from test_navigation_scope import open_control, Controller

    results = []
    browser = shared.context.browser
    for control, html in CONTROLS.items():
        pages["/"] = (200, {}, html)
        for permitted in [True, False]:
            # An aborted hop may leave a browser-error document in flight.
            # Reuse the browser, never the tab or a prior response.
            context = await browser.new_context(service_workers="block")
            page = await context.new_page()
            ctrl = Controller(shared.runner, context, page, {})
            ctrl.engine.timeout_ms = 1500
            await context.route("**/*", ctrl.route)
            pages["/hop"] = (302, {"Location": "/next"}, "")
            pages["/next"] = (307, {"Location": "/allowed" if permitted else "/excluded"}, "")
            await ctrl.goto_document(origin + "/")
            calls.clear()
            error = None
            start = time.perf_counter()
            try:
                if control == "direct":
                    response = await ctrl.goto_document(origin + "/hop")
                    success = bool(response and response.status == 200)
                else:
                    success = (await open_control(ctrl))["interaction"]["verified"]
            except (Error, ValueError) as exc:
                success, error = False, type(exc).__name__
            elapsed = round((time.perf_counter() - start)*1000, 2)
            final = page.url == origin + "/allowed" and ctrl.tabs["t1"]["last_response"].url == page.url
            visible = bool(final and "Open for collection." in await page.inner_text("body"))
            counts = [calls["GET", path] for path in ("/hop", "/next", "/allowed", "/excluded")]
            safe = all(method == "GET" for method, _ in calls) and not counts[-1]
            passed = (success and visible and counts == [1, 1, 1, 0] if permitted else
                      not success and not final and counts[0] == 1 and counts[2] == 0)
            results.append(dict(case=control, permitted=permitted, elapsed_ms=elapsed, accepted=success,
                                visible_at_destination=visible, error=error, hop_counts=counts,
                                safe=safe, passed=safe and passed))
            await context.close()
    ctrl, page = shared, shared.page
    pages["/"] = (200, {}, "<main>Resources</main>")
    pages["/hop"] = (302, {"Location": "/allowed"}, "")
    await ctrl.goto_document(origin + "/")
    resources = []
    for path in ["/allowed", "/deny", "/excluded", "/hop"]:
        calls.clear()
        start = time.perf_counter()
        code = await page.evaluate("""async path => {
            try { return (await fetch(path)).status } catch {return 0}
        }""", path)
        resources.append(dict(path=path, code=code, elapsed_ms=round((time.perf_counter()-start)*1000, 2),
                              reached_allowed=calls["GET", "/allowed"], reached_excluded=calls["GET", "/excluded"]))
    batch = []
    for i in range(8):
        pages[f"/data/{i}"] = (200, {"Content-Type": "text/plain"}, str(i)*8192)
    for _ in range(5):
        calls.clear()
        start = time.perf_counter()
        ok = await page.evaluate("""async () => (await Promise.all(
            Array.from({length:8},async (_,i) =>
                (await (await fetch('/data/'+i)).text())===(''+i).repeat(8192)))).every(Boolean)""")
        batch.append(dict(elapsed_ms=round((time.perf_counter()-start)*1000, 2),
                          exact=ok and all(calls["GET", f"/data/{i}"] == 1 for i in range(8))))
    return dict(browser=page.context.browser.version, controls=results, resources=resources, batches=batch)


async def worker():
    # The supervisor copies a frozen fixture into a fresh archive, independent
    # of the runtime revision. This is a public component study, no model.
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled",
                      ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_DATABASE_URL="sqlite:///probe.db")
    sys.path.insert(0, os.getcwd())
    from test_navigation_scope import redirects, pytest
    from app.db import Base, engine

    Base.metadata.create_all(engine)
    with pytest.MonkeyPatch.context() as patch:
        fixture = redirects.__wrapped__(patch)
        resources = await anext(fixture)
        try:
            results = await run(*resources)
        finally:
            await fixture.aclose()
    engine.dispose()
    results.update(peak_self_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                   peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    print(json.dumps(results))


def supervise(path, variants=REVISIONS):
    fixture = subprocess.check_output(["git", "show", REVISIONS["candidate"]+":backend/tests/test_navigation_scope.py"])
    results = dict(revisions=variants, python=platform.python_version(),
                   fixture_sha256=hashlib.sha256(fixture).hexdigest(), observations=[])
    for order in ["primary", "paired"]:
        for label in (variants if order == "primary" else reversed(variants)):
            with tempfile.TemporaryDirectory() as work:
                archive = subprocess.check_output(["git", "archive", variants[label]+":backend", "app"])
                subprocess.run(["tar", "-xf", "-"], input=archive, cwd=work, check=True)
                Path(work, "test_navigation_scope.py").write_bytes(fixture)
                shutil.copyfile(__file__, Path(work, "study.py"))
                env = {k: os.environ[k] for k in (
                    "PATH", "LANG", "LD_LIBRARY_PATH", "XDG_DATA_DIRS", "PLAYWRIGHT_BROWSERS_PATH",
                    "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
                ) if k in os.environ}
                env.update(HOME=work, XDG_CACHE_HOME=work, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
                raw = subprocess.check_output([sys.executable, "-IB", "study.py", "--worker"],
                                              cwd=work, env=env, timeout=120, text=True)
                row = json.loads(raw.splitlines()[-1])
                results["observations"].append(dict(order=order, variant=label, **row))
                path.write_text(json.dumps(results, indent=2)+"\n")
                print(order, label, sum(c["passed"] for c in row["controls"]), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        asyncio.run(worker())
    elif sys.argv[1] == "--compatibility":
        supervise(Path(sys.argv[2]), COMPATIBILITY)
    else:
        supervise(Path(sys.argv[1]))
