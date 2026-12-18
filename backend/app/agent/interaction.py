"""Deterministic Playwright input, bounded state waits and auditable outcomes."""

import asyncio
import hashlib
import json
from decimal import Decimal, InvalidOperation
import random
import re
import time
from contextlib import contextmanager

from playwright.async_api import Error as BrowserError, TimeoutError as PlaywrightTimeout
from .. import polymorph
from .dom_context import ACTIVE_MODAL, FOCUSED_CONTROL, RENDERED_SURFACE
from .semantics import FORM_INVALID_COUNT, METADATA, SAFE_IMPLICIT_SUBMIT

VISIBLE_TEXT = "(" + RENDERED_SURFACE + ")()"
FOCUS = """() => {
 const e=(FOCUSED_CONTROL)(document);
 return {tag:e?.tagName,id:e?.id,role:e?.getAttribute('role')};
}""".replace("FOCUSED_CONTROL", FOCUSED_CONTROL)

STATE = "() => (" + RENDERED_SURFACE + ")('interaction')"


CONTROL_OUTCOME = r"""(e,{state,value,controls}) => {
 if(!e.isConnected)return false;
 const native=state==='checked'&&e.matches('input[type=checkbox],input[type=radio]');
 const summary=state==='expanded'&&e.tagName==='SUMMARY'&&e.parentElement?.tagName==='DETAILS';
 const actual=native?String(e.checked):summary?String(e.parentElement.open):e.getAttribute('aria-'+state);
 if(actual!==String(value))return false;
 const ids=(e.getAttribute('aria-controls')||'').split(/\s+/).filter(Boolean);
 if(ids.length>16 || (controls.length && JSON.stringify(ids)!==JSON.stringify(controls)))return false;
 return ids.every(id=>{
   const matches=e.getRootNode().querySelectorAll('#'+CSS.escape(id));
   if(matches.length!==1)return false;
   if(!['selected','expanded'].includes(state))return true;
   const node=matches[0];
   const visible=!!node.getClientRects().length&&getComputedStyle(node).visibility==='visible'&&
     (!node.checkVisibility||node.checkVisibility({opacityProperty:true,visibilityProperty:true}));
   return value?visible&&!node.closest('[hidden],[inert],[aria-hidden=true]'):!visible;
 });
}"""


def expected_state(control):
    """Infer only explicit binary transitions and single-choice selection."""
    if control["role"] in {"checkbox", "radio", "switch"} and control["checked"] in {True, False, "true", "false"}:
        return {"state": "checked", "value": control["role"] == "radio" or control["checked"] not in {True, "true"}}
    if control["role"] in {"tab", "option"} and control["selected"] is not None:
        return {"state": "selected", "value": True}
    if control["expanded"] is not None:
        return {"state": "expanded", "value": not control["expanded"]}
    if control["pressed"] in {"true", "false"}:
        return {"state": "pressed", "value": control["pressed"] == "false"}
    return None


def verification_method(action, activation, expected_text, expected_control, require_content):
    if expected_text:
        return "new expected text" if activation else "expected text"
    if expected_control:
        return "semantic control state"
    methods = {"TYPE": "input value", "FOCUS": "focus", "SET_SLIDER": "slider value",
               "SET_CHECKED": "checked state", "SELECT_OPTION": "selected option"}
    return methods.get(action, "URL or visible text change" if require_content else "observable UI change")


EDIT_FIELDS = ("tag", "type", "role", "name", "context", "labels", "labelledby", "placeholder",
               "disabled", "sensitive", "readonly", "blocked_by_modal")
OWNER_FIELDS = ("name", "method", "action", "target")

# Keep the per-key check next to the physical node. The check only
# returns a boolean, without copying field contents across the bridge.
KEY_GUARD = """e=>{
 const inspect=METADATA, form=e.form||e.closest('form'), root=e.getRootNode();
 const identity=m=>JSON.stringify([EDIT_FIELDS.map(k=>m[k]),OWNER_FIELDS.map(k=>m.form?.[k])]);
 const original=identity(inspect(e));
 return focus=>{
   if(!e.isConnected||root!==e.getRootNode()||form!==(e.form||e.closest('form')))return false;
   if(focus&&(!document.hasFocus()||e!==(FOCUSED_CONTROL)(document)))return false;
   const current=inspect(e);
   return current.actionable&&!current.readonly&&identity(current)===original;
 };
}""".replace("METADATA", METADATA).replace("EDIT_FIELDS", json.dumps(EDIT_FIELDS)).replace(
    "OWNER_FIELDS", json.dumps(OWNER_FIELDS)
).replace("FOCUSED_CONTROL", FOCUSED_CONTROL)


def editing_identity(element):
    """Stable context across keystrokes. The value and validation can change."""
    form = element.get("form") or {}
    return tuple(element.get(k) for k in EDIT_FIELDS), tuple(form.get(k) for k in OWNER_FIELDS)


def confirmation_count(visible, expected):
    """Count literal, whole-phrase UI signals, rejecting obvious negations.

    A positive occurrence only establishes a change of rendered UI. It
    cannot independently verify a transaction or the user's objective.
    """
    phrase = " ".join(expected.split())
    if not phrase:
        return 0
    text = " ".join(visible.split())
    start = r"(?<!\w)" if phrase[0].isalnum() else ""
    end = r"(?!\w)" if phrase[-1].isalnum() else ""
    negative = re.compile(r"(?:\b(?:no|not|never|without)|n['’]t)(?: (?:yet|been|be|currently|longer)){0,2} $", re.I)
    occurrences = re.finditer(start + re.escape(phrase) + end, text)
    return sum(not negative.search(text[max(0, found.start()-40):found.start()]) for found in occurrences)


class ActionabilityTimeout(PlaywrightTimeout):
    """The trial timed out before a real input action was dispatched."""


class InteractionEngine:
    MAX_SLIDER_KEYS = 24

    def __init__(self, timeout_ms=2000):
        self.timeout_ms = min(max(timeout_ms, 100), 5000)
        self.trace = []
        self.scroll_history = {}
        self.repeats = {}
        self.dispatch_started = False
        self.keyboard_hops = {}
        self.dialog_openers = {}

    @contextmanager
    def phase(self, name, **details):
        start, clock = time.time(), time.monotonic()
        item = {"phase": name, "started_at": start, **details}
        self.trace.append(item)
        try:
            yield
            item["status"] = "completed"
        except BaseException:
            item["status"] = "failed"
            raise
        finally:
            item["ended_at"] = time.time()
            item["duration_ms"] = round((time.monotonic() - clock) * 1000, 2)

    async def state(self, page):
        return await page.evaluate(STATE)

    async def wait_for_confirmation(self, page, text, previous_count):
        """Read through a document transition. Never repeat an input event."""
        with self.phase("waiting", condition="expected text", timeout_ms=self.timeout_ms):
            try:
                async with asyncio.timeout(self.timeout_ms / 1000):
                    while True:
                        try:
                            content = await page.evaluate(VISIBLE_TEXT)
                        except BrowserError as exc:
                            message = str(exc).lower()
                            if getattr(page, "page", page).is_closed() or not any(marker in message for marker in (
                                "execution context was destroyed", "cannot find context with specified id",
                                "execution context is not available",
                            )):
                                raise
                        else:
                            if confirmation_count(content, text) > previous_count:
                                return
                        await asyncio.sleep(0.075)
            except TimeoutError:
                pass  # Inspect a final snapshot, even if the text just arrived.

    async def changed(self, page, before, *, require_content=False):
        predicate = f"before => ({STATE})() !== before"
        argument = before
        if require_content:
            predicate = f"before => location.href !== before.url || {VISIBLE_TEXT} !== before.text"
            state = json.loads(before)
            argument = {key: state[key] for key in ("url", "text")}
        condition = "URL or visible text change" if require_content else "observable UI change"
        with self.phase("waiting", condition=condition, timeout_ms=self.timeout_ms):
            try:
                await page.wait_for_function(predicate, arg=argument, timeout=self.timeout_ms, polling=75)
                return True
            except PlaywrightTimeout:
                return False

    async def actionable(self, locator, pointer=False):
        await locator.wait_for(state="visible", timeout=self.timeout_ms)
        if not await locator.is_enabled():
            raise ValueError("Target is disabled")
        if pointer:
            # Playwright checks visibility, stability, enabled state and hit testing.
            try:
                await locator.click(trial=True, timeout=self.timeout_ms)
            except PlaywrightTimeout as exc:
                raise ActionabilityTimeout("Target could not receive pointer input before the action deadline") from exc

    async def type_keys(self, target, text, *, bound):
        # A single page-level keyboard.type() can continue into a second
        # field when an input handler moves focus. Keep each real keystroke
        # bound to one control under the original type operation's timeout.
        handle = target if bound else await target.element_handle(timeout=self.timeout_ms)
        if handle is None:
            raise ValueError("Keyboard target is missing")
        guard = None
        try:
            frame = await handle.owner_frame()
            guard = await handle.evaluate_handle(KEY_GUARD)
            if frame is None or not await guard.evaluate("allowed=>allowed(false)"):
                raise ValueError("Keyboard target is no longer editable")
            self.dispatch_started = True
            await handle.fill("", timeout=self.timeout_ms)
            await asyncio.sleep(polymorph.get_random_wait_time(0.05, 0.15))
            async with asyncio.timeout(self.timeout_ms / 1000):
                for char in text:
                    if not await guard.evaluate("allowed=>allowed(true)"):
                        raise ValueError("Keyboard target or focus changed while typing; inspect before continuing")
                    await frame.page.keyboard.type(char)
                if not await guard.evaluate("allowed=>allowed(false)"):
                    raise ValueError("Keyboard target changed after input; inspect before continuing")
        except TimeoutError as exc:
            raise ValueError("Keyboard input timed out; inspect the partial value") from exc
        finally:
            if guard is not None:
                await guard.dispose()
            if not bound:
                await handle.dispose()

    async def slider_state(self, target):
        meta = await target.evaluate(METADATA)
        slider = meta.get("slider")
        if not slider or not meta["actionable"] or meta["readonly"] or not await target.evaluate("e=>e.isConnected"):
            raise ValueError("Slider unavailable or read-only")
        try:
            current = Decimal(slider["current"])
            if not current.is_finite():
                raise ValueError("Invalid slider value")
            return slider, current, editing_identity(meta)
        except InvalidOperation as exc:
            raise ValueError("Slider has no readable numeric value") from exc

    async def set_slider(self, target, value):
        slider, current, identity = await self.slider_state(target)
        desired = Decimal(str(value))
        try:
            low, high = Decimal(slider["min"]), Decimal(slider["max"])
            if not low.is_finite() or not high.is_finite() or not low <= current <= high or not low <= desired <= high:
                raise ValueError("Slider value outside observed range")
            if slider["step"] not in (None, "any"):
                step = Decimal(slider["step"])
                base = Decimal(slider["base"]) if slider["native"] else low
                if not step.is_finite() or step <= 0 or (desired - base) % step:
                    raise ValueError("Slider value does not match observed step")
                if not slider["native"] and abs(desired - current) > self.MAX_SLIDER_KEYS * step:
                    raise ValueError("Slider adjustment exceeds the keyboard budget")
        except InvalidOperation as exc:
            raise ValueError("Invalid slider limits or step") from exc
        if desired == current:
            return True
        if slider["native"]:
            self.dispatch_started = True
            await target.fill(str(value), timeout=self.timeout_ms)
            return False
        if not await target.evaluate("e=>e.tabIndex>=0"):
            raise ValueError("Custom slider requires keyboard focus")
        # ARIA has no standard step attribute. Check each key against the
        # same physical control and stop immediately on unexpected movement.
        async with asyncio.timeout(self.timeout_ms / 1000):
            for _ in range(self.MAX_SLIDER_KEYS):
                key = "ArrowUp" if desired > current else "ArrowDown"
                self.dispatch_started = True
                await target.press(key, timeout=self.timeout_ms)
                updated, actual, latest = await self.slider_state(target)
                if identity != latest or any(updated[k] != slider[k] for k in ("min", "max", "step", "native")):
                    raise ValueError("Slider changed during adjustment")
                if actual == desired:
                    return False
                if not (current < actual < desired or desired < actual < current):
                    raise ValueError("Slider did not move toward the intended value")
                current = actual
        raise ValueError("Slider adjustment exceeded the keyboard budget")

    async def perform(self, page, decision, locator=None, tab_id="t1", binding=None, *, require_content=False,
                      revalidate=None):
        self.dispatch_started = False
        action = decision.decision
        target = binding if binding is not None else locator
        activation = action in {"CLICK", "SEARCH"} or action == "PRESS_KEY" and decision.key in {"Enter", "Space"}
        if decision.expected_text and not decision.expected_text.strip():
            raise ValueError("Expected UI text must be meaningful")
        control = await target.evaluate(METADATA) if activation and target is not None else None
        submitted = control and control.get("form") and (
            control["type"] in {"submit", "image"} or action == "SEARCH"
            or action == "PRESS_KEY" and decision.key == "Enter"
        )
        # The submitter itself can disappear on validation failure. Retain
        # only the live owner, never a selector that can retarget a new form.
        owner = await target.evaluate_handle("e=>e.form||e.closest('form')") if submitted else None
        try:
            return await self._perform(
                page, decision, locator, tab_id, binding, require_content=require_content,
                revalidate=revalidate, activation=activation, control=control, owner=owner,
            )
        finally:
            if owner is not None:
                await owner.dispose()

    async def _perform(self, page, decision, locator, tab_id, binding, *, require_content, revalidate,
                       activation, control, owner):
        action = decision.decision
        target = binding if binding is not None else locator
        idempotent = False
        expected_control = expected_state(control) if control and action != "SEARCH" and (
            action == "CLICK" or control["role"] in {"button", "tab", "option", "switch", "checkbox", "radio"}
        ) else None
        # A pointer trial can scroll and a click can focus an inert button.
        # Neither is evidence that activation produced the requested effect.
        require_content = require_content or (activation and not expected_control)
        before = await self.state(page)
        if action == "PRESS_KEY" and decision.key in {"Tab", "Shift+Tab"}:
            self.keyboard_hops[tab_id] = self.keyboard_hops.get(tab_id, 0) + 1
            if self.keyboard_hops[tab_id] > 32:
                raise ValueError("Keyboard traversal budget reached; focus a relevant observed control")
        else:
            self.keyboard_hops[tab_id] = 0
        dialogs_before = await self.dialogs(page)
        focus_before = await page.evaluate(FOCUS)
        # Use semantic action parameters, excluding the model's varying explanations.
        key = hashlib.sha256(
            (
                before
                + json.dumps(
                    {
                        k: decision.model_dump()[k]
                        for k in ("decision", "target", "direction", "key", "text", "input_method", "checked", "option", "slider_value")
                    },
                    sort_keys=True,
                )
            ).encode()
        ).hexdigest()
        if self.repeats.get(key, 0) >= 2:
            raise ValueError("Repeated interaction on unchanged UI; inspect and replan")
        self.repeats[key] = self.repeats.get(key, 0) + 1
        if len(self.repeats) > 100:
            self.repeats = {key: self.repeats[key]}
        with self.phase("action", action=action, input_method=decision.input_method):
            if locator is not None:
                await self.actionable(locator, action in {"CLICK", "HOVER"})
            if action == "CLICK":
                await asyncio.sleep(polymorph.get_random_wait_time(0.01, 0.03))
            elif action == "HOVER":
                await asyncio.sleep(polymorph.get_random_wait_time(0.01, 0.05))
            elif action in {"TYPE", "SEARCH"} and decision.input_method != "keyboard":
                await asyncio.sleep(polymorph.get_random_wait_time(0.05, 0.1))
            if activation:
                # Exclude any unrelated change during trial, scroll or waiting.
                before = await self.state(page)
            if action == "TYPE":
                idempotent = await target.evaluate(
                    "(e,q)=>(e.isContentEditable?e.textContent:e.value)===q", decision.text
                )
            initial = json.loads(before)
            if binding is not None and not await binding.evaluate("e=>e.isConnected"):
                raise ValueError("Target detached before input dispatch; reobserve")
            if revalidate is not None:
                # Even the pre-dispatch state read can yield to a virtual list.
                await revalidate()
            if (owner is not None and action == "PRESS_KEY" and decision.key == "Enter"
                    and not await target.evaluate(SAFE_IMPLICIT_SUBMIT)):
                raise ValueError("Implicit form submitter is ambiguous or overrides the form; choose an observed submitter")
            # Trial checks above dispatch no input. From this point a failed write
            # may have reached the page even if its confirmation was not observed.
            self.dispatch_started = False
            if action == "HOVER":
                await target.hover(timeout=self.timeout_ms)
            elif action == "FOCUS":
                idempotent = await target.evaluate("e=>e===e.getRootNode().activeElement")
                if binding is not None:
                    await asyncio.wait_for(binding.focus(), self.timeout_ms / 1000)
                else:
                    await target.focus(timeout=self.timeout_ms)
            elif action == "CLICK":
                self.dispatch_started = True
                await target.click(timeout=self.timeout_ms)
            elif action in {"TYPE", "SEARCH"}:
                if decision.input_method == "keyboard":
                    await self.type_keys(target, decision.text, bound=binding is not None)
                else:
                    self.dispatch_started = True
                    await target.fill(decision.text, timeout=self.timeout_ms)
                if action == "SEARCH":
                    from .search import CAN_SUBMIT_SEARCH

                    await asyncio.sleep(polymorph.get_random_wait_time(0.1, 0.2))
                    updated = await target.evaluate(METADATA)
                    if (not updated["actionable"] or updated["readonly"] or updated["invalid"]
                            or any(updated[k] != control[k] for k in ("type", "context", "role"))
                            or any((updated["form"] or {}).get(k) != (control["form"] or {}).get(k)
                                   for k in ("action", "method"))
                            or (updated["form"] or {}).get("invalid_count")
                            or not await target.evaluate(SAFE_IMPLICIT_SUBMIT)
                            or not await target.evaluate(CAN_SUBMIT_SEARCH)
                            or not await target.evaluate(
                                "(e,q)=>e.isConnected&&(e.isContentEditable?e.textContent:e.value)===q", decision.text)):
                        raise ValueError("Search input changed or failed validation; submission withheld")
                    await target.press("Enter", timeout=self.timeout_ms)
            elif action == "SELECT_OPTION":
                option = await target.evaluate("""(e,query)=>{
                    let found=null;
                    for(const o of e.options){
                        if(o.disabled||o.closest('optgroup[disabled]')||!(o.label===query||o.value===query))continue;
                        if(found)return null;
                        found={label:o.label,value:o.value,index:o.index,selected:o.selected};
                    }
                    return found;
                }""", decision.option)
                if option is None:
                    raise ValueError("Native option is unavailable or ambiguous")
                idempotent = option["selected"]
                if not idempotent:
                    self.dispatch_started = True
                    await target.select_option(index=option["index"], timeout=self.timeout_ms)
            elif action == "SET_SLIDER":
                try:
                    idempotent = await self.set_slider(target, decision.slider_value)
                except TimeoutError as exc:
                    # Keep post-dispatch timeouts on the runner's uncertain-write path.
                    raise ValueError("Slider verification timed out") from exc
            elif action == "SET_CHECKED":
                native = await target.evaluate("e=>e.matches('input[type=checkbox],input[type=radio]')")
                if native:
                    idempotent = await target.evaluate("(e,value)=>e.checked===value", decision.checked)
                    if not idempotent:
                        self.dispatch_started = True
                        await target.set_checked(decision.checked, timeout=self.timeout_ms)
                else:
                    current = await target.get_attribute("aria-checked")
                    if current not in {"true", "false"}:
                        raise ValueError("Custom boolean control has no supported checked state")
                    if (current == "true") != decision.checked:
                        self.dispatch_started = True
                        await target.click(timeout=self.timeout_ms)
                    else:
                        idempotent = True
            elif action == "PRESS_KEY":
                key_name = " " if decision.key == "Space" else decision.key
                self.dispatch_started = True
                if target is not None:
                    await target.press(key_name, timeout=self.timeout_ms)
                else:
                    await page.keyboard.press(key_name)
            elif action in {"SCROLL", "SCROLL_BACK"}:
                history = self.scroll_history.setdefault(tab_id, [])
                current = await page.evaluate("() => ({x:scrollX,y:scrollY})")
                if action == "SCROLL_BACK":
                    if not history:
                        raise ValueError("No previously viewed section in this tab")
                    await page.evaluate("p => scrollTo(p.x,p.y)", history.pop())
                else:
                    history.append(current)
                    del history[:-20]
                    if locator is not None:
                        await locator.scroll_into_view_if_needed(timeout=self.timeout_ms)
                        # Keep content clear of sticky navigation.
                        await locator.evaluate("e => e.scrollIntoView({block:'center',behavior:'instant'})")
                    else:
                        await page.mouse.wheel(
                            0,
                            int(page.viewport_size["height"] * random.uniform(0.5, 0.9))
                            * (1 if decision.direction == "down" else -1),
                        )
            elif action != "WAIT":
                raise ValueError("Unsupported interaction")
        # Explicit outcome waits supersede a second, generic change wait.
        value_check = action in {"TYPE", "FOCUS", "SELECT_OPTION", "SET_SLIDER"}
        specific_wait = expected_control or decision.expected_text or value_check
        changed = False if idempotent or specific_wait else await self.changed(page, before, require_content=require_content)
        focus_recovery = None
        if action == "PRESS_KEY" and decision.key in {"Tab", "Shift+Tab"}:
            dialogs = await self.dialogs(page)
            if dialogs and not dialogs[-1]["focus_contained"]:
                # Some native engines traverse browser chrome at a dialog edge.
                # Restore within the observed modal using real focus, once only.
                modals = page.locator(
                    "dialog[open]:modal:visible,dialog[open][aria-modal=true]:visible,[role=dialog][aria-modal=true]:visible,[role=alertdialog][aria-modal=true]:visible"
                )
                # After focus is lost, DOM order cannot establish top-layer
                # authority. Recover only a single unambiguous modal.
                if await modals.count() != 1:
                    raise ValueError("Modal focus authority is ambiguous; inspect and replan")
                modal = modals.first
                controls = await modal.locator(
                    "button,input,select,textarea,a[href],[tabindex],[contenteditable=true]"
                ).all()
                if decision.key == "Shift+Tab":
                    controls.reverse()
                for control in controls:
                    if (
                        await control.is_visible()
                        and await control.is_enabled()
                        and await control.evaluate("e=>e.tabIndex>=0&&!e.closest('[inert]')")
                    ):
                        await control.focus(timeout=self.timeout_ms)
                        focus_recovery = "Native focus restored within active modal after traversal left its scope"
                        break
                if not all(d["focus_contained"] for d in (await self.dialogs(page))[-1:]):
                    raise ValueError("Modal focus containment could not be restored")
        if action in {"SCROLL", "SCROLL_BACK"}:
            # Give the wheel/scroll event a render opportunity before inspecting lazy content.
            await page.evaluate(
                "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
            )
        if await page.locator('[aria-busy="true"]').count():
            with self.phase("loading", condition="aria-busy cleared", timeout_ms=self.timeout_ms):
                try:
                    await page.wait_for_function(
                        "() => !document.querySelector('[aria-busy=true]')", timeout=self.timeout_ms
                    )
                except PlaywrightTimeout:
                    pass
        if decision.expected_text:
            previous_count = confirmation_count(initial["text"], decision.expected_text) if activation else 0
            await self.wait_for_confirmation(page, decision.expected_text, previous_count)
        elif value_check and not idempotent:
            # Resolve focus and value transitions on a render turn. This
            # avoids waiting for an unrelated mutation of the visible text.
            with self.phase("waiting", condition="rendered control state", timeout_ms=self.timeout_ms):
                async with asyncio.timeout(self.timeout_ms / 1000):
                    await page.evaluate("() => document.hidden || new Promise(resolve => requestAnimationFrame(() => resolve()))")
        with self.phase("inspection"):
            after = await self.state(page)
            data = json.loads(after)
            verified = (data["url"] != initial["url"] or data["text"] != initial["text"]) if require_content else changed
            if action == "FOCUS":
                verified = await target.evaluate("e => e.getRootNode().activeElement===e")
            elif action == "TYPE":
                verified = await target.evaluate(
                    "(e,value)=>e.isConnected&&(e.isContentEditable?e.textContent:e.value)===value", decision.text
                )
            elif action == "SET_SLIDER":
                _, actual, _ = await self.slider_state(target)
                verified = actual == Decimal(str(decision.slider_value))
            elif action == "SET_CHECKED":
                verified = await target.evaluate(
                    "(e,value)=>e.isConnected&&(e.matches('input[type=checkbox],input[type=radio]')?e.checked===value:e.getAttribute('aria-checked')===String(value))",
                    decision.checked,
                )
            elif action == "SELECT_OPTION":
                verified = await target.evaluate(
                    """(e,option)=>e.isConnected&&[...e.selectedOptions].some(o=>
                        o.index===option.index&&o.value===option.value&&o.label===option.label)""",
                    option,
                )
            if expected_control:
                end = time.monotonic() + self.timeout_ms / 1000
                while True:
                    verified = await target.evaluate(
                        CONTROL_OUTCOME, {**expected_control, "controls": control["controls"]},
                    )
                    if verified or time.monotonic() >= end:
                        break
                    await asyncio.sleep(0.05)
                after = await self.state(page)
                data = json.loads(after)
            if decision.expected_text:
                verified = confirmation_count(data["text"], decision.expected_text) > previous_count and (
                    verified
                    if action in {"TYPE", "FOCUS", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"} or expected_control
                    else True
                )
            if owner is not None and initial["url"] == data["url"]:
                # A same-document submit can update a success banner and
                # signal a rejected field at the same time. Do not retry it.
                invalid = await owner.evaluate(f"f=>f?.isConnected ? ({FORM_INVALID_COUNT})(f) : 0")
                if invalid > control["form"]["invalid_count"]:
                    raise ValueError("Form validation conflicts with the observed result; inspect before retrying")
            if specific_wait:
                changed = data["text"] != initial["text"] or data["url"] != initial["url"]
                if expected_control or value_check:
                    changed = after != before or (value_check and not idempotent and verified)
            if action == "SCROLL" and not changed:
                history.pop()
            outcome = {
                "changed": changed,
                "content_changed": data["text"] != initial["text"],
                "verified": verified,
                "verification": verification_method(action, activation, decision.expected_text, expected_control, require_content),
                "state_digest": hashlib.sha256(after.encode()).hexdigest(),
                "scroll": {"y": data["y"], "height": data["height"]},
                "key": decision.key if action == "PRESS_KEY" else None,
                "focus_recovery": focus_recovery,
                "expected_control": expected_control,
                "focus_before": focus_before,
                "focus_after": await page.evaluate(FOCUS),
            }
            dialogs_after = await self.dialogs(page)
            opened = [d for d in dialogs_after if d["id"] not in {x["id"] for x in dialogs_before}]
            closed = [d for d in dialogs_before if d["id"] not in {x["id"] for x in dialogs_after}]
            for dialog in opened:
                self.dialog_openers[(tab_id, dialog["id"])] = (
                    await target.evaluate("e=>e.id||null") if target is not None else None
                )
            restored = []
            for dialog in closed:
                opener = self.dialog_openers.pop((tab_id, dialog["id"]), None)
                restored.append(outcome["focus_after"]["id"] == opener if opener else None)
            outcome["dialogs"] = {
                "opened": opened,
                "closed": closed,
                "focus_contained": not dialogs_after or dialogs_after[-1]["focus_contained"],
                "focus_restored": restored,
            }
        if decision.expected_text and not verified:
            raise ValueError("Expected UI text did not establish a new confirmation; inspect and replan")
        if action in {"SET_SLIDER", "SET_CHECKED", "SELECT_OPTION", "TYPE", "FOCUS"} and not verified:
            raise ValueError("Control state did not match the intended outcome; inspect and replan")
        if expected_control and not verified:
            raise ValueError("Expected semantic control state or controlled content did not appear")
        return {"interaction": outcome}

    async def dialogs(self, page):
        return await page.evaluate(
            """() => {
 const {dialogs,active,focused}=(ACTIVE_MODAL)(document);
 return [...dialogs.filter(e=>e!==active),...(active?[active]:[])].slice(-10).map((e,i)=>(
   {id:e.id||'unidentified-modal-'+i,focus_contained:e===focused}));
 }""".replace("ACTIVE_MODAL", ACTIVE_MODAL)
        )
