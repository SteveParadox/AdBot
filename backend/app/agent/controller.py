import asyncio
import time
from urllib.parse import urlsplit, urljoin
import httpx
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import Error as BrowserError

from ..config import settings
from ..browser import BrowserCrashed
from ..db import uid
from ..security import PolicyError
from .observe import Observer
from .interaction import InteractionEngine, ActionabilityTimeout
from .semantics import METADATA


class NavigationFailed(RuntimeError):
    pass


class Controller:
    def __init__(self, runner, context, page, memory):
        self.runner, self.context, self.page = runner, context, page
        self.observer = Observer()
        self.observer.frame_policy = getattr(runner, "policy", None)
        self.engine = InteractionEngine(min(runner.cfg["navigation_timeout_ms"], 3000))
        self.tabs = {"t1": {"page": page, "purpose": "Initial task page", "history": []}}
        self.active = "t1"
        self.memory = memory
        self.mutation = None
        self.dispatched_write = self.write_status = None
        self.egress_grant = None
        self.search_scope = None
        self._review_view = None
        self.creating = False
        self.crashed_pages = set()
        context.on("page", self.popup)
        self.watch_page(page)

    def watch_page(self, page):
        page.on("crash", lambda _: self.crashed_pages.add(page))
        page.on("dialog", self.dismiss_dialog)
        page.on("response", self.remember_response)
        page.on("framenavigated", self.commit_response)
        page.on("requestfailed", self.discard_response)

    async def dismiss_dialog(self, dialog):
        try:
            await dialog.dismiss()
        except BrowserError:
            # The context may have closed before this event could be handled.
            pass

    def check_page(self, page=None):
        page = page if page is not None else self.page
        if page.is_closed() or page in self.crashed_pages or not self.context.browser.is_connected():
            raise BrowserCrashed("Agent browser page closed, crashed or disconnected")

    def prune_tabs(self):
        for key, tab in list(self.tabs.items()):
            if key != self.active and tab["page"].is_closed():
                self.crashed_pages.discard(tab["page"])
                del self.tabs[key]

    def remember_response(self, response):
        if response.request == self.dispatched_write:
            self.write_status = response.status
        if response.request.is_navigation_request():
            for tab in self.tabs.values():
                if response.frame == tab["page"].main_frame:
                    tab.pop("pending_response", None)
                    disposition = response.headers.get("content-disposition", "").casefold()
                    if (response.status not in (204, 205) and not 300 <= response.status < 400
                            and not disposition.lstrip().startswith("attachment")):
                        tab["pending_response"] = response
                    break

    def discard_response(self, request):
        for tab in self.tabs.values():
            pending = tab.get("pending_response")
            if pending and pending.request == request:
                tab.pop("pending_response", None)

    def commit_response(self, frame):
        # A response alone is not a new document (downloads and no-content
        # responses may leave an earlier failed page fully visible).
        for tab in self.tabs.values():
            if frame == tab["page"].main_frame:
                pending = tab.pop("pending_response", None)
                if pending and pending.url.partition("#")[0] == frame.url.partition("#")[0]:
                    tab["last_response"] = pending
                break

    def popup(self, page):
        if not self.creating:
            asyncio.create_task(page.close())

    async def observe(self, *, directory=False, structure=False, research=False, _review_controls=None):
        from .collection_state import redact_url

        self._review_view = None
        self.check_page()
        self.prune_tabs()
        location = self.page.url
        policy = getattr(self.runner, "policy", None)
        if policy is not None and location != "about:blank":
            policy.check(location)
        planning = self.memory.get("planning", {})
        active = next(
            (n for n in planning.get("plan", {}).get("subtasks", []) if n["id"] == planning.get("active_subtask")), {}
        )
        data = await self.observer.observe(
            self.page, self.active, getattr(self.runner, "objective", "") + " " + active.get("description", ""),
            **({"directory": directory} if directory else {}),
            **({"structure": structure} if structure else {}),
            **({"research": True} if research else {}),
            **({"_review_controls": _review_controls} if _review_controls else {}),
        )
        if self.page.url != location:
            raise ValueError("Document location changed during observation. Reobserve before proceeding.")
        if research or structure or directory:
            response = self.runner.response_for(self.page)
            # A hash change or history.replaceState updates the address without
            # fetching a new document. Only a new main-frame response replaces it.
            data["http_status"] = response.status if response else None
        data["tabs"] = [
            {"tab_id": key, "url": redact_url(tab["page"].url), "purpose": tab["purpose"]} for key, tab in self.tabs.items()
        ]
        data["screenshot_path"] = (await self.runner.screenshot(self.page)
                                   if not directory or self.runner.options.get("visual_reasoning") else None)
        # Keep projection arguments private and bind them to this exact live
        # observation. A route may fall back after an initial catalog scan.
        self._review_view = {
            "observation": data, "fingerprint": data["fingerprint"], "tab": self.active,
            "documents": (self.observer.generation, tuple(self.observer.scopes)),
            "targets": self.observer.private_targets,
            "options": {"directory": directory, "structure": structure, "research": research,
                        "_review_controls": self.observer.control_scope},
        }
        return data

    async def observe_for_review(self, previous):
        view = self._review_view
        if (view is None or view["observation"] is not previous
                or view["fingerprint"] != previous.get("fingerprint")
                or view["tab"] != self.active or self.page.url != self.observer.observed_url
                or self.observer.pending_query is not None):
            raise ValueError("Page changed or observation superseded while awaiting review")
        current = await self.observe(**view["options"])
        # A different signed destination can have exactly the same public
        # representation. Compare raw metadata only in live controller memory,
        # never in a persisted fingerprint, exception or review payload.
        if (view["documents"] != self._review_view["documents"]
                or view["targets"] != self._review_view["targets"]):
            self._review_view = None
            await self.observer.discard_targets()
            raise ValueError("Page changed while awaiting review; replanning required")
        return current

    async def navigate(self, url):
        if url.startswith(("http://", "https://")):
            await self.runner.permitted(url)
        else:
            raise PolicyError("Navigation requires an absolute HTTP(S) URL")
        with self.engine.phase("loading", url=url):
            _, _, error = await self.runner.visit(self.page, url)
        if error:
            raise NavigationFailed("Navigation failed: " + error)
        self.tabs[self.active]["history"].append(self.page.url)

    def needs_review(self, decision, mode):
        if decision.decision == "ASK_USER":
            return True
        if decision.decision == "CLICK":
            return False
        return mode == "assisted" and decision.decision in {
            "NAVIGATE",
            "TYPE",
            "SEARCH",
            "PRESS_KEY",
            "SET_SLIDER", "SET_CHECKED",
            "SELECT_OPTION",
            "OPEN_TAB",
            "GO_BACK",
            "CLOSE_TAB",
        }

    async def route(self, route):
        request = route.request
        issued_grant = None
        try:
            self.runner.policy.check(request.url, navigation=request.is_navigation_request())
            if request.method not in {"GET", "HEAD"}:
                scope = getattr(self, "search_scope", None)
                if scope is not None:
                    from .search import approved_post_payload

                    if (request.method != "POST" or time.monotonic() >= scope["until"]
                            or request.redirected_from is not None or request.frame != scope["page"].main_frame
                            or scope["remaining"] <= 0 or self.egress_grant is not None
                            or not approved_post_payload(request.url, request.headers.get("content-type", ""),
                                                         request.post_data, scope["query"], scope["endpoints"])):
                        scope["blocked"] += 1
                        raise PolicyError("Request is outside the approved search-only POST scope")
                    await self.runner.permitted(request.url)
                    if (self.search_scope is not scope or time.monotonic() >= scope["until"]
                            or scope["remaining"] <= 0 or self.egress_grant is not None):
                        raise PolicyError("Search request authorization expired or was consumed")
                    scope["remaining"] -= 1
                    scope["approved"] += 1
                    # The forward proxy only sees individual HTTP requests. HTTPS
                    # goes through CONNECT, so it must not reserve an HTTP grant.
                    if urlsplit(request.url).scheme == "http":
                        issued_grant = ("POST", request.url, min(scope["until"], time.monotonic() + 5))
                        self.egress_grant = issued_grant
                    # Playwright routes the first request in a redirect chain.
                    # Fetch through the browser context's proxy without following
                    # redirects, and never hand a redirect back to the browser.
                    response = await route.fetch(
                        max_redirects=0, timeout=max(1, int((scope["until"] - time.monotonic()) * 1000))
                    )
                    try:
                        if 300 <= response.status < 400 and response.headers.get("location"):
                            scope["blocked"] += 1
                            raise PolicyError("Redirects are blocked for approved POST search")
                        await route.fulfill(response=response)
                    finally:
                        await response.dispose()
                    return
                else:
                    permit = self.mutation
                    actual = urlsplit(request.url)
                    if (
                        not permit
                        or not self.engine.dispatch_started
                        or time.monotonic() > permit["until"]
                        or (permit["method"] is not None and request.method != permit["method"])
                        or (
                            permit["destination"] is not None
                            and (actual.scheme, actual.netloc, actual.path) != permit["destination"]
                        )
                    ):
                        raise PolicyError("This request requires an active click submission")
                    self.egress_grant = (request.method, request.url, time.monotonic() + 5)
                    self.mutation = None
                    self.dispatched_write = request
            if request.is_navigation_request():
                await self.runner.permitted(request.url)
            await route.continue_()
        except Exception:
            await route.abort("blockedbyclient")
        finally:
            if issued_grant is not None and self.egress_grant is issued_grant:
                self.egress_grant = None

    def allow_proxy_method(self, method, url):
        grant = self.egress_grant
        if grant and grant[0] == method and grant[1] == url and grant[2] > time.monotonic():
            self.egress_grant = None
            return True
        return False

    async def act(self, decision, options, approved=False, *, read_only=False, prefer_navigation=False,
                  open_search=False):
        self.check_page()
        self.prune_tabs()
        self.engine.dispatch_started = False
        action = decision.decision
        result = {}
        before_url = self.page.url
        if action == "DOWNLOAD":
            return await self.download(decision, options)
        elif action == "NAVIGATE":
            await self.navigate(decision.url)
        elif (
            action in {"CLICK", "TYPE", "SEARCH", "HOVER", "FOCUS", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}
            or action == "PRESS_KEY"
            and decision.target
        ):
            observed = self.observer.registry.get(decision.target.element_id, (None, {}))[1]
            with self.engine.phase(
                "resolution",
                element_id=decision.target.element_id,
                role=observed.get("role"),
                accessible_name=observed.get("name"),
                strategy=observed.get("locator_strategy"),
                actionable=observed.get("actionable"),
            ):
                locator, element, binding = await self.observer.resolve(decision, self.page, self.active)
                from .planning import check_input_restrictions
                check_input_restrictions(decision, element, options)

            async def revalidate():
                # Trials, scrolling and policy checks can yield to a virtualized
                # list. Check the original semantic and physical identity again.
                _, _, current = await self.observer.resolve(decision, self.page, self.active)
                if current is not binding:
                    raise ValueError("Target changed since observation; inspect and replan")

            async def ordinary_link():
                if (action != "CLICK" or element.get("frame") or element.get("role") != "link"
                        or element.get("form") or not element.get("href") or urlsplit(element["href"]).fragment
                        or decision.input_method != "auto" or decision.expected_text
                        or self.needs_review(decision, "autonomous")):
                    return False
                from .semantics import ORDINARY_LINK
                return await binding.evaluate(ORDINARY_LINK)

            if prefer_navigation and read_only and await ordinary_link():
                await revalidate()
                await self.navigate(element["href"])
                return {"navigation_direct": True, "interaction": {
                    "changed": self.page.url != before_url, "verified": self.page.url != before_url,
                    "verification": "Authorized ordinary hyperlink navigated directly",
                }}
            if action == "CLICK" and element["role"] in {"checkbox", "radio", "switch", "option", "slider"}:
                if not options.get("allow_form_input", False):
                    raise ValueError("Enable form input before changing a selection control")
                if element["readonly"]:
                    raise ValueError("Read-only selection controls cannot be changed")
            if action == "SEARCH" and read_only and options.get("allow_read_search"):
                from .search import execute_scoped_search

                result = await execute_scoped_search(self, decision, locator, element, binding, options)
                if self.page.url != before_url:
                    self.runner.policy.check(self.page.url)
                    await self.runner.visit(self.page, self.page.url, navigate=False)
                    self.tabs[self.active]["history"].append(self.page.url)
                return result
            if action in {"TYPE", "SEARCH", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}:
                if not options["allow_form_input"]:
                    raise ValueError("Enable form input when creating the task")
                if element["type"] in {"password", "file"} or any(
                    x in element["name"].lower() for x in ("password", "credit card", "api key", "secret")
                ):
                    raise ValueError("Secret, payment and file fields are unavailable")
                if element["readonly"]:
                    raise ValueError("Read-only controls cannot be edited")
                if action in {"TYPE", "SEARCH"} and (
                    (
                        element["role"] not in {"textbox", "searchbox", "combobox", "spinbutton"}
                        and not (
                            element["tag"] == "input"
                            and element["type"] in {"date", "time", "month", "week", "datetime-local"}
                        )
                    )
                    or element["tag"] == "select"
                ):
                    raise ValueError("TYPE/SEARCH requires an observed editable text or numeric input")
                if action == "SET_SLIDER" and (element["role"] != "slider" or not element.get("slider")):
                    raise ValueError("SET_SLIDER requires an observed slider")
                if action == "SELECT_OPTION" and element["tag"] != "select":
                    raise ValueError(
                        "Custom selection requires observed options and native keyboard or click interaction"
                    )
                if action == "SELECT_OPTION" and not any(
                    not o["disabled"] and decision.option in {o["label"], o["value"]} for o in element["options"]
                ):
                    raise ValueError("Requested option is not an available observed choice")
                if action == "SET_CHECKED" and element["role"] not in {"checkbox", "radio", "switch"}:
                    raise ValueError("SET_CHECKED requires a checkbox, radio or switch")
                if action == "SET_CHECKED" and element["role"] == "radio" and not decision.checked:
                    raise ValueError("Select another observed radio instead of unchecking a radio")
                if action == "SEARCH":
                    form = element.get("form")
                    if not form or not form["search"] or form["method"] != "GET":
                        raise ValueError("SEARCH requires an observed GET search form")
                    await self.runner.permitted(form["action"])
            if action == "PRESS_KEY":
                if not element["focused"]:
                    raise ValueError("Focus the observed control before sending a targeted key")
                await self.keyboard_policy(decision, options, element)
            activation = action == "CLICK" or action == "PRESS_KEY" and decision.key in {"Enter", "Space"}
            if activation:
                if element.get("href"):
                    await self.runner.permitted(element["href"])
                form = element.get("form")
                if (
                    form
                    and (element["type"] == "submit" or action == "PRESS_KEY" and decision.key == "Enter")
                    and form["invalid_count"]
                ):
                    raise ValueError(
                        "Form validation is unresolved; inspect required fields and validation feedback before submission"
                    )
                if read_only:
                    if form:
                        raise PermissionError("Directory pagination cannot submit forms")
                elif form and form["method"] != "GET":
                    destination = urlsplit(await self.runner.permitted(form["action"]))
                    self.mutation = {
                        "method": form["method"],
                        "destination": (destination.scheme, destination.netloc, destination.path),
                        "until": time.monotonic() + 5,
                    }
                else:
                    # A JS button can submit without a form. Permit one policy-checked
                    # write during this click; revoke it as soon as the action ends.
                    self.mutation = {"method": None, "destination": None, "until": time.monotonic() + 5}
            try:
                result = await self.engine.perform(
                    self.observer.scope_for(element, self.page), decision, locator, self.active, binding=binding,
                    revalidate=revalidate,
                    require_content=read_only and action == "CLICK" and not open_search,
                )
                if self.dispatched_write is not None:
                    # A dispatched write with no observed result is ambiguous.
                    # Raising here preserves the runner's existing no-replay fence.
                    outcome = result["interaction"]
                    if (self.write_status is None or self.write_status >= 400 or not outcome["verified"]
                            or not (decision.expected_text or self.dispatched_write.is_navigation_request())):
                        raise ValueError("Write dispatched without confirmed UI response; inspect before retrying")
                    outcome["write_response_status"] = self.write_status
                result["semantic"] = {
                    "role": observed["role"],
                    "name": observed["name"],
                    "strategy": observed["locator_strategy"],
                    "element_id": observed["element_id"],
                    "context": observed["context"],
                    "actionable": observed["actionable"],
                }
                # Focus and dialog identifiers can also embed the original
                # page's private values. Redact before a navigation replaces it.
                result = self.observer.sanitize(result)
            except ActionabilityTimeout:
                # The trial dispatched no click. Only an unchanged ordinary link
                # can recover through the normal authorized navigation path.
                if not await ordinary_link():
                    raise
                try:
                    await revalidate()
                except PlaywrightTimeout as exc:
                    raise ValueError("Target changed after the failed click trial; reobserve") from exc
                await self.navigate(element["href"])
                return {
                    "navigation_recovery": True,
                    "interaction": {
                        "changed": self.page.url != before_url,
                        "verified": self.page.url != before_url,
                        "verification": "Observed link navigated after a failed pointer trial",
                    },
                }
            finally:
                self.mutation = None
                self.egress_grant = None
                self.dispatched_write = self.write_status = None
            if self.page.url != before_url:
                self.runner.policy.check(self.page.url)
                await self.runner.visit(self.page, self.page.url, navigate=False)
                self.tabs[self.active]["history"].append(self.page.url)
        elif action in {"SCROLL", "SCROLL_BACK", "PRESS_KEY", "WAIT"}:
            binding = None
            if action == "PRESS_KEY":
                if decision.key in {"Enter", "Space"}:
                    raise ValueError("Keyboard activation requires an observed focused target")
                await self.keyboard_policy(
                    decision, options, await self.page.evaluate("() => (" + METADATA + ")(document.activeElement)")
                )
            if decision.target:
                locator, _, binding = await self.observer.resolve(decision, self.page, self.active)
            else:
                locator = None
            result = await self.engine.perform(self.page, decision, locator, self.active, binding=binding)
        elif action == "OPEN_TAB":
            if len(self.tabs) >= settings().agent_max_tabs:
                raise ValueError("Tab budget exhausted; close a tab first")
            await self.runner.permitted(decision.url)
            previous_id, previous_page = self.active, self.page
            self.creating = True
            try:
                self.page = await self.context.new_page()
            finally:
                self.creating = False
            self.active = uid()[:8]
            self.tabs[self.active] = {"page": self.page, "purpose": decision.reason, "history": []}
            self.watch_page(self.page)
            try:
                await self.navigate(decision.url)
            except BaseException:
                failed_page = self.page
                del self.tabs[self.active]
                self.active, self.page = previous_id, previous_page
                try:
                    await failed_page.close()
                except Exception:
                    pass  # Preserve the navigation/cancellation error.
                raise
        elif action == "SWITCH_TAB":
            if decision.tab_id not in self.tabs:
                raise ValueError("Unknown tab")
            self.check_page(self.tabs[decision.tab_id]["page"])
            self.active = decision.tab_id
            self.page = self.tabs[self.active]["page"]
            await self.page.bring_to_front()
        elif action == "CLOSE_TAB":
            if decision.tab_id not in self.tabs or len(self.tabs) == 1:
                raise ValueError("Cannot close the last or an unknown tab")
            await self.tabs[decision.tab_id]["page"].close()
            del self.tabs[decision.tab_id]
            if self.active == decision.tab_id:
                self.active = next(iter(self.tabs))
                self.page = self.tabs[self.active]["page"]
        elif action == "GO_BACK":
            history = self.tabs[self.active]["history"]
            if len(history) < 2:
                raise ValueError("No prior URL in this tab")
            previous = history[-2]
            await self.navigate(previous)
            self.tabs[self.active]["history"] = history[:-2] + [previous]
        elif action == "OBSERVE" and decision.control_query:
            self.observer.request_controls(self.page, self.active, decision.control_query)
        elif action not in {"OBSERVE", "SUMMARIZE", "EXTRACT", "ASK_USER", "COMPLETE", "FAIL"}:
            raise ValueError("Unsupported action")
        self.mutation = None
        return result

    async def keyboard_policy(self, decision, options, element):
        from .planning import check_input_restrictions
        check_input_restrictions(decision, element, options)
        if element["sensitive"] and decision.key not in {"Tab", "Shift+Tab", "Escape"}:
            raise ValueError("Secret, payment and file fields are unavailable")
        if element["blocked_by_modal"] and decision.key not in {"Tab", "Shift+Tab", "Escape"}:
            raise ValueError("Focus must remain inside the active modal")
        editing = element["role"] in {
            "textbox",
            "searchbox",
            "combobox",
            "listbox",
            "slider",
            "spinbutton",
            "radio",
            "checkbox",
            "switch",
            "option",
        }
        if editing and decision.key not in {"Tab", "Shift+Tab", "Escape"}:
            if not options.get("allow_form_input", False):
                raise ValueError("Enable form input before sending keys to an editable control")
            if element["readonly"]:
                raise ValueError("Read-only controls cannot be edited with keyboard actions")

    async def download(self, decision, options):
        if not options["allow_downloads"]:
            raise ValueError("Downloads are disabled for this task")
        _, element, _ = await self.observer.resolve(decision, self.page, self.active)
        if not element.get("href"):
            raise ValueError("DOWNLOAD requires an observed link")
        url = element["href"]
        name = f"{self.runner.id}-{uid()}.bin"
        root = settings().artifact_dir
        root.mkdir(parents=True, exist_ok=True)
        path = root / name
        try:
            async with httpx.AsyncClient(
                proxy=self.runner.proxy,
                trust_env=False,
                timeout=20,
                headers={
                    "User-Agent": self.runner.user_agent,
                    "X-AdBot-Automation": "true",
                    "X-AdBot-Session": self.runner.id,
                },
            ) as client:
                for _ in range(6):
                    await self.runner.permitted(url)
                    async with client.stream("GET", url) as response:
                        if response.is_redirect:
                            url = urljoin(url, response.headers.get("location", ""))
                            continue
                        if response.status_code != 200:
                            raise ValueError("Download returned an unsuccessful response")
                        size = 0
                        with path.open("xb") as file:
                            async for chunk in response.aiter_bytes():
                                size += len(chunk)
                                if size > 10 * 1024 * 1024:
                                    raise ValueError("Download exceeds 10 MiB limit")
                                file.write(chunk)
                        return {"download_path": name, "bytes": size, "source_url": url}
                raise ValueError("Download redirect limit reached")
        except BaseException:
            path.unlink(missing_ok=True)
            raise
