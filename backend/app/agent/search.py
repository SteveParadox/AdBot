"""Scoped search eligibility and explicit query-only POST authorization.

A site owner's attestation is required for POST; HTTP method, names and page
markup cannot establish absence of side effects. Never infer a POST permit.
"""
import json
import re
from urllib.parse import parse_qsl, urlsplit
from typing import Literal

from pydantic import Field, model_validator

from ..schemas import Strict
from ..security import normalize
from .dom_context import RENDERED_SURFACE
from .rendering import PAINTED_LABEL


class ApprovedPostSearch(Strict):
    url: str = Field(min_length=8, max_length=1800)
    query_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
    verified_read_only: Literal[True]

    @model_validator(mode="before")
    @classmethod
    def require_attestation(cls, value):
        if isinstance(value, dict) and value.get("verified_read_only") is not True:
            raise ValueError("Explicit boolean read-only attestation is required")
        return value

    @model_validator(mode="after")
    def validate_endpoint(self):
        parsed = urlsplit(self.url)
        if parsed.query or parsed.fragment or "*" in self.url:
            raise ValueError("Use an exact POST search endpoint without query, fragment or wildcard")
        self.url = normalize(self.url)
        return self


def matching_post_endpoint(url, endpoints):
    try:
        if urlsplit(url).fragment or urlsplit(url).query:
            return None
        canonical = normalize(url)
    except (ValueError, TypeError, AttributeError):
        return None
    return next((item for item in endpoints if item.get("verified_read_only") is True
                 and item.get("url") == canonical), None)


def validate_post_endpoints(endpoints, policy):
    seen = set()
    for item in endpoints:
        validated = ApprovedPostSearch.model_validate(item).model_dump()
        url = policy.check(validated["url"])
        if url in seen:
            raise ValueError("Duplicate approved POST search endpoint")
        seen.add(url)


def approved_post_payload(url, content_type, body, query, endpoints):
    endpoint = matching_post_endpoint(url, endpoints)
    if not endpoint or not isinstance(body, str) or not isinstance(content_type, str):
        return False
    field = endpoint["query_field"]
    mime = content_type.split(";", 1)[0].strip().lower()
    try:
        if len(body.encode("utf-8")) > 4096:
            return False
        if mime == "application/json":
            # Keep duplicate keys visible, and distinguish objects from arrays.
            class ObjectPairs(list):
                pass
            pairs = json.loads(body, object_pairs_hook=ObjectPairs)
            if not isinstance(pairs, ObjectPairs):
                return False
        elif mime == "application/x-www-form-urlencoded":
            if re.search(r"%(?![0-9a-fA-F]{2})", body):
                return False
            pairs = parse_qsl(body, keep_blank_values=True, strict_parsing=True, max_num_fields=2,
                              encoding="utf-8", errors="strict")
        else:
            return False
    except (ValueError, TypeError, UnicodeError):
        return False
    return pairs == [(field, query)]


def search_interface(element, endpoints=()):
    """Return a candidate kind, never permission to send arbitrary requests."""
    if (not element.get("actionable") or element.get("visible") is False
            or any(element.get(key) for key in ("disabled", "readonly", "sensitive", "blocked_by_modal", "ambiguous"))
            or re.search(r"\b(password|passcode|pin|login|sign[ -]?in|register|credit card|payment|secret|token|email)\b",
                         " ".join(str(element.get(k) or "") for k in ("name", "placeholder")), re.I)):
        return None
    tag, role, kind = element.get("tag"), element.get("role"), element.get("type")
    hints = element.get("search_interface") or {}
    native = tag == "input" and kind in {"search", "text", ""}
    custom = (tag == "textarea" or hints.get("editable") is True) and role in {"searchbox", "textbox", "combobox"}
    if not (native or custom) or role not in {"searchbox", "textbox", "combobox"}:
        return None
    if not (role == "searchbox" or kind == "search" or hints.get("search_semantics") is True
            or (not hints and (element.get("form") or {}).get("search"))):
        return None
    form = element.get("form")
    if form:
        try:
            url = form.get("action") or ""
            if urlsplit(url).fragment:
                return None
            normalize(url)
        except ValueError:
            return None
        if form.get("method") == "POST":
            return "approved_post" if matching_post_endpoint(url, endpoints) else None
        if form.get("method") != "GET":
            return None
        return "native_get" if native else "scripted_get"
    return "scripted"


# null means the field's suggestions cannot be disambiguated within the
# inspection budget. Never fall through to implicit Enter in that state.
SUGGESTION_OPTIONS = r"""e => {
""" + PAINTED_LABEL + r"""
 const visible=n=>!!n.getClientRects().length && getComputedStyle(n).visibility==='visible' &&
   !n.closest('[hidden],[inert],[aria-hidden=true],[aria-disabled=true]') &&
   (!n.checkVisibility||n.checkVisibility({opacityProperty:true,visibilityProperty:true,
                                          checkOpacity:true,checkVisibilityCSS:true}));
 const references=['aria-controls','aria-owns'].map(a=>e.getAttribute(a)||'').join(' ');
 if(references.length>1024)return null;
 const ids=new Set(references.split(/\s+/).filter(Boolean));
 if(ids.size>16)return null;
 const roots=[], scope=e.closest('[role=search],search,form'), root=e.getRootNode();
 if(ids.size){
   // Explicit ownership takes precedence over nearby, unrelated menus.
   for(const id of ids){
     const matches=root.querySelectorAll('#'+CSS.escape(id));
     if(matches.length!==1)return null;
     roots.push(matches[0]);
   }
 }else if(scope){
   const fields=scope.querySelectorAll('input:not([type=hidden]),textarea,[role=searchbox],[role=combobox],[contenteditable=true]');
   const menus=scope.querySelectorAll('[role=listbox],[role=menu]');
   if(fields.length>16||menus.length>16)return null;
   if([...fields].some(field=>field!==e&&visible(field)&&!field.matches('input:is([type=submit],[type=button])')))return null;
   roots.push(...[...menus].filter(visible));
   if(roots.length>1)return null;
 }
 const options=new Set();
 const norm=s=>String(s||'').trim().replace(/\s+/g,' ').toLowerCase();
 for(const popup of roots){
   const nodes=popup.querySelectorAll('[role=option],[role=menuitem],a[href]');
   if(nodes.length>24)return null;
   for(const n of nodes){
     if(!visible(n))continue;
     if(!paintedLabel(n))return null;
     if(n.matches('a[href]')&&!n.closest('[role=listbox],[role=menu]'))return null;
     if(n.matches(':disabled,[download],input[type=file],input[type=image]')||
        ['formaction','formmethod','formtarget','formenctype','formnovalidate'].some(a=>n.hasAttribute(a)))return null;
     const label=norm(n.getAttribute('aria-label')||n.innerText);
     if(!label||label.length>180||norm(n.innerText)&&norm(n.innerText)!==label)return null;
     const refs=n.getAttribute('aria-labelledby');
     if(refs){
       if(refs.length>1024)return null;
       const ids=refs.trim().split(/\s+/), parts=[];
       if(ids.length>4)return null;
       for(const id of ids){
         if(!id)return null;
         const matches=root.querySelectorAll('#'+CSS.escape(id));
         if(matches.length!==1||!paintedLabel(matches[0]))return null;
         parts.push(matches[0].textContent);
       }
       if(norm(parts.join(' '))!==label)return null;
     }
     options.add(n);
     if(options.size>24)return null;
   }
 }
 return [...options];
}"""


SUGGESTIONS = r"""e => {
 const options=(SUGGESTION_OPTIONS)(e);
 const norm=s=>String(s||'').trim().replace(/\s+/g,' ');
 if(options===null)return null;
 return options.map(n=>({label:norm(n.getAttribute('aria-label')||n.innerText).slice(0,180),
                        role:n.getAttribute('role')||n.tagName.toLowerCase()}));
}""".replace("SUGGESTION_OPTIONS", SUGGESTION_OPTIONS)


SUGGESTION_TARGET = r"""(e,query) => {
 const options=(SUGGESTION_OPTIONS)(e);
 const norm=s=>String(s||'').trim().replace(/\s+/g,' ').toLowerCase();
 if(!options || !norm(query))return null;
 const found=options.filter(n=>norm(n.getAttribute('aria-label')||n.innerText)===norm(query));
 return found.length===1?found[0]:null;
}""".replace("SUGGESTION_OPTIONS", SUGGESTION_OPTIONS)


CAN_SUBMIT_SEARCH = """e => {
 const options=(SUGGESTION_OPTIONS)(e);
 return options?.length===0 && !e.getAttribute('aria-activedescendant') &&
   e.getAttribute('aria-expanded')!=='true' && !e.closest('[aria-busy=true]');
}""".replace("SUGGESTION_OPTIONS", SUGGESTION_OPTIONS)


SEARCH_BUTTON = r"""e => {
""" + PAINTED_LABEL + r"""
 const scope=e.closest('[role=search],search,form');
 if(!scope||!(CAN_SUBMIT_SEARCH)(e)) return null;
 const found=[...scope.querySelectorAll('button,[role=button],input[type=submit]')]
   .filter(n=>!!n.getClientRects().length&&getComputedStyle(n).visibility==='visible'&&!n.matches(':disabled')&&!n.closest('[hidden],[inert],[aria-hidden=true],[aria-disabled=true]')&&/^(search|find|go|submit search)$/i.test((n.getAttribute('aria-label')||n.innerText||n.value||'').trim())&&!['formaction','formmethod','formtarget','formenctype','formnovalidate'].some(a=>n.hasAttribute(a)));
 return found.length===1&&paintedLabel(found[0])?found[0]:null;
}""".replace("CAN_SUBMIT_SEARCH", CAN_SUBMIT_SEARCH)


SAFE_FORM = r"""e => {
 const form=e.form||e.closest('form');
 if(!form) return true;
 if(form.target&&form.target!=='_self') return false;
 if(e.matches('input,textarea')&&!e.name) return false;
 return [...form.elements].every(x=>x===e||x.disabled||
   (['submit','image'].includes(x.type)?
     !x.name&&x.type!=='image'&&!['formaction','formmethod','formtarget','formenctype','formnovalidate'].some(a=>x.hasAttribute(a)):
     !x.name&&!x.required&&!['password','file'].includes(x.type)));
}"""

SEARCH_STATE = "() => (" + RENDERED_SURFACE + ")('search')"


async def execute_scoped_search(controller, decision, locator, element, binding, options):
    """Type, inspect suggestions, optionally submit, then observe settled results."""
    import asyncio
    import time

    from playwright.async_api import Error as BrowserError
    from .discovery import search_query_allowed
    from .semantics import METADATA

    page, engine = controller.page, controller.engine
    frame = controller.observer.scope_for(element, page)
    endpoints = options.get("approved_post_search", [])
    query = decision.text
    kind = search_interface(element, endpoints)
    if not kind or not search_query_allowed(controller.runner.objective, query):
        raise ValueError("Search requires an eligible observed search control and objective-derived query")
    target = binding if binding is not None else locator
    live = await target.evaluate(METADATA)
    if search_interface(live, endpoints) != kind or live.get("form") != element.get("form"):
        raise ValueError("Search control changed since observation")
    initial_form = live.get("form") or {}
    initial_destination = (initial_form.get("method"), initial_form.get("action"))

    async def validate_input(*, filled=False):
        if frame is not page:
            path = []
            if not await controller.observer.frame_allowed(frame, path) or element["frame"]["path"] != path:
                raise ValueError("Search frame or host changed; reobserve")
        if not await target.evaluate("e=>e.isConnected"):
            raise ValueError("Search control detached; reobserve")
        current = await target.evaluate(METADATA)
        form = current.get("form") or {}
        if (search_interface(current, endpoints) != kind or current["context"] != live["context"]
                or not await target.evaluate(
                    """(e,b)=>b.form===(e.form||e.closest('form')) && b.root===e.getRootNode() &&
                      b.name===e.name && (!b.controls||b.controls===e.getAttribute('aria-controls')) &&
                      (!b.owns||b.owns===e.getAttribute('aria-owns'))""", ownership)
                or (form.get("method"), form.get("action")) != initial_destination
                or not await target.evaluate(SAFE_FORM)):
            raise ValueError("Search control or form changed; reobserve")
        if filled and (current["invalid"] or form.get("invalid_count")):
            raise ValueError("Search form validation is unresolved; reobserve")
        if filled and not await target.evaluate(
            "(e,q)=>(e.isContentEditable?e.textContent:e.value)===q", query
        ):
            raise ValueError("Search input no longer contains the intended query; reobserve")
        if kind == "approved_post" and await target.evaluate("e=>e.name||''") != matching_post_endpoint(
            form["action"], endpoints
        )["query_field"]:
            raise ValueError("Native POST search parameter changed; reobserve")
        return current
    if not await target.evaluate(SAFE_FORM):
        raise ValueError("Search form contains unrelated fields or ambiguous submission controls")
    if live.get("form"):
        await controller.runner.permitted(live["form"]["action"])
        if kind == "approved_post":
            endpoint = matching_post_endpoint(live["form"]["action"], endpoints)
            if await target.evaluate("e=>e.name||''") != endpoint["query_field"]:
                raise ValueError("Native POST search field does not match its approved query parameter")
    if controller.search_scope is not None or controller.mutation or controller.egress_grant:
        raise ValueError("Another browser request authorization is still active")
    budget = min(8.0, max(0.0, controller.runner.deadline - time.time() - 1))
    if budget <= 0:
        raise ValueError("Insufficient remaining time for search")
    scope = {"page": page, "query": query, "endpoints": endpoints, "until": time.monotonic() + budget,
             "remaining": 2, "approved": 0, "blocked": 0}
    pending = set()
    network = {"requests": 0, "finished": 0}

    def on_request(request):
        if request.resource_type in {"xhr", "fetch", "document"}:
            try:
                if request.frame != (page.main_frame if frame is page else frame):
                    return
            except BrowserError:
                return
            pending.add(request)
            network["requests"] += 1

    def on_done(request):
        if request in pending:
            pending.discard(request)
            network["finished"] += 1

    async def read_state():
        try:
            return await frame.evaluate(SEARCH_STATE)
        except BrowserError:
            if page.is_closed():
                raise
            return None

    async def suggestions():
        try:
            if await target.evaluate("e=>e.isConnected"):
                return await target.evaluate(SUGGESTIONS)
        except BrowserError:
            if page.is_closed():
                raise
        return None

    async def settle(before, seconds, *, inspect_suggestions=False):
        end = min(scope["until"], time.monotonic() + seconds)
        latest, previous, stable_since = None, None, time.monotonic()
        choices = []
        while time.monotonic() < end:
            await asyncio.sleep(0.1)
            latest = await read_state()
            if latest is None:
                continue
            choices = await suggestions() if inspect_suggestions else []
            signature = (latest["url"], latest["text"], latest["busy"], json.dumps(choices))
            if signature != previous:
                previous, stable_since = signature, time.monotonic()
            changed = latest["url"] != before["url"] or latest["text"] != before["text"]
            if (changed or choices or choices is None) and not latest["busy"] and not pending and time.monotonic() - stable_since >= 0.35:
                break
        return latest or before, choices

    async def click_scoped(script, arg=None):
        await validate_input(filled=True)
        if time.monotonic() >= scope["until"]:
            return False
        handle = await target.evaluate_handle(script, arg) if arg is not None else await target.evaluate_handle(script)
        try:
            control = handle.as_element()
            if control is None:
                return False
            metadata = await control.evaluate(METADATA)
            if (not metadata["actionable"] or metadata["sensitive"] or metadata["blocked_by_modal"]
                    or metadata["role"] not in {"option", "menuitem", "link", "button"}):
                return False
            # A visible string can disagree with the linked accessible name.
            label = " ".join(metadata["name"].split()).casefold()
            if arg is not None and label != " ".join(arg.split()).casefold():
                return False
            if arg is None and label not in {"search", "find", "go", "submit search"}:
                return False
            if metadata.get("href"):
                await controller.runner.permitted(metadata["href"])
            form = metadata.get("form")
            if form and (not live.get("form") or any(form[k] != live["form"][k] for k in ("action", "method"))):
                return False
            if time.monotonic() >= scope["until"]:
                return False
            await control.click(trial=True, timeout=min(engine.timeout_ms, max(1, int((scope["until"]-time.monotonic())*1000))))
            await validate_input(filled=True)
            # An asynchronous policy check must not authorize a replaced or
            # relabelled suggestion/button. Resolve the same unique control again.
            fresh = await target.evaluate_handle(script, arg) if arg is not None else await target.evaluate_handle(script)
            try:
                if fresh.as_element() is None or not await control.evaluate(
                    "(e,other)=>e.isConnected&&e===other", fresh
                ):
                    return False
                latest = await control.evaluate(METADATA)
                if any(latest.get(k) != metadata.get(k) for k in ("href", "role", "form", "name", "actionable", "sensitive", "blocked_by_modal")):
                    return False
                if time.monotonic() >= scope["until"]:
                    return False
                await control.click(timeout=min(engine.timeout_ms, max(1, int((scope["until"]-time.monotonic())*1000))))
                return True
            finally:
                await fresh.dispose()
        finally:
            await handle.dispose()

    before = await read_state()
    if before is None:
        raise ValueError("Search page changed before input")
    ownership = await target.evaluate_handle(
        """e=>({form:e.form||e.closest('form'),root:e.getRootNode(),name:e.name,
                controls:e.getAttribute('aria-controls'),owns:e.getAttribute('aria-owns')})"""
    )
    controller.search_scope = scope
    page.on("request", on_request)
    page.on("requestfinished", on_done)
    page.on("requestfailed", on_done)
    strategy, choices = "typed", []
    try:
        with engine.phase("search", interface=kind):
            await engine.actionable(locator)
            await validate_input()
            if binding is not None:
                _, _, current = await controller.observer.resolve(decision, page, controller.active)
                if current is not binding:
                    raise ValueError("Search control changed since observation")
            if time.monotonic() >= scope["until"]:
                raise ValueError("Search time budget expired before input")
            async def enter_query():
                if decision.input_method == "keyboard":
                    await engine.type_keys(target, query, bound=binding is not None)
                else:
                    engine.dispatch_started = True
                    await target.fill(query, timeout=engine.timeout_ms)

            await asyncio.wait_for(enter_query(), timeout=max(0.001, scope["until"]-time.monotonic()))
            after, choices = await settle(before, 1.8, inspect_suggestions=True)
            # A debounced search may be busy without any currently pending
            # fetch. Do not submit again while the first action is settling.
            if pending or after["busy"]:
                after, choices = await settle(before, 3.0, inspect_suggestions=True)
            changed = after["url"] != before["url"] or after["text"] != before["text"]
            if after["url"] != before["url"]:
                strategy = "live_navigation"
            elif pending or after["busy"]:
                strategy = "pending_results"
            elif changed and (kind.startswith("scripted") or network["finished"]):
                strategy = "live_results"
            elif choices is None:
                strategy = "ambiguous_suggestions"
            elif choices:
                if await click_scoped(SUGGESTION_TARGET, query):
                    strategy = "exact_suggestion"
                    after, choices = await settle(before, 3.0, inspect_suggestions=True)
                else:
                    strategy = "suggestions_observed"
            elif time.monotonic() < scope["until"]:
                current = await validate_input(filled=True)
                if current.get("form"):
                    await controller.runner.permitted(current["form"]["action"])
                await validate_input(filled=True)
                if kind.startswith("scripted") and await click_scoped(SEARCH_BUTTON):
                    strategy = "search_button"
                elif time.monotonic() < scope["until"]:
                    # Never let Enter implicitly pick an unrelated active option.
                    await validate_input(filled=True)
                    if not await target.evaluate(CAN_SUBMIT_SEARCH):
                        strategy = "suggestions_observed"
                    else:
                        await target.press("Enter", timeout=min(engine.timeout_ms, max(1, int((scope["until"]-time.monotonic())*1000))))
                        strategy = "enter"
                after, choices = await settle(before, 3.0, inspect_suggestions=True)
            final_snapshot = await read_state()
            final = final_snapshot or after
            content_changed = final["url"] != before["url"] or final["text"] != before["text"]
            # A spinner, selection, URL change or response is only a progress
            # signal. A busy/unfinished response is not yet settled.
            settled = final_snapshot is not None and not pending and not final["busy"]
            return {"interaction": {"changed": content_changed or bool(choices),
                                    "content_changed": content_changed,
                                    "verified": content_changed and settled,
                                    "verification": "Observed settled search content change, not evidence of task completion",
                                    "search": {"interface": kind, "strategy": strategy,
                                               "suggestions": (choices or [])[:12], "requests": network["requests"],
                                               "responses": network["finished"], "pending": len(pending),
                                               "settled": settled,
                                               "approved_posts": scope["approved"], "blocked_posts": scope["blocked"]}}}
    finally:
        page.remove_listener("request", on_request)
        page.remove_listener("requestfinished", on_done)
        page.remove_listener("requestfailed", on_done)
        controller.search_scope = None
        controller.egress_grant = None
        controller.mutation = None
        await ownership.dispose()
