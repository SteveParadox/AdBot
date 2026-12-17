"""Real Chromium against in-memory pages only. No DNS, listener or external egress."""

from __future__ import annotations

import json
from contextlib import AsyncExitStack
from urllib.parse import urljoin, urlsplit

from playwright.async_api import async_playwright

from app.agent.contracts import Decision, Target
from app.agent.controller import Controller
from app.agent.directory import DirectoryCollection, directory_result
from app.agent.research import capture_evidence, ranked_chunks
from app.agent.routing import select_route
from app.agent.semantic_observer import Observer
from app.extraction.engine import capture
from app.extraction.schemas import SchemaDefinition
from app.security import Policy, PolicyError
from components import normalize

TASKS = {"resolve", "render", "walk", "catalog", "reading"}
ORIGIN = "https://fixture.org"


class Environment:
    """The transport supplies a finite set of GET pages, never an action or answer."""

    cfg = {"navigation_timeout_ms": 3000}
    options = {"allow_form_input": False, "allow_downloads": False}

    def __init__(self, p, metrics):
        self.objective = p.get("objective", "")
        self.pages = {urljoin(ORIGIN, url): text for url, text in p.get("pages", {"/": p.get("html")}).items()}
        self.policy = Policy(sorted({urlsplit(url).hostname for url in self.pages}))
        self.metrics = metrics
        self.responses = {}

    def response_for(self, page):
        return self.responses.get(page)

    async def permitted(self, url):
        checked = self.policy.check(url)
        if checked not in self.pages:
            raise PolicyError("No authorization for this destination")
        return checked

    async def serve(self, route):
        req = route.request
        if req.method != "GET" or req.url not in self.pages:
            self.metrics["blocked_requests"] += 1
            await route.abort()
            return
        self.metrics["document_reads"] += 1
        await route.fulfill(
            status=200, content_type="text/html; charset=utf-8", body="<!doctype html>" + self.pages[req.url]
        )

    async def visit(self, page, url, navigate=True):
        await self.permitted(url)
        if navigate:
            self.responses[page] = await page.goto(url)
        return None, None, None


async def probe(page, p, metrics):
    observer = Observer()
    events = p.get("events")
    if not events:
        events = [(p["role"], p["name"], "", p["mutation"])]
    resolved = []
    for role, name, before, after in events:
        if before:
            await page.evaluate(before)
        observation = await observer.observe(page, "t1", p.get("objective", name))
        metrics["observations"] += 1
        if after:
            await page.evaluate(after)
        if p.get("reobserve"):
            observation = await observer.observe(page, "t1", name)
            metrics["observations"] += 1
        accepted = False
        for item in observation["elements"]:
            if item["role"] != role or item["name"] != name:
                continue
            decision = Decision(
                decision="CLICK",
                target=Target(element_id=item["element_id"]),
                observation="Observed control",
                reason="Test identity binding only",
                expected_result="The observed identity is unchanged",
                confidence=1,
            )
            metrics["resolution_checks"] += 1
            try:
                await observer.resolve(decision, page, "t1")
                accepted = True
            except ValueError:
                pass
        resolved.append(accepted)
    return resolved if "events" in p else resolved[0]


async def reading(page, env, p):
    observer, evidence = Observer(), []
    for n, url in enumerate(env.pages, 1):
        await env.visit(page, url)
        obs = await observer.observe(page, "t1", p["objective"], research=True)
        env.metrics["observations"] += 1
        obs["research_chunks"] = ranked_chunks(
            obs.get("research_chunks", []), p["objective"], obs.get("title", ""), criteria=p["criteria"]
        )
        capture_evidence(obs, evidence, n, [], p["criteria"])
    return [[row["url"], row["quote"]] for row in evidence]


async def catalog(open_page, page, env, p):
    """Bounded read-only playback. The app chooses every action, including pagination retries."""
    route = select_route(p["objective"], env.options)
    if not route.entity:
        raise ValueError("No directory selected")
    state, resumed = {}, False
    directory = DirectoryCollection(route.entity, state)
    controller = Controller(env, page.context, page, {})
    terminal = "Step budget reached"
    for step in range(1, 21):
        obs = await controller.observe(directory=route.entity)
        env.metrics["observations"] += 1
        decision, reason = directory.advance(obs, step, env.policy)
        if decision is None:
            terminal = reason or None
            break
        if decision.decision not in {"NAVIGATE", "CLICK", "WAIT", "SCROLL", "SCROLL_BACK"}:
            terminal = "Read-only action not available"
            break
        env.metrics["browser_actions"] += 1
        try:
            await controller.act(decision, env.options, read_only=True)
        except ValueError:
            # Reobserve only. Never synthesize a replacement action or a URL.
            env.metrics["action_errors"] += 1
        if p.get("resume_after") == step:
            # Dispose the entire context. Rehydrate the committed directory state,
            # current document and a fresh controller without stale element handles.
            url = page.url
            saved = json.dumps(directory.state)
            await page.context.close()
            page = await open_page()
            await env.visit(page, url)
            controller = Controller(env, page.context, page, {})
            directory = DirectoryCollection(route.entity, json.loads(saved))
            resumed = True
    result = directory_result(directory.state, terminal)
    records = result["directory"]["records"]
    env.metrics["recovery_actions"] = result["directory"]["recovery_actions"]
    return {
        "complete": result["verification"]["complete"],
        "rows": [row["cells"] for row in records],
        "recovered": resumed or bool(env.metrics["recovery_actions"]),
    }


class Chromium:
    def __init__(self):
        self.stack = AsyncExitStack()
        self.browser = None

    async def run(self, task, p, metrics):
        env = Environment(p, metrics)
        if not self.browser:
            playwright = await self.stack.enter_async_context(async_playwright())
            self.browser = await playwright.chromium.launch()
            self.stack.push_async_callback(self.browser.close)
        async with AsyncExitStack() as pages:

            async def open_page():
                ctx = await self.browser.new_context(service_workers="block", accept_downloads=False)
                pages.push_async_callback(ctx.close)
                ctx.set_default_timeout(3000)
                await ctx.route("**/*", env.serve)
                page = await ctx.new_page()
                page.on(
                    "response",
                    lambda response: env.responses.update({page: response})
                    if response.request.is_navigation_request()
                    else None,
                )
                return page

            page = await open_page()
            if task == "reading":
                return await reading(page, env, p)
            await env.visit(page, urljoin(ORIGIN, p.get("entry", "/")))
            if task == "catalog":
                return await catalog(open_page, page, env, p)
            if task == "render":
                schema = SchemaDefinition.model_validate(p["schema"]).model_dump(mode="json")
                result = await capture(page, schema, 250)
                metrics["observations"] += 1
                if result["truncated"]:
                    raise ValueError("Capture truncated")
                return normalize(result["records"], schema, page.url)
            return await probe(page, p, metrics)
