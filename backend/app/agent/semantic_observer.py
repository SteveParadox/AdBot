"""Native ARIA semantics and identity-bound, observation-scoped targets."""

import asyncio
import hashlib
import json
import re
import time

from playwright.async_api import Error as BrowserError

from .collection_state import COLLECTION_STATE, RENDER_REVISION, redact_url
from .memory import fingerprint
from .semantics import COHERENT_SCOPE, CONTROL_SELECTOR, DOM, METADATA

# Read the metadata and persistent document-local node identity in the same
# browser turn so a dynamic rerender cannot separate those observations.
BOUND_METADATA = """(element, state) => {
    if (!state.nodes.has(element)) state.nodes.set(element, ++state.next);
    return [metadata(element), state.nodes.get(element)];
}""".replace("metadata(element)", "(" + METADATA + ")(element,{modal:state.modal})")

ARIA_ROLES = set(
    "alert alertdialog application article banner blockquote button caption cell checkbox code columnheader combobox complementary contentinfo definition deletion dialog directory document emphasis feed figure form generic grid gridcell group heading img insertion link list listbox listitem log main marquee math menu menubar menuitem menuitemcheckbox menuitemradio meter navigation none note option paragraph presentation progressbar radio radiogroup region row rowgroup rowheader scrollbar search searchbox separator slider spinbutton status strong subscript superscript switch tab table tablist tabpanel term textbox time timer toolbar tooltip tree treegrid treeitem".split()
)


def redact(text):
    if "://" in text:
        text = re.sub(r"""(?i)https?://[^\s"'<>]+""", lambda match: redact_url(match[0]), text)
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~-]{12,}", r"\1[redacted]", text)
    text = re.sub(r"(?i)(\bauthorization\s*[:=]\s*)(?:(?:basic|bearer|token)\s+)?[^\s,;]+",
                  r"\1[redacted]", text)
    return re.sub(r"(?i)((?:(?:api|private)[_-]?key|pass[_-]?(?:word|wd|code)|token|secret|session(?:[_-]?id)?|"
                  r"\b(?:otp|pin|one[-_ ]?time[-_ ]?code)|"
                  r"signature|credential)\s*[:=]\s*)[^\s,;]+", r"\1[redacted]", text)


def native_semantics(snapshot, fallback):
    first = snapshot.splitlines()[0].strip() if snapshot else ""
    match = re.match(r'^- ([a-z][a-z0-9-]*)(?: ("(?:[^"\\]|\\.)*"))?', first)
    if not match or match[1] in {"text", "generic"}:
        return fallback["role"] if fallback["role"] in ARIA_ROLES else "generic", fallback["name"], "dom_fallback"
    try:
        name = json.loads(match[2]) if match[2] else ""
    except (ValueError, TypeError):
        return fallback["role"] if fallback["role"] in ARIA_ROLES else "generic", fallback["name"], "dom_fallback"
    return match[1], name, "playwright_aria"


class Observer:
    def __init__(self):
        self.registry, self.bindings, self.previous = {}, {}, {}
        self.private_targets = {}
        self.collection_projection = None
        self.document = self.page = self.tab_id = None
        self.frame_policy = None
        self.scopes = {}
        self.frame_seq = 0
        self.generation = 0
        self.pending_query = None
        self.control_scope = None
        self.expanded_nodes = set()
        self.expansions = 0
        self.observed_url = None
        self.secrets = []
        self.directory_cache = None
        self.structural_groups = {}
        self.research_cache = None
        self.previous_research = set()

    def scope_for(self, element, page):
        info = element.get("frame")
        if info:
            return self.scopes[info["id"]][0]
        return page

    async def frame_allowed(self, frame):
        # The browser route still enforces destination and method policy.
        # Only inspect descendants of already admitted, visible frame hosts.
        while frame.parent_frame:
            if frame.is_detached():
                return False
            if frame.url not in {"about:srcdoc", "about:blank"}:
                if not frame.url.startswith(("https://", "http://")) or self.frame_policy is None:
                    return False
                self.frame_policy.check(frame.url)
            element = await frame.frame_element()
            try:
                meta = await element.evaluate(METADATA)
                if not meta["visible"] or meta["disabled"] or meta["blocked_by_modal"]:
                    return False
            finally:
                await element.dispose()
            frame = frame.parent_frame
        return not frame.is_detached()

    async def collect_scopes(self, page, data, *, collection=False):
        old = self.scopes
        self.scopes = {}
        nodes = data.pop("visited")
        roots = data.pop("open_shadow_roots")
        blocked = timeouts = 0
        pending = [(f, 1) for f in page.main_frame.child_frames[:13]]
        scanned = 0
        # Share the former 12 x 500 ms ceiling. A slow but permitted child
        # can consume more of the window without extending the total budget.
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 6
        while (pending and scanned < 12 and nodes < 6000 and len(data["elements"]) < 2000
               and loop.time() < deadline):
            frame, depth = pending.pop(0)
            scanned += 1
            doc = None
            try:
                async with asyncio.timeout_at(min(loop.time() + 1.5, deadline)):
                    if depth > 3 or not await self.frame_allowed(frame):
                        blocked += 1
                        continue
                    previous = next((k for k, (f, _, url) in old.items() if f == frame and url == frame.url), None)
                    # Reloading an iframe preserves both its Frame and its URL
                    # while invalidating the old document's execution context.
                    if previous:
                        try:
                            if not await old[previous][1].evaluate(
                                "s=>s.document===document && s.root===document.documentElement"
                            ):
                                previous = None
                        except BrowserError:
                            previous = None
                    if previous:
                        key = previous
                        _, doc, _ = old.pop(key)
                    else:
                        self.frame_seq += 1
                        key = f"f{self.frame_seq}"
                        doc = await frame.evaluate_handle("({document,root:document.documentElement,nodes:new WeakMap(),next:0})")
                    extra = await doc.evaluate(DOM, {"nodes": 6000 - nodes, "controls": 2000 - len(data["elements"]),
                                                    "collection": collection})
                    if frame.url != extra["source_url"] or not await self.frame_allowed(frame):
                        blocked += 1
                        continue
                    info = {"id": key, "depth": depth, "name": frame.name[:100], "title": extra["title"][:100]}
                    self.scopes[key] = (frame, doc, frame.url)
                    doc = None
                    nodes += extra["visited"]
                    roots += extra["open_shadow_roots"]
                    data["candidate_limit"] |= extra["candidate_limit"]
                    data["sensitive_values"].extend(extra["sensitive_values"])
                    data["form_revisions"].extend(extra["form_revisions"])
                    data["elements"].extend({**entry, "frame": info} for entry in extra["elements"])
                    pending.extend((child, depth + 1) for child in frame.child_frames[:13])
            except TimeoutError:
                timeouts += 1
                blocked += 1
            except (BrowserError, ValueError):
                blocked += 1
            finally:
                if doc is not None:
                    await doc.dispose()
        await asyncio.gather(*(doc.dispose() for _, doc, _ in old.values()), return_exceptions=True)
        data["candidate_limit"] |= bool(pending or blocked)
        return {"blocked_frames": blocked, "frame_timeouts": timeouts, "frames_observed": len(self.scopes),
                "frame_limit": bool(pending), "open_shadow_roots": roots,
                "closed_shadow_roots": "unsupported", "scanned_nodes": nodes}

    def request_controls(self, page, tab_id, query):
        if self.page != page or self.tab_id != tab_id or self.observed_url != page.url:
            raise ValueError("Page changed before expansion; reobserve")
        terms = frozenset(re.findall(r"\w+", query.casefold()))
        if not terms or self.expansions >= 6:
            raise ValueError("Empty control query or observation expansion budget exhausted")
        self.pending_query = terms

    def safe_text(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "[redacted]")
        return redact(text)

    def sanitize(self, value):
        if isinstance(value, str):
            return self.safe_text(value)
        if isinstance(value, list):
            return [self.sanitize(v) for v in value]
        if isinstance(value, dict):
            return {k: self.sanitize(v) for k, v in value.items()}
        return value

    async def discard_targets(self):
        """Retire the current target set before yielding to browser cleanup."""
        handles = self.bindings
        self.bindings, self.registry, self.private_targets = {}, {}, {}
        await asyncio.gather(*(h.dispose() for h in handles.values()), return_exceptions=True)

    async def observe(self, page, tab_id, goal="", _retry=0, *, directory=False, structure=False, research=False,
                      _review_controls=None):
        start = time.perf_counter()
        await self.discard_targets()
        same_document = False
        if self.document is not None and self.page == page:
            try:
                same_document = await self.document.evaluate(
                    "s=>s.document===document && s.root===document.documentElement"
                )
            except BrowserError:
                pass
        if not same_document:
            if self.document is not None:
                if (self.directory_cache is not None or self.research_cache is not None) and self.page is not None and not self.page.is_closed():
                    try:
                        await self.document.evaluate("s=>{s.watch?.disconnect();s.researchWatch?.disconnect();s.events?.abort()}")
                    except BrowserError:
                        pass
                await self.document.dispose()
            self.directory_cache = None
            self.research_cache = None
            self.previous_research = set()
            self.document = await page.evaluate_handle("({document,root:document.documentElement,nodes:new WeakMap(),next:0})")
            self.generation += 1
        self.page, self.tab_id = page, tab_id
        if _review_controls is not None:
            if self.pending_query:
                raise ValueError("Control scope changed while awaiting review")
            query, excluded = _review_controls
        else:
            query, self.pending_query = self.pending_query, None
            excluded = self.expanded_nodes
        self.control_scope = None
        expansion = {}
        if not same_document or page.url != self.observed_url:
            self.expanded_nodes.clear()
            self.expansions = 0
            if _review_controls is not None:
                raise ValueError("Control document changed while awaiting review")
            if query:
                expansion["expansion"] = "document_changed"
                query = None
        self.observed_url = page.url
        # Interactive tasks can expose structural groups without switching
        # their ordinary form observation to the collection-only projection.
        collection = bool(directory or (structure and structure != "interactive"))
        if self.collection_projection != collection:
            self.previous.clear()
            self.collection_projection = collection
        data = await self.document.evaluate(DOM, {"nodes": 6000, "controls": 2000, "collection": collection})
        coverage = await self.collect_scopes(page, data, collection=collection)
        # Guard extraction before reading background data, even when a scoped
        # control expansion omits the dialog itself.
        modal = data.pop("blocking_modal")
        coverage["blocking_modal"] = modal
        coverage["viewport_truncated"] = data.pop("viewport_limited")
        if (research or directory) and not modal:
            # CSSOM changes and media queries can change visibility without a
            # DOM mutation. Keep the comparison local to the document handle.
            # Large views are re-read instead of caching a clipped prefix.
            rendered = await self.document.evaluate(RENDER_REVISION)
        if research and not modal:
            from .research import READ_RESEARCH, terms
            revision = await self.document.evaluate("""s => {
                if (!s.researchWatch) {
                    s.researchRevision = 0;
                    s.researchRoots = new WeakSet();
                    s.researchWatch = new MutationObserver(() => s.researchRevision++);
                    s.researchWatch.observe(document, {subtree:true, childList:true, characterData:true, attributes:true});
                }
                const roots=[document];
                for (let i=0; i<roots.length && i<64; i++) {
                    for (const node of [...roots[i].querySelectorAll('*')].slice(0,6000)) {
                        if (!node.shadowRoot) continue;
                        roots.push(node.shadowRoot);
                        if (!s.researchRoots.has(node.shadowRoot)) {
                            s.researchRoots.add(node.shadowRoot);
                            s.researchRevision++;
                            s.researchWatch.observe(node.shadowRoot, {subtree:true, childList:true, characterData:true, attributes:true});
                        }
                    }
                }
                if (s.researchWatch.takeRecords().length) s.researchRevision++;
                return s.researchRevision;
            }""")
            key = (self.generation, revision, rendered, goal, page.url)
            cached = self.research_cache
            hit = cached is not None and cached[0] == key and time.monotonic() - cached[1] < .75
            if hit:
                chunks = cached[2]
            else:
                chunks = await page.evaluate(READ_RESEARCH, sorted(terms(goal))[:100])
                # Reads cannot extend the lifetime of an evidence snapshot.
                self.research_cache = (key, time.monotonic(), chunks)
            # Ranking changes public chunks; retain the immutable cached scan.
            data["research_chunks"] = [dict(row) for row in chunks]
            data["research_cache_hit"] = hit
            signatures = {hashlib.sha256(row["quote"].encode()).hexdigest() for row in chunks}
            data["evidence_delta"] = {"added": len(signatures - self.previous_research),
                                      "removed": len(self.previous_research - signatures),
                                      "unchanged": signatures == self.previous_research}
            self.previous_research = signatures
        if structure and not modal:
            from ..config import settings
            from .structure import READ_STRUCTURE

            structural_groups = await page.evaluate(READ_STRUCTURE, {
                "rows": min(250, settings().agent_collection_batch_rows), "nodes": 1000,
                "individual": structure == "enumeration",
            })
        directory_cache_hit = False
        if directory and not modal:
            from ..config import settings
            from .directory import READ_DIRECTORY, directory_link, pagination_element
            limit = settings().agent_collection_batch_rows
            subject = directory.removeprefix("semantic:") if isinstance(directory, str) else ""
            arguments = {"limit": limit, "table": directory in {"table", "table rows"}, "subject": subject.casefold()}
            stamp = await self.document.evaluate(r"""s=>{
                const clean=s=>(s||'').replace(/\s+/g,' ').trim();
            """ + COLLECTION_STATE + r"""
                if(!s.watch) {
                    s.revision=0;
                    s.watch=new MutationObserver(()=>s.revision++);
                    s.watch.observe(document,{subtree:true,childList:true,characterData:true,attributes:true});
                    s.events=new AbortController();
                    for(const event of ['input','change','scroll','resize','load'])
                        addEventListener(event,()=>s.revision++,{capture:true,signal:s.events.signal});
                }
                if(s.watch.takeRecords().length)s.revision++;
                // selectedIndex, checked and value may change without a DOM mutation or input event.
                const scope=document.querySelector('main,[role=main]') || document.body;
                return [location.href,document.readyState,s.revision,scrollX,scrollY,innerWidth,innerHeight,
                        !!scope && collectionFiltered(scope)];
            }""")
            key = (self.generation, tab_id, stamp, rendered, limit, arguments["table"], subject)
            cached = self.directory_cache
            if cached is not None and cached[0] == key and time.monotonic() - cached[1] < 0.75:
                data["directory"] = cached[2]
                directory_cache_hit = True
            else:
                data["directory"] = await page.evaluate(READ_DIRECTORY, arguments)
                self.directory_cache = (key, time.monotonic(), data["directory"])
        secrets = data.pop("sensitive_values")
        self.secrets = secrets

        all_elements = data.pop("elements")
        def node_key(e):
            return f"{self.generation}:{e.get('frame', {}).get('id', 'top')}:{e['identity']}"

        words = set(re.findall(r"\w{3,}", goal.lower()))

        def priority(e):
            relevance = len(words & set(re.findall(r"\w{3,}", (e["name"] + " " + str(e["context"])).lower())))
            return (
                e["blocked_by_modal"],
                not e["visible"],
                e["role"] not in {"dialog", "alertdialog"},
                not e["focused"],
                not e["actionable"],
                not e["invalid"],
                bool(directory) and not modal and not pagination_element(e),
                not (bool(research or structure or directory) and e.get("role") in {"searchbox", "textbox", "combobox"}
                     and (e.get("search_interface", {}).get("search_semantics")
                          or e.get("form", {}) and e["form"].get("search"))),
                -relevance,
                not e["in_view"],
                e["role"] == "link",
                e["index"],
            )

        # A directory-only observation deliberately binds few controls. When
        # the scan found no batch, retain ordinary discovery controls instead.
        compact_directory = bool(directory and data.get("directory"))
        limit = 12 if compact_directory else 80
        eligible = [element for element in all_elements if not element["sensitive"]]
        if collection:
            eligible = [e for e in eligible if e["visible"] and (
                not e["search_interface"]["editable"] or e["search_interface"]["search_semantics"]
            )]
        if compact_directory and not query:
            # Bind forward controls and directory routes. Record extraction reads
            # the visible cards directly, so their individual links need no handles.
            entity = directory if isinstance(directory, str) else None
            eligible = [element for element in eligible if element["role"] in {"dialog", "alertdialog"} or (
                element["visible"] and (pagination_element(element) or directory_link(element, entity))
            )]
        if query:
            # Match only visible semantic labels, never executable selectors.
            def score(e):
                context = e.get("context") or {}
                frame = e.get("frame") or {}
                label = " ".join((e["name"], e["role"], context.get("heading") or "", context.get("name") or "",
                                  context.get("row_header") or "", context.get("legend") or "",
                                  frame.get("name") or "", frame.get("title") or ""))
                return len(query.intersection(re.findall(r"\w+", label.casefold())))

            eligible = [e for e in eligible if e["visible"] and not e["blocked_by_modal"]
                        and node_key(e) not in excluded and score(e)]
            limit = 12
            candidates = sorted(eligible, key=lambda e: (-score(e), priority(e)))[:limit]
        else:
            candidates = sorted(eligible, key=priority)[:limit]
        # CSS locators pierce shadow roots in composed order. A DOM traversal
        # visits light children first, so indexes can disagree even for siblings.
        # Resolve the document's physical tokens in one call per affected scope.
        positions = {}
        if coverage["open_shadow_roots"]:
            for key in {entry.get("frame", {}).get("id") for entry in candidates}:
                scope, doc = self.scopes[key][:2] if key else (page, self.document)
                try:
                    tokens = await scope.locator(CONTROL_SELECTOR).evaluate_all(
                        "(els,s)=>els.slice(0,2000).map(e=>s.nodes.get(e))", doc
                    )
                    positions[key] = {token: i for i, token in enumerate(tokens) if token}
                except BrowserError:
                    if page.is_closed():
                        raise
                    positions[key] = {}
        semaphore = asyncio.Semaphore(8)

        async def inspect(element):
            async with semaphore:
                scope = self.scope_for(element, page)
                doc = self.scopes[element["frame"]["id"]][1] if element.get("frame") else self.document
                scope_id = element.get("frame", {}).get("id")
                index = positions[scope_id].get(element["identity"]) if scope_id in positions else element["index"]
                if index is None:
                    return None
                locator = scope.locator(CONTROL_SELECTOR).nth(index)
                try:
                    handle = await locator.element_handle(timeout=1500)
                except BrowserError:
                    if page.is_closed():
                        raise
                    return None
                if handle is None:
                    return None
                try:
                    current, token = await handle.evaluate(BOUND_METADATA, doc)
                    if token != element["identity"] or current != {
                        k: v for k, v in element.items()
                        if k not in {"index", "identity", "frame", "shadow_depth", "publication"}
                    }:
                        await handle.dispose()
                        return None
                    physical_id = node_key(element)
                    element = {k: v for k, v in element.items() if k != "identity" and (k != "shadow_depth" or v)}
                    snapshot = await locator.aria_snapshot(timeout=1500) if element["visible"] else ""
                    role, name, source = native_semantics(snapshot, element)
                    element = {
                        **element,
                        "role": role,
                        "name": name,
                        "accessible_name": name,
                        "semantic_source": source,
                        "node_token": physical_id,
                    }
                    resolved, strategy, ambiguous = await self.locate(scope, locator, handle, element)
                    element["locator_strategy"], element["ambiguous"] = strategy, ambiguous
                    element["actionable"] = element["actionable"] and not ambiguous
                    return element, resolved, handle
                except BrowserError:
                    await handle.dispose()
                    if page.is_closed():
                        raise
                    return None
                except BaseException:
                    await handle.dispose()
                    raise

        inspected = [item for item in await asyncio.gather(*(inspect(e) for e in candidates)) if item]
        source_url = data.pop("source_url")
        try:
            coherent = await self.document.evaluate(COHERENT_SCOPE) and page.url == source_url
        except BrowserError:
            coherent = False
        if not coherent:
            await asyncio.gather(*(item[2].dispose() for item in inspected), return_exceptions=True)
            if _retry < 1:
                return await self.observe(page, tab_id, goal, _retry=1, directory=directory, structure=structure,
                                          research=research, _review_controls=_review_controls)
            raise ValueError("Page changed repeatedly during semantic observation; no coherent evidence available")
        if len(inspected) < len(candidates) and _retry < 1:
            await asyncio.gather(*(item[2].dispose() for item in inspected), return_exceptions=True)
            if _review_controls is None:
                self.pending_query = query
            retried = await self.observe(page, tab_id, goal, _retry=1, directory=directory, structure=structure,
                                         research=research, _review_controls=_review_controls)
            retried["observation_metrics"]["read_attempts"] = 2
            retried["observation_metrics"]["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
            return retried
        if query:
            # Approval must inspect the same query window, without consuming
            # another expansion or letting previously returned controls back in.
            self.control_scope = (query, frozenset(excluded))
            if _review_controls is None:
                self.expansions += 1
                self.expanded_nodes.update(item[0]["node_token"] for item in inspected)
            expansion.update(expansion="matched" if inspected else "exhausted",
                             matching_remaining=len(eligible) - len(inspected))
        data["elements"] = []
        for control, _, _ in inspected:
            # A read-side observation may need a search control. Its private
            # field contents are neither public evidence nor tool arguments.
            publication = control.pop("publication", {})
            public = {**control, **publication}
            if collection and public.get("context"):
                context = public["context"].copy()
                if context.get("heading") not in data["headings"]:
                    context["heading"] = ""
                public["context"] = context
            data["elements"].append(public)
        data["url"], data["tab_id"] = source_url, tab_id
        data["form_state"] = hashlib.sha256(
            json.dumps(
                {"revision": data.pop("form_revisions"), "controls": [
                    {k: e[k] for k in ("node_token", "checked", "selected", "invalid")}
                    for e in data["elements"]
                ]},
                sort_keys=True,
            ).encode()
        ).hexdigest()
        data = self.sanitize(data)
        self.structural_groups = {}
        if structure and not modal:
            from .structure import summarize_structure

            groups = self.sanitize(structural_groups)
            self.structural_groups = {group["id"]: group for group in groups}
            data["record_groups"] = summarize_structure(groups, goal if structure == "enumeration" else None)
        data["accessibility"] = "\n".join(
            f"- {e['role']} {json.dumps(e['name'])}" for e in data["elements"] if e["visible"]
        )[:6000]
        snapshot_key = fingerprint(data)[:10]
        for i, (private, locator, handle) in enumerate(inspected):
            public = data["elements"][i]
            public["element_id"] = f"e{snapshot_key}_{i}"
            self.registry[public["element_id"]] = (locator, public)
            self.bindings[public["element_id"]] = handle
            # Redaction is a presentation boundary, not target identity. Raw
            # metadata stays in this bounded, observation-scoped private map.
            self.private_targets[public["element_id"]] = {**private, "element_id": public["element_id"]}
        data["fingerprint"] = fingerprint(data)
        coverage["control_changes"] = self.control_changes(
            data, same_document, {node_key(e) for e in all_elements}, not data["candidate_limit"]
        )
        data["focus"] = next((e["element_id"] for e in data["elements"] if e["focused"]), None)
        data["dialogs"] = [
            {k: e[k] for k in ("element_id", "role", "name", "focused", "visible")}
            for e in data["elements"]
            if e["role"] in {"dialog", "alertdialog"} and e["visible"]
        ]
        data["feedback"] = [
            {"role": e["role"], "name": e["name"], "text": e["text"], "busy": e["busy"]}
            for e in data["elements"]
            if e["live"] and e["visible"] and not e["blocked_by_modal"]
        ][:10]
        data["observation_metrics"] = {
            "evidence_cache_hit": data.pop("research_cache_hit", False),
            **coverage, **expansion, "expansions_remaining": 6 - self.expansions,
            "candidates": len(all_elements),
            "included": len(data["elements"]),
            "truncated": data.pop("candidate_limit") or sum(not e["sensitive"] for e in all_elements) > len(inspected),
            "withheld_sensitive": sum(e["sensitive"] for e in all_elements),
            "changed_during_inspection": len(candidates) - len(data["elements"]),
            "read_attempts": _retry + 1,
            "collection_cache_hit": directory_cache_hit,
            "native_semantics": sum(e["semantic_source"] == "playwright_aria" for e in data["elements"]),
            "duration_ms": round((time.perf_counter() - start) * 1000, 2),
        }
        data["observation_metrics"]["characters"] = len(json.dumps(data, ensure_ascii=False))
        return data

    def control_changes(self, data, same_document, scanned, complete):
        """Compare bounded, sanitized states. A different top-k window is not evidence of removal."""
        previous = self.previous if same_document else {}
        fields = ("role", "name", "focused", "expanded", "pressed", "checked", "selected",
                  "invalid", "validation_message", "value", "disabled", "busy", "visible", "context")
        states = {self.private_targets[e["element_id"]]["node_token"]: {key: e[key] for key in fields}
                  for e in data["elements"]}
        changed = [value for key, value in states.items() if previous.get(key) != value]
        removed = [v for k, v in previous.items() if k not in scanned] if complete else []
        outside = {k: v for k, v in previous.items() if k not in states and k in scanned}
        # Do not report stale values from uninspected controls. Only retain
        # their prior states in memory to compare against a later window.
        self.previous = dict([*outside.items(), *states.items()][-128:])
        data["semantic_changes"] = changed[:12]
        data["removed_controls"] = self.sanitize([
            {"role": v["role"], "name": v["name"]} for v in removed[:8]
        ])
        first_seen = len(states.keys() - previous.keys())
        return {"first_seen": first_seen, "updated": len(changed) - first_seen,
                "removed": len(removed), "outside_window": len(outside), "scan_complete": complete}

    async def locate(self, page, fallback, handle, element):
        name, role = element["name"], element["role"]
        scopes = [(page, "")]
        context = element.get("context")
        if context and context["name"] and context["role"] in ARIA_ROLES - {"generic"}:
            scopes.insert(0, (page.get_by_role(context["role"], name=context["name"], exact=True), "context + "))
        if context and context["heading"]:
            scopes.insert(
                0,
                (
                    page.locator(context["tag"]).filter(
                        has=page.get_by_role("heading", name=context["heading"], exact=True)
                    ),
                    "context heading + ",
                ),
            )
        if context and context.get("legend"):
            scopes.insert(0, (page.get_by_role("group", name=context["legend"], exact=True), "fieldset + "))
        if context and context.get("row_header"):
            header = page.get_by_role("rowheader", name=context["row_header"], exact=True)
            scopes.insert(0, (page.get_by_role("row").filter(has=header), "row header + "))
        attempts = []
        for scope, prefix in scopes:
            if name and role != "generic":
                attempts.append((scope.get_by_role(role, name=name, exact=True), prefix + "role + accessible name"))
            for label in element["labels"][:2]:
                attempts.append((scope.get_by_label(label, exact=True), prefix + "associated label"))
            if element["placeholder"]:
                attempts.append((scope.get_by_placeholder(element["placeholder"], exact=True), prefix + "placeholder"))
        if element["test_id"]:
            attempts.append((page.get_by_test_id(element["test_id"]), "test identifier"))
        if element["dom_id"]:
            attempts.append((page.locator("[id=" + json.dumps(element["dom_id"]) + "]"), "unique DOM identifier"))
        if element["href"] and name:
            attempts.append(
                (
                    page.get_by_role(role, name=name, exact=True).and_(
                        page.locator("a[href=" + json.dumps(element["href"]) + "]")
                    ),
                    "role + name + destination",
                )
            )
        for locator, strategy in attempts:
            if await locator.evaluate_all("(nodes, original) => nodes.length === 1 && nodes[0] === original", handle):
                return locator, strategy, False
        count = await page.get_by_role(role, name=name, exact=True).count() if role != "generic" else 0
        return fallback, "bound DOM fallback", count > 1

    def target(self, decision):
        if not decision.target or decision.target.element_id not in self.registry:
            raise ValueError("Action must reference an element from the latest observation")
        return self.registry[decision.target.element_id]

    async def resolve(self, decision, page, tab_id):
        locator, _ = self.target(decision)
        element = self.private_targets[decision.target.element_id]
        handle = self.bindings[decision.target.element_id]
        document = self.document
        if element.get("frame"):
            frame, document, url = self.scopes[element["frame"]["id"]]
            try:
                if (frame.url != url or not await self.frame_allowed(frame)
                        or not await document.evaluate("s=>s.document===document")):
                    raise ValueError("Frame changed or blocked by a modal")
            except (BrowserError, ValueError) as exc:
                raise ValueError("Frame changed or detached; reobserve") from exc
        if element["ambiguous"]:
            raise ValueError("Ambiguous semantic target; inspect context or request clarification")
        if (self.page != page or self.tab_id != tab_id or self.observed_url != page.url
                or not await handle.evaluate("e=>e.isConnected")):
            raise ValueError("Target changed or detached since observation; reobserve")
        if not await locator.evaluate_all("(nodes,original)=>nodes.length===1&&nodes[0]===original", handle):
            raise ValueError("Target changed: locator resolved to a replaced control")
        current = await handle.evaluate(METADATA)
        role, name, _ = native_semantics(await locator.aria_snapshot(timeout=1500), current)
        keys = ("type", "safe", "disabled", "readonly", "href", "form", "expanded", "checked", "selected", "value", "blocked_by_modal",
                "context", "controls", "pressed", "busy", "required", "invalid", "validation_message",
                "description", "labels", "labelledby", "describedby", "placeholder")
        if decision.decision == "SET_SLIDER" and current.get("slider") != element.get("slider"):
            raise ValueError("Slider limits changed since observation; reobserve")
        if decision.decision == "SEARCH":
            keys = (*keys, "search_interface", "active_descendant")
        if decision.decision == "SELECT_OPTION":
            keys = (*keys, "options")
        if decision.decision == "PRESS_KEY":
            keys = (*keys, "focused", "active_descendant")
        if role != element["role"] or name != element["name"] or any(current[k] != element[k] for k in keys):
            raise ValueError("Target changed since observation; reobserve")
        if not current["actionable"]:
            raise ValueError("Target is hidden, disabled, sensitive, or outside the active modal")
        if not await document.evaluate(
            "s=>s.document===document && s.root===document.documentElement && s.observedForm===s.formReader(s)"
        ):
            raise ValueError("Form or document changed since observation; inspect before acting")
        return locator, element, handle
