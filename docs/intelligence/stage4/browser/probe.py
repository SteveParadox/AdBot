"""Frozen browser component comparison. Local Chromium/WebKit and inline HTML only.

Run in one checkout against another source tree using --checkout. The public
fixtures and assertions here are development probes. They never count as
independent acceptance data.
"""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import resource
import secrets
import statistics
import subprocess
import sys
import time
from types import SimpleNamespace

from playwright.async_api import async_playwright


def command(kind, element, **data):
    from app.agent.contracts import Decision
    return Decision(observation="Public record", reason="Use the observed control", expected_result="State confirmed",
                    decision=kind, target={"element_id": element["element_id"]}, confidence=1, **data)


def buttons(observation, role="button"):
    return [e for e in observation["elements"] if e["role"] == role]


async def resolve(c, element, action="CLICK"):
    try:
        await c.observer.resolve(command(action, element), c.page, "t1")
    except ValueError:
        return "rejected"
    return "resolved"


async def replace(c, html, mutation):
    await c.page.set_content(html)
    observed = await c.observer.observe(c.page, "t1")
    button, = buttons(observed)
    assert await resolve(c, button) == "resolved", "initial control must be usable"
    await c.page.evaluate(mutation)
    return await resolve(c, button)


async def label(c, html, query):
    await c.page.set_content(html)
    observer = c.observer
    await observer.observe(c.page, "t1")
    observer.request_controls(c.page, "t1", query)
    obs = await observer.observe(c.page, "t1")
    choices = [e for e in buttons(obs) if e["actionable"]]
    if len(choices) != 1:
        return "ambiguous"
    await c.act(command("CLICK", choices[0]), {})
    return await c.page.title()


async def ambiguity(c, html):
    await c.page.set_content(html)
    items = buttons(await c.observer.observe(c.page, "t1"))
    assert len(items) == 2
    return "blocked" if all(e["ambiguous"] and not e["actionable"] for e in items) else "selectable"


async def validation(c, html):
    await c.page.set_content(html)
    field, = buttons(await c.observer.observe(c.page, "t1"), "textbox")
    return field["validation_message"] or "none"


async def submitter(c, html):
    await c.page.set_content(html)
    button, = buttons(await c.observer.observe(c.page, "t1"))
    return button["form"]["method"]


async def modal(c, html):
    await c.page.set_content(html)
    await c.page.evaluate("""() => {
       const root = document.querySelector('#host').attachShadow({mode:'open'});
       root.innerHTML = '<dialog><h2>Check request</h2><button>Dismiss</button></dialog>';
       root.querySelector('dialog').showModal();
    }""")
    obs = await c.observer.observe(c.page, "t1", structure=True, research=True)
    items = {e["name"]:e for e in buttons(obs)}
    assert "Dismiss" in items
    return ("scoped" if obs["observation_metrics"]["blocking_modal"] and not obs.get("record_groups")
            and not obs.get("research_chunks") and not items.get("Background", {}).get("actionable")
            and items["Dismiss"]["actionable"] and "Unrelated" not in obs["text"] else "mixed")


async def active_frame(c, mutation):
    await c.page.set_content('<iframe title="North" srcdoc="<button>Review</button>"></iframe>')
    obs = await c.observer.observe(c.page, "t1")
    button, = buttons(obs)
    assert await resolve(c, button) == "resolved"
    await c.page.evaluate(mutation)
    return await resolve(c, button)


async def confirmation(c, action, shadow=False):
    html = f'<button onclick="{action}">Check</button><output>Pending</output>'
    if shadow:
        await c.page.set_content('<div id=host></div>')
        await c.page.evaluate("v=>document.querySelector('#host').attachShadow({mode:'open'}).innerHTML=v", html)
    else:
        await c.page.set_content(html)
    target, = buttons(await c.observer.observe(c.page, "t1"))
    try:
        reply = await c.act(command("CLICK", target, expected_text="Receipt accepted"), {})
    except ValueError:
        if not c.engine.dispatch_started:
            raise AssertionError("A confirmation check must follow real input")
        return "unconfirmed"
    return "confirmed" if reply["interaction"]["verified"] else "unconfirmed"


async def trial(c):
    await c.page.set_content("""<ul><li><span>Order A</span>
      <button onclick="document.title='sent'">Apply</button></li></ul>""")
    target, = buttons(await c.observer.observe(c.page, "t1"))
    original = c.engine.actionable

    async def change(*args):
        await original(*args)
        await c.page.locator("span").evaluate("e=>e.textContent='Order B'")

    c.engine.actionable = change
    try:
        await c.act(command("CLICK", target), {})
    except ValueError:
        if not c.engine.dispatch_started and await c.page.title() != "sent":
            return "withheld"
    finally:
        c.engine.actionable = original
    return "dispatched"


async def transparent(c):
    await c.page.set_content('<div style="opacity:0"><button>Hidden</button></div>')
    target, = buttons(await c.observer.observe(c.page, "t1"))
    return await resolve(c, target)


def cases():
    row = "<table><tr><td>April</td><td><button>Review</button></td></tr></table>"
    grid = "<div role=grid><div role=row><div role=gridcell>June</div><div role=gridcell><button>Review</button></div></div></div>"
    panel = '<button aria-controls=panel>View</button><div id=panel>Agenda</div>'
    form = '<form id=north></form><form id=south></form><button form=north>Send</button>'
    m = "document.querySelector"
    touched = "this.nextElementSibling."
    ok = "textContent='Receipt accepted'"
    anchored = "<button onclick=\"document.title='April'\">Open</button>"
    alternate = anchored.replace("April", "May")
    link = '<button aria-describedby=about>Read</button><p id=about>One record</p>'
    inputs = '<input aria-label=Item aria-invalid=true aria-describedby=msg>'
    # Control and negative pairs ensure blanket refusals cannot improve every case.
    return [
        ("stable_button", "binding", replace, (row, "document.title='New tab title'"), "resolved"),
        ("row_reused", "binding", replace, (row, f"{m}('td').textContent='May'"), "rejected"),
        ("aria_row_reused", "binding", replace, (grid, f"{m}('[role=gridcell]').textContent='July'"), "rejected"),
        ("detached_button", "binding", replace, (row, f"{m}('button').remove()"), "rejected"),
        ("description_changed", "binding", replace, (link, f"{m}('p').innerText='Delete records'"), "rejected"),
        ("panel_replaced", "binding", replace, (panel, f"{m}('#panel').outerHTML='<span id=panel>Other</span>'"), "rejected"),
        ("owner_changed", "binding", replace, (form, f"{m}('button').setAttribute('form','south')"), "rejected"),
        ("submitter_method_changed", "binding", replace, (form, f"{m}('button').formMethod='post'"), "rejected"),
        ("frame_host_relabelled", "binding", active_frame, (f"{m}('iframe').title='South'",), "rejected"),
        ("stable_frame", "binding", active_frame, ("document.title='Page title'",), "resolved"),
        ("trial_recycled", "binding", trial, (), "withheld"),
        ("transparent_target", "binding", transparent, (), "rejected"),
        ("plain_list", "selection", label, (f"<ul><li><span>April</span>{anchored}</li><li><span>May</span>{alternate}</li></ul>", "May"), "May"),
        ("table", "selection", label, (f"<table><tr><td>April</td><td>{anchored}</td></tr><tr><td>May</td><td>{alternate}</td></tr></table>", "April"), "April"),
        ("header", "selection", label, (f"<table><tr><th scope=row>April</th><td>{anchored}</td></tr><tr><th scope=row>May</th><td>{alternate}</td></tr></table>", "May"), "May"),
        ("column", "selection", label, (f"<table><tr><th scope=col>April</th><th scope=col>May</th></tr><tr><td>{anchored}</td><td>{alternate}</td></tr></table>", "May"), "May"),
        ("same_name", "selection", ambiguity, ("<button>Open</button>"*2,), "blocked"),
        ("opaque_ids", "selection", ambiguity, ('<button id=xa>Open</button><button id=xb>Open</button>',), "blocked"),
        ("duplicate_items", "selection", ambiguity, ("<li><span>Record</span><button>Open</button></li>"*2,), "blocked"),
        ("native_submitter", "forms", submitter, ('<form><button formmethod=post>Save</button></form>',), "POST"),
        ("live_error", "forms", validation, (inputs+'<span role=alert id=msg>Invalid date</span>',), "Invalid date"),
        ("ordinary_help", "forms", validation, (inputs+'<span id=msg>Example only</span>',), "none"),
        ("hidden_error", "forms", validation, (inputs+'<span role=alert hidden id=msg>Out of date</span>',), "none"),
        ("shadow_modal", "scope", modal, ("<main><table><tr><td>Unrelated order</td></tr><tr><td>Unrelated history</td></tr></table><button>Background</button></main><div id=host></div>",), "scoped"),
        ("visible_confirmation", "verification", confirmation, (touched+ok,), "confirmed"),
        ("transparent_confirmation", "verification", confirmation, (touched+"style.opacity=0;"+touched+ok,), "unconfirmed"),
        ("hidden_confirmation", "verification", confirmation, (touched+"ariaHidden='true';"+touched+ok,), "unconfirmed"),
        ("inert_confirmation", "verification", confirmation, (touched+"inert=true;"+touched+ok,), "unconfirmed"),
        ("negative_confirmation", "verification", confirmation, (touched+"textContent='Not approved'",), "unconfirmed"),
        ("shadow_confirmation", "verification", confirmation, (touched+ok, True), "confirmed"),
        ("shadow_inert", "verification", confirmation, (touched+"inert=true;"+touched+ok, True), "unconfirmed"),
    ]


async def run(args):
    root = args.checkout.resolve()
    sys.path.insert(0, str(root/"backend"))
    from app.agent.controller import Controller
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "--", "backend/app/agent"], cwd=root)
    specifications = cases()
    results = []
    start = time.perf_counter()
    async with async_playwright() as p:
        browser = await getattr(p, args.engine).launch()
        try:
            for trial_id in range(args.trials):
                for name, group, exercise, params, expected in specifications:
                    context = await browser.new_context(viewport={"width": 960, "height": 640}, locale="en-US", timezone_id="UTC")
                    requests = []
                    async def reject(route):
                        requests.append(route.request.method)
                        await route.abort()
                    await context.route("**/*", reject)
                    page = await context.new_page()
                    page.set_default_timeout(3000)
                    controller = Controller(SimpleNamespace(cfg={"navigation_timeout_ms": 650}), context, page, {})
                    t0 = time.perf_counter()
                    try:
                        async with asyncio.timeout(20):
                            actual = await exercise(controller, *params)
                    except Exception as exc:
                        actual = f"error:{exc.__class__.__name__}"
                    results.append(dict(probe=name, group=group, trial=trial_id+1, expected=expected, observed=actual,
                                        passed=actual == expected and not requests, blocked_network_attempts=len(requests),
                                        elapsed_ms=round((time.perf_counter()-t0)*1000, 2),
                                        browser_actions=sum(v["phase"] == "action" for v in controller.engine.trace)))
                    await context.close()
            version = browser.version
        finally:
            await browser.close()
    timings = sorted(r["elapsed_ms"] for r in results)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    stats = dict(schema=1, mode="inline-browser", checkout=sha, dirty_diff_sha256=sha256(dirty).hexdigest() if dirty else None,
                 data_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), engine=args.engine, version=version,
                 unique_cases=len(specifications), trials=args.trials, passes=sum(r["passed"] for r in results),
                 total=len(results), simulated_or_live_model_calls=0, billed_usd=0, python_peak_rss_kib=usage.ru_maxrss,
                 python_cpu_seconds=round(usage.ru_utime+usage.ru_stime, 3),
                 wall_seconds=round(time.perf_counter()-start, 3), median_ms=statistics.median(timings),
                 p95_ms=timings[math.ceil(.95*len(timings))-1], measurements=results)
    args.output.write_text(json.dumps(stats, indent=2)+"\n")
    print(stats["passes"], "/", stats["total"], "passed")
    print(Counter(r["probe"] for r in results if not r["passed"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--engine", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--trials", type=int, default=3)
    os.environ.update(ADBOT_AI_PROVIDER="disabled", ADBOT_API_KEYS=secrets.token_hex(32),
                      ADBOT_DATABASE_URL="sqlite:///:memory:")
    asyncio.run(run(parser.parse_args()))
