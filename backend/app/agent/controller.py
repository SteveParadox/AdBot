import asyncio
import time
from urllib.parse import urlsplit, urljoin
import httpx
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import Error as BrowserError

from ..config import settings
from ..browser import BrowserCrashed
from ..db import uid
from ..document_status import usable_document
from ..public_urls import redact_url
from ..security import PolicyError
from .observe import Observer
from .dom_context import FOCUSED_CONTROL
from .interaction import InteractionEngine, ActionabilityTimeout, editing_identity
from .navigation import Documents
from .semantics import METADATA


class NavigationFailed(RuntimeError):
    pass


class Controller:
    def __init__(self, runner, context, page, memory):
        self.runner, self.context, self.page = runner, context, page
        self.observer = Observer()
        self.documents = Documents(runner, memory)
        self._source_visit = None
        self.observer.frame_policy = getattr(runner, "policy", None)
        self.engine = InteractionEngine(min(runner.cfg["navigation_timeout_ms"], 3000))
        self.tabs = {"t1": {"page": page, "purpose": "Initial task page", "history": []}}
        self.active = "t1"
        self.memory = memory
        self.mutation = None
        self.dispatched_write = self.write_status = None
        self.effect_step = self.effect_key = self.effect_operation = None
        self.write_blocked = False
        self.egress_grant = None
        self.search_scope = None
        self.creating = False
        self.crashed_pages = set()
        context.on("page", self.popup)
        self.watch_page(page)

    def watch_page(self, page):
        page.on("crash", lambda _: self.crashed_pages.add(page))
        page.on("dialog", self.dismiss_dialog)
        page.on("response", self.remember_response)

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
        if (response.request.is_navigation_request() and response.status not in {204, 205}
                and not response.headers.get("content-disposition", "").lower().lstrip().startswith("attachment")):
            for tab in self.tabs.values():
                if response.frame == tab["page"].main_frame:
                    tab["last_response"] = response
                    break

    def popup(self, page):
        if not self.creating:
            asyncio.create_task(page.close())

    async def observe(self, *, directory=False, structure=False, research=False):
        self.check_page()
        self.prune_tabs()
        if getattr(self.runner, "options", {}).get("adaptive"):
            if directory or research or structure not in (False, "adaptive"):
                raise ValueError("Cannot mix observation scopes")
            structure = "adaptive"
        tab = self.tabs[self.active]
        response = tab.get("last_response")
        planning = self.memory.get("planning", {})
        active = next(
            (n for n in planning.get("plan", {}).get("subtasks", []) if n["id"] == planning.get("active_subtask")), {}
        )
        data = await self.observer.observe(
            self.page, self.active, getattr(self.runner, "objective", "") + " " + active.get("description", ""),
            **({"directory": directory} if directory else {}),
            **({"structure": structure} if structure else {}),
            **({"research": True} if research else {}),
        )
        if response is not tab.get("last_response") or tab is not self.tabs.get(self.active):
            raise ValueError("Document changed during observation")
        # Expanded and post-action observations can be checkpointed or
        # interrupted before the next plan. Apply the owner's current
        # prohibitions here too, without trusting a recovered plan.
        if hasattr(self.runner, "objective"):
            from .policy_memory import restrict_search_destinations

            restrict_search_destinations(self.memory, {
                "objective": self.runner.objective,
                "success_criteria": getattr(self.runner, "options", {}).get("success_criteria", ()),
            }, {**data, "elements": self.observer.restriction_controls} if structure == "adaptive" else data)
        # All routes, including general EXTRACT and directory traversal, use
        # the main document response. A fragment or history change cannot
        # turn a partial/error response into a fresh source.
        status = response.status if response is not None else None
        same = response is not None and response.url.partition("#")[0] == data["url"].partition("#")[0]
        data["http_status"] = status if same or not usable_document(status) else None
        if structure == "adaptive":
            data["visit_id"] = self._source_visit
        data["tabs"] = [
            {"tab_id": key, "url": redact_url(tab["page"].url), "purpose": tab["purpose"]} for key, tab in self.tabs.items()
        ]
        data["screenshot_path"] = (await self.runner.screenshot(self.page)
                                   if structure != "adaptive" and (not directory or self.runner.options.get("visual_reasoning"))
                                   else None)
        return data

    async def goto_document(self, url, *, page=None, **options):
        return await self.documents.goto(page or self.page, url, **options)

    def source_redirect(self, destination, observed):
        """Match a completed document read to this tab's latest response."""
        visit, self._source_visit = self._source_visit, None
        tab = self.tabs[self.active]
        if visit and tab["page"] is self.page and self.page.url == observed["url"]:
            status = self.documents.source_hop(tab.get("last_response"), destination, observed["url"])
            if status:
                return {"visit": visit, "status": status}

    async def navigate(self, url):
        self._source_visit = None
        if url.startswith(("http://", "https://")):
            await self.runner.permitted(url)
        else:
            raise PolicyError("Navigation requires an absolute HTTP(S) URL")
        with self.engine.phase("loading", url=url):
            _, visit, error = await self.runner.visit(self.page, url)
        if error:
            raise NavigationFailed("Navigation failed: " + error)
        self.tabs[self.active]["history"].append(self.page.url)
        self._source_visit = visit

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
            from .policy_memory import destination_restricted

            self.runner.policy.check(request.url, navigation=request.is_navigation_request())
            # Recheck actual browser traffic, including script-initiated reads
            # and redirected requests, independently of the proposed action.
            if destination_restricted(self.memory, request.url):
                raise PolicyError("Known task restriction blocks browser request")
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
                    # Consume before yielding. A second concurrent request
                    # cannot borrow the same click while SQL admission waits.
                    self.mutation = None
                    self.dispatched_write = request
                    try:
                        if request.redirected_from is not None or request.frame != self.page.main_frame:
                            raise PolicyError("Unexpected write origin or redirected browser submission")
                        await self.runner.permitted(request.url)
                        if hasattr(self.runner, "reserve_effect"):
                            self.effect_key = await self.runner.reserve_effect(
                                self.effect_step, request, permit.get("field_key"),
                            )
                            self.effect_operation = await self.runner.dispatch_effect(self.effect_step, self.effect_key)
                    except Exception:
                        self.write_blocked = True
                        raise
                    gate = getattr(self.runner, "gate", None)
                    if (time.monotonic() >= permit["until"] or self.dispatched_write is not request
                            or (gate is not None and not gate.is_set())
                            or not self.engine.dispatch_started):
                        raise PolicyError("Browser submission authorization expired")
                    if actual.scheme == "http":
                        issued_grant = (request.method, request.url, permit["until"])
                        self.egress_grant = issued_grant
                    # Browser redirect handling would silently resend a payload
                    # on 307/308. Consume exactly one request at this boundary.
                    response = await route.fetch(
                        max_redirects=0, max_retries=0,
                        timeout=max(1, int((permit["until"] - time.monotonic()) * 1000)),
                    )
                    try:
                        if 300 <= response.status < 400:
                            raise PolicyError("External submission returned a redirect")
                        await route.fulfill(response=response)
                    finally:
                        await response.dispose()
                    return
            if request.is_navigation_request():
                return await self.documents.read(route)
            await self.documents.resource(route)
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
                  open_search=False, target_page=None):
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
                if target_page:
                    await target_page.check_label(binding, element)

            async def ordinary_link():
                if (action != "CLICK" or element.get("frame") or element.get("role") != "link"
                        or element.get("form") or not element.get("href") or urlsplit(element["href"]).fragment
                        or decision.input_method != "auto" or decision.expected_text
                        or self.needs_review(decision, "autonomous")):
                    return False
                from .semantics import ORDINARY_LINK
                return await binding.evaluate(ORDINARY_LINK)

            activation = action == "CLICK" or action == "PRESS_KEY" and decision.key in {"Enter", "Space"}
            preview = False
            if activation:
                from .effect_policy import protect_activation, local_form_preview
                form = element.get("form")
                if (form and (element["type"] in {"submit", "image"} or action == "PRESS_KEY" and decision.key == "Enter")
                        and form["invalid_count"]):
                    raise ValueError(
                        "Form validation is unresolved; inspect required fields and validation feedback before submission"
                    )
                try:
                    protect_activation(self.runner, element)
                except PermissionError:
                    if read_only or not await local_form_preview(
                            self.runner, self.page, binding, element, decision, options):
                        raise
                    preview = True
            if prefer_navigation and read_only and await ordinary_link():
                await revalidate()
                await self.navigate(element["href"])
                return {"navigation_direct": True, "interaction": {
                    "changed": self.page.url != before_url, "verified": self.page.url != before_url,
                    "verification": "Authorized ordinary hyperlink navigated directly",
                }}
            if action == "CLICK" and (
                element["role"] in {"checkbox", "radio", "switch", "option", "slider"}
                or element["type"] in {"checkbox", "radio", "range"}
            ):
                if options.get("block_forms"):
                    raise PermissionError("Explicit task prohibition blocks form input")
                if not options.get("allow_form_input", False):
                    raise ValueError("Enable form input before changing a selection control")
                if element["readonly"]:
                    raise ValueError("Read-only selection controls cannot be changed")
            if action == "SEARCH" and read_only and options.get("allow_read_search"):
                from .search import execute_scoped_search

                async with self.documents.activation(self, element, expected_text=decision.expected_text):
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
            if activation:
                if element.get("href"):
                    await self.runner.permitted(element["href"])
                form = element.get("form")
                if read_only:
                    if form:
                        raise PermissionError("Directory pagination cannot submit forms")
                elif hasattr(self.runner, "objective") and (
                    element.get("href") or (form and form.get("method") == "GET")
                ):
                    # Neither a link nor an observed GET form grants an unobserved write.
                    self.mutation = None
                elif form and form["method"] != "GET":
                    from .submission_subject import observe_subject
                    destination = urlsplit(await self.runner.permitted(form["action"]))
                    self.mutation = {
                        "method": form["method"],
                        "destination": (destination.scheme, destination.netloc, destination.path),
                        "field_key": await observe_subject(binding, getattr(self.runner, "objective", "")),
                        "until": time.monotonic() + 5,
                    }
                else:
                    # A JS button can submit without a form. Permit one policy-checked
                    # write during this click; revoke it as soon as the action ends.
                    self.mutation = {"method": None, "destination": None, "until": time.monotonic() + 5}
            try:
                async with self.documents.activation(
                    self, element, activation or action == "SEARCH", expected_text=decision.expected_text,
                ):
                    result = await self.engine.perform(
                        self.observer.scope_for(element, self.page), decision, locator, self.active, binding=binding,
                        revalidate=revalidate,
                        require_content=read_only and action == "CLICK" and not open_search,
                    )
                if preview:
                    result["interaction"]["scope"] = "offline_preview"
                if self.write_blocked:
                    raise PermissionError("Browser submission was blocked before dispatch")
                if self.dispatched_write is not None:
                    # A dispatched write with no observed result is ambiguous.
                    # Raising here preserves the runner's existing no-replay fence.
                    outcome = result["interaction"]
                    from .effects import _accepted
                    if (not _accepted(self.write_status) or not outcome["verified"]
                            or not (decision.expected_text or self.dispatched_write.is_navigation_request())):
                        raise ValueError("Write dispatched without confirmed UI response; inspect before retrying")
                    outcome["write_response_status"] = self.write_status
                result["semantic"] = {
                    "role": element["role"],
                    "name": element["name"],
                    "strategy": element["locator_strategy"],
                    "element_id": element["element_id"],
                    "context": element["context"],
                    "actionable": element["actionable"],
                }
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
        elif action == "PRESS_KEY":
            result = await self.press_unbound_key(decision, options)
        elif action in {"SCROLL", "SCROLL_BACK", "WAIT"}:
            binding = None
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

    async def press_unbound_key(self, decision, options):
        if decision.key in {"Enter", "Space"}:
            raise ValueError("Keyboard activation requires an observed focused target")
        # document.activeElement stops at a shadow host or frame. Never send
        # editing keys based on the apparent permissions of the outer host.
        focused = await self.page.evaluate_handle(f"() => ({FOCUSED_CONTROL})(document)")
        try:
            async def inspect_focus():
                current = await focused.evaluate(
                    """e => {
                        if (!e?.isConnected || e!==(FOCUSED_CONTROL)(document))return null;
                        if (e.shadowRoot?.activeElement) return null;
                        return (METADATA)(e);
                    }""".replace("FOCUSED_CONTROL", FOCUSED_CONTROL).replace("METADATA", METADATA)
                )
                if not current:
                    raise ValueError("Focus changed or unavailable; use an observed focused target")
                unresolved = current["tag"] in {"iframe", "frame", "object", "embed"} or (
                    current["role"] == "generic" and current["tag"] not in {"body", "html"}
                )
                if unresolved and decision.key not in {"Tab", "Shift+Tab", "Escape"}:
                    raise ValueError("Keyboard input in an opaque scope requires an observed focused target")
                await self.keyboard_policy(decision, options, current)
                return editing_identity(current)

            original = await inspect_focus()

            async def check_focus():
                if original != await inspect_focus():
                    raise ValueError("Focused control changed; inspect before sending a key")

            return await self.engine.perform(self.page, decision, tab_id=self.active, revalidate=check_focus)
        finally:
            await focused.dispose()

    async def keyboard_policy(self, decision, options, element):
        from .planning import check_input_restrictions
        check_input_restrictions(decision, element, options)
        if element["sensitive"] and decision.key not in {"Tab", "Shift+Tab", "Escape"}:
            raise ValueError("Secret, payment and file fields are unavailable")
        if element["blocked_by_modal"] and decision.key not in {"Tab", "Shift+Tab", "Escape"}:
            raise ValueError("Focus must remain inside the active modal")
        native_editing = element.get("tag") in {"textarea", "select"} or (
            element.get("tag") == "input" and element.get("type") not in {"button", "submit", "reset", "image"}
        )
        editing = native_editing or (element.get("search_interface") or {}).get("editable") or element["role"] in {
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
            if element.get("disabled") or element.get("visible") is False:
                raise ValueError("Keyboard target is unavailable or disabled")
            if options.get("block_forms"):
                raise PermissionError("Explicit task prohibition blocks form input")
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
