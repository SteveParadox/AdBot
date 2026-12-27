"""Native ARIA semantics and identity-bound, observation-scoped targets."""

import asyncio
import hashlib
import json
import re
import time

from playwright.async_api import Error as BrowserError

from ..public_urls import redact_text as redact
from .memory import fingerprint
from .semantics import (
    BOUND_METADATA, COHERENT_SCOPE, CONTROL_SELECTOR, DOM, INSPECT_CONTROLS, MATCH_CONTROL, METADATA,
)

NEW_SCOPE = "({document,root:document.documentElement,nodes:new WeakMap(),next:0})"
SAME_SCOPE = "s=>s.document===document && s.root===document.documentElement"
CONTROL_WINDOW = 80

ARIA_ROLES = set(
    "alert alertdialog application article banner blockquote button caption cell checkbox code columnheader combobox complementary contentinfo definition deletion dialog directory document emphasis feed figure form generic grid gridcell group heading img insertion link list listbox listitem log main marquee math menu menubar menuitem menuitemcheckbox menuitemradio meter navigation none note option paragraph presentation progressbar radio radiogroup region row rowgroup rowheader scrollbar search searchbox separator slider spinbutton status strong subscript superscript switch tab table tablist tabpanel term textbox time timer toolbar tooltip tree treegrid treeitem".split()
)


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
        self.restriction_controls = []
        self.document = self.page = self.tab_id = None
        self.frame_policy = None
        self.scopes = {}
        self.frame_seq = 0
        self.generation = 0
        self.pending_query = None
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

    async def frame_allowed(self, frame, path=None):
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
                if path is not None:
                    context = meta.get("context") or {}
                    parts = [meta["name"], *(context.get(key) for key in (
                        "row_header", "item_label", "column_header", "legend", "heading"
                    ))]
                    path.append(" / ".join(dict.fromkeys(p[:100] for p in parts if p)))
            finally:
                await element.dispose()
            frame = frame.parent_frame
        return not frame.is_detached()

    async def collect_scopes(self, page, data):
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
                    path, after = [], []
                    if depth > 3 or not await self.frame_allowed(frame, path):
                        blocked += 1
                        continue
                    previous = next((k for k, (f, _, url) in old.items() if f == frame and url == frame.url), None)
                    # Reloading an iframe preserves both its Frame and its URL
                    # while invalidating the old document's execution context.
                    if previous:
                        try:
                            if not await old[previous][1].evaluate(SAME_SCOPE):
                                previous = None
                        except BrowserError:
                            previous = None
                    if previous:
                        key = previous
                        _, doc, _ = old.pop(key)
                    else:
                        self.frame_seq += 1
                        key = f"f{self.frame_seq}"
                        doc = await frame.evaluate_handle(NEW_SCOPE)
                    extra = await doc.evaluate(DOM, {"nodes": 6000 - nodes, "controls": 2000 - len(data["elements"])})
                    if frame.url != extra["source_url"] or not await self.frame_allowed(frame, after) or after != path:
                        blocked += 1
                        continue
                    info = {"id": key, "depth": depth, "name": frame.name[:100], "title": extra["title"][:100],
                            "path": path}
                    self.scopes[key] = (frame, doc, frame.url)
                    doc = None
                    nodes += extra["visited"]
                    roots += extra["open_shadow_roots"]
                    data["candidate_limit"] |= extra["candidate_limit"]
                    if extra.get("control_deadline"):
                        data["control_deadline"] = True
                    data["sensitive_values"].extend(extra["sensitive_values"])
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

    async def confirm_controls(self, page, candidates, results):
        """Discard changed controls. A scope change invalidates the whole read."""
        groups = {key: [] for key in (None, *self.scopes)}
        for i, (original, result) in enumerate(zip(candidates, results)):
            if result:
                _, _, position = result
                groups[original.get("frame", {}).get("id")].append((i, original, position))

        async def check(key):
            entries = groups[key]
            scope, document = page, self.document
            try:
                if key:
                    scope, document, url = self.scopes[key]
                    path = []
                    async with asyncio.timeout(1.5):
                        if scope.url != url or not await self.frame_allowed(scope, path):
                            return False
                    if entries and entries[0][1]["frame"]["path"] != path:
                        return False
                if not entries:
                    return await document.evaluate(COHERENT_SCOPE)
                targets = [[index, e["identity"]] for _, e, index in entries]
                updates = await scope.locator(CONTROL_SELECTOR).evaluate_all(INSPECT_CONTROLS, [document, targets])
            except BrowserError:
                if page.is_closed():
                    raise
                return False
            except (ValueError, TimeoutError):
                return False
            if updates is None or len(updates) != len(entries):
                return False
            for (i, e, _), current in zip(entries, updates):
                if not current or current[1] != e["association"] or current[0] != {
                    k: v for k, v in e.items() if k not in {"index", "identity", "frame", "shadow_depth", "association"}
                }:
                    results[i] = None
            return True

        if self.scopes and not all(await asyncio.gather(*(check(key) for key in self.scopes))):
            return False
        return await check(None)

    async def observe(self, page, tab_id, goal="", _retry=0, *, directory=False, structure=False, research=False):
        start = time.perf_counter()
        bindings = self.bindings
        self.bindings, self.registry, self.private_targets = {}, {}, {}
        self.restriction_controls = []
        await asyncio.gather(*(h.dispose() for h in bindings.values()), return_exceptions=True)
        same_document = False
        if self.document is not None and self.page == page:
            try:
                same_document = await self.document.evaluate(SAME_SCOPE)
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
            self.document = await page.evaluate_handle(NEW_SCOPE)
            self.generation += 1
        self.page, self.tab_id = page, tab_id
        query, self.pending_query = self.pending_query, None
        adaptive = structure == "adaptive"
        if adaptive and (directory or research or query):
            raise ValueError("An adaptive inventory is a separate read-only observation")
        expansion = {}
        if not same_document or page.url != self.observed_url:
            self.expanded_nodes.clear()
            self.expansions = 0
            if query:
                expansion["expansion"] = "document_changed"
                query = None
        self.observed_url = page.url
        data = await self.document.evaluate(DOM)
        coverage = await self.collect_scopes(page, data)
        deadline = data.pop("control_deadline", False)

        async def retry():
            self.pending_query = query
            result = await self.observe(
                page, tab_id, goal, _retry=1, directory=directory, structure=structure, research=research,
            )
            metrics = result["observation_metrics"]
            if deadline:
                metrics["control_scan_timeouts"] = 1 + metrics.get("control_scan_timeouts", 0)
            metrics["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
            metrics.pop("characters")
            metrics["characters"] = len(json.dumps(result, ensure_ascii=False))
            return result

        # A busy renderer can hit the time guard even on a small form. Use
        # the existing single retry before extraction or ARIA work. Node,
        # control and shadow limits by themselves never justify another scan.
        if deadline:
            if not _retry and (query or sum(not e["sensitive"] for e in data["elements"]) < CONTROL_WINDOW):
                return await retry()
            coverage["control_scan_timeouts"] = 1
        # Guard extraction before reading background data, even when a scoped
        # control expansion omits the dialog itself.
        modal = data.pop("blocking_modal")
        coverage["blocking_modal"] = modal
        coverage["viewport_truncated"] = data.pop("viewport_limited")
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
            key = (self.generation, revision, goal, page.url)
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
        if adaptive:
            from ..config import settings
            from .adaptive.observe import READ_INVENTORY, inventory

            snapshot = None if modal else await self.document.evaluate(READ_INVENTORY)
        elif structure and not modal:
            from ..config import settings
            from .structure import READ_STRUCTURE

            structural_groups = await page.evaluate(READ_STRUCTURE, {
                "rows": min(250, settings().agent_collection_batch_rows), "nodes": 1000,
                "individual": structure == "enumeration",
                "report": structure == "report",
            })
        directory_cache_hit = False
        if directory and not modal:
            from ..config import settings
            from .directory import READ_DIRECTORY, directory_link, pagination_element
            limit = settings().agent_collection_batch_rows
            arguments = {"limit": limit, "table": directory in {"table", "table rows"}}
            stamp = await self.document.evaluate(r"""s=>{
                if(!s.watch) {
                    s.revision=0;
                    s.watch=new MutationObserver(()=>s.revision++);
                    s.watch.observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true});
                    s.events=new AbortController();
                    for(const event of ['input','change','scroll','resize','load'])
                        addEventListener(event,()=>s.revision++,{capture:true,signal:s.events.signal});
                }
                if(s.watch.takeRecords().length)s.revision++;
                return [location.href,document.readyState,s.revision,scrollX,scrollY,innerWidth,innerHeight];
            }""")
            key = (tab_id, stamp, limit, arguments["table"])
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
        # Keep restrictions from the bounded scan even if a different window
        # of controls is selected for interaction. Never publish raw wire names.
        from .policy_memory import observed_query_keys
        if keys := observed_query_keys(all_elements):
            data["search_query_keys"] = keys
        for element in all_elements:
            element.pop("query_owner", None)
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
        limit = 12 if compact_directory else CONTROL_WINDOW
        eligible = [element for element in all_elements if not element["sensitive"]]
        if adaptive:
            # Keep the existing deterministic destination restrictions. No
            # control handles, editor values or private labels leave this read.
            self.restriction_controls = self.sanitize([{
                "role": e["role"], "name": e["name"], "href": e.get("href"),
                "search_interface": e.get("search_interface"),
                "form": {k: v for k, v in (e.get("form") or {}).items() if k in {"action", "search"}},
            } for e in eligible if e.get("href") or e.get("form")])
            eligible = []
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
                                  context.get("item_label") or "", context.get("column_header") or "",
                                  frame.get("name") or "", frame.get("title") or "", *frame.get("path", [])))
                return len(query.intersection(re.findall(r"\w+", label.casefold())))

            eligible = [e for e in eligible if e["visible"] and not e["blocked_by_modal"]
                        and node_key(e) not in self.expanded_nodes and score(e)]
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
        source_url = data.pop("source_url")
        semaphore = asyncio.Semaphore(8)
        retry_required = False

        async def inspect(element):
            nonlocal retry_required
            async with semaphore:
                # A missing target already forces a new observation. Don't
                # queue another window of ARIA waits for a disappearing page.
                if retry_required:
                    return None
                scope_id = element.get("frame", {}).get("id")
                scope, doc, url = self.scopes[scope_id] if scope_id else (page, self.document, source_url)
                index = positions[scope_id].get(element["identity"]) if scope_id in positions else element["index"]
                if (index is None or page.url != source_url or scope.url != url
                        or scope_id and scope.is_detached()):
                    retry_required = not _retry
                    return None
                locator = scope.locator(CONTROL_SELECTOR).nth(index)
                try:
                    snapshot = await locator.aria_snapshot(timeout=1500) if element["visible"] else ""
                    role, name, source = native_semantics(snapshot, element)
                    element = {
                        **{k: v for k, v in element.items() if k != "shadow_depth" or v},
                        "role": role,
                        "name": name,
                        "accessible_name": name,
                        "semantic_source": source,
                        "node_token": node_key(element),
                    }
                    binding = [doc, element["identity"]]
                    resolved, strategy, ambiguous = await self.locate(scope, locator, binding, element)
                    ambiguous = ambiguous or element["association"] is None
                    element["locator_strategy"], element["ambiguous"] = strategy, ambiguous
                    element["actionable"] = element["actionable"] and not ambiguous
                    return element, resolved, index
                except BrowserError:
                    if page.is_closed():
                        raise
                    retry_required = not _retry
                    return None

        results = await asyncio.gather(*(inspect(e) for e in candidates))
        coherent = not retry_required and await self.confirm_controls(page, candidates, results) and page.url == source_url
        if adaptive and coherent and not modal:
            # A changed passage can invalidate a verdict even when all
            # controls and the URL stayed identical. Share the single retry.
            coherent = snapshot == await self.document.evaluate(READ_INVENTORY) and page.url == source_url
        inspected = [item for item in results if item]
        if (not coherent or len(inspected) < len(candidates)) and _retry < 1:
            return await retry()
        if not coherent:
            raise ValueError("Page changed repeatedly during semantic observation; no coherent evidence available")
        if query:
            self.expansions += 1
            self.expanded_nodes.update(item[0]["node_token"] for item in inspected)
            expansion.update(expansion="matched" if inspected else "exhausted",
                             matching_remaining=len(eligible) - len(inspected))
        data["elements"] = [
            {k: v for k, v in item.items() if k not in {"association", "identity", "query_parameter"}} for item, _, _ in inspected
        ]
        data["url"], data["tab_id"] = source_url, tab_id
        data["form_state"] = hashlib.sha256(
            json.dumps(
                [
                    {k: e[k] for k in ("node_token", "value", "checked", "selected", "invalid", "association")}
                    for e, _, _ in inspected
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        self.structural_groups = {}
        if adaptive:
            read = inventory(
                snapshot, source=source_url, generation=self.generation, safe=self.safe_text,
                limit=min(250, settings().agent_collection_batch_rows), blocked=modal,
                incomplete=data["candidate_limit"] or coverage["blocked_frames"],
            )
            # The general view can contain form values or non-painted text.
            # Publish only the same bounded, screened source spans here.
            data.update(title=read["heading"], viewport_text="",
                        headings=[read["heading"]] if read["heading"] else [],
                        text="\n".join(row["quote"] for row in read["rows"])[:12000])
        data = self.sanitize(data)
        if adaptive:
            # The inventory screens every page-derived string (including
            # keys) before hashing. Never mutate an already-bound digest.
            data["inventory"] = read
        elif structure and not modal:
            from .structure import summarize_structure

            groups = self.sanitize(structural_groups)
            self.structural_groups = {group["id"]: group for group in groups}
            data["record_groups"] = summarize_structure(groups, goal if structure == "enumeration" else None)
        data["accessibility"] = "\n".join(
            f"- {e['role']} {json.dumps(e['name'])}" for e in data["elements"] if e["visible"]
        )[:6000]
        snapshot_key = fingerprint(data)[:10]
        for i, (private, locator, _) in enumerate(inspected):
            public = data["elements"][i]
            public["element_id"] = f"e{snapshot_key}_{i}"
            self.registry[public["element_id"]] = (locator, public)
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

    async def locate(self, page, fallback, binding, element):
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
        if context and context.get("item_label"):
            label = page.get_by_text(context["item_label"], exact=True)
            owners = page.locator('tr,[role=row],li,[role=listitem],article,[role=article]')
            scopes.insert(0, (owners.filter(has=label), "record label + "))
        if context and context.get("column_header"):
            column = int(context["column"])
            selector = f":is(td,th):nth-child({column})"
            # Only an explicit header in a simple table authorizes the position.
            # The locator must still resolve to the observed physical node.
            columns = [(scope.locator(selector), prefix + "column header + ") for scope, prefix in scopes]
            scopes = columns + scopes
        attempts = []
        for scope, prefix in scopes:
            if name and role != "generic":
                attempts.append((scope.get_by_role(role, name=name, exact=True), prefix + "role + accessible name"))
            for label in element["labels"][:2]:
                attempts.append((scope.get_by_label(label, exact=True), prefix + "associated label"))
            if element["placeholder"]:
                attempts.append((scope.get_by_placeholder(element["placeholder"], exact=True), prefix + "placeholder"))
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
            if await locator.evaluate_all(MATCH_CONTROL, binding):
                return locator, strategy, False
        count = await page.get_by_role(role, name=name, exact=True).count() if role != "generic" else 0
        if count > 1:
            # Opaque DOM/test IDs alone cannot disambiguate identical choices.
            return fallback, "conflicting semantic controls", True
        if element["test_id"]:
            candidate = page.get_by_test_id(element["test_id"])
            if await candidate.evaluate_all(MATCH_CONTROL, binding):
                return candidate, "test identifier", False
        if element["dom_id"]:
            candidate = page.locator("[id=" + json.dumps(element["dom_id"]) + "]")
            if await candidate.evaluate_all(MATCH_CONTROL, binding):
                return candidate, "unique DOM identifier", False
        return fallback, "bound DOM fallback", False

    def target(self, decision):
        if not decision.target or decision.target.element_id not in self.registry:
            raise ValueError("Action must reference an element from the latest observation")
        return self.registry[decision.target.element_id]

    async def bound_control(self, locator, document, element):
        """Pin only a used control. Recheck the live locator even for an existing pin."""
        key = element["element_id"]
        handle = self.bindings.get(key)
        new = handle is None
        if new:
            # Fetch the exact node that passed the observation check. Never
            # acquire a replacement by re-running a selector against the page.
            handle = await document.evaluate_handle("(s,token)=>s.pins?.[token]", element["identity"])
        try:
            current = await locator.evaluate_all(BOUND_METADATA, [document, element["identity"], handle])
            if not current or self.private_targets.get(key) is not element:
                raise ValueError("Target changed or detached since observation; reobserve")
            return self.bindings.setdefault(key, handle), current
        finally:
            if new and self.bindings.get(key) is not handle:
                await handle.dispose()

    async def current_frame(self, info):
        try:
            frame, document, url = self.scopes[info["id"]]
            path = []
            if (frame.url != url or not await self.frame_allowed(frame, path) or path != info["path"]
                    or not await document.evaluate(SAME_SCOPE)):
                raise ValueError("Frame changed or blocked by a modal")
            return document
        except (BrowserError, KeyError, ValueError) as exc:
            raise ValueError("Frame changed or detached; reobserve") from exc

    async def resolve(self, decision, page, tab_id):
        locator, _ = self.target(decision)
        element = self.private_targets[decision.target.element_id]
        frame = element.get("frame")
        document = await self.current_frame(frame) if frame else self.document
        if element["ambiguous"]:
            raise ValueError("Ambiguous semantic control target; inspect context or request clarification")
        if self.page != page or self.tab_id != tab_id or self.observed_url != page.url:
            raise ValueError("Target changed or detached since observation; reobserve")
        # A failed identity check is stale. Let actual Playwright failures,
        # including native lookup timeouts, reach the controller's recovery path.
        if not await locator.evaluate_all(MATCH_CONTROL, [document, element["identity"]]):
            raise ValueError("Target changed or detached since observation; reobserve")
        aria = await locator.aria_snapshot(timeout=1500)
        if element["locator_strategy"] in {"unique DOM identifier", "test identifier", "bound DOM fallback"}:
            scope = self.scope_for(element, page)
            if element["role"] != "generic" and await scope.get_by_role(
                element["role"], name=element["name"], exact=True
            ).count() > 1:
                raise ValueError("Ambiguous semantic control after observation; reobserve")
        # The document can remain attached while its host becomes hidden,
        # moves to another record or falls behind a modal during lookup.
        if frame:
            await self.current_frame(frame)
        handle, (current, binding) = await self.bound_control(locator, document, element)
        if self.observed_url != page.url or self.private_targets.get(decision.target.element_id) is not element:
            raise ValueError("Target changed or detached since observation; reobserve")
        if (binding != element["association"]
                or current.get("query_parameter") != element.get("query_parameter")):
            raise ValueError("Target relationships changed since observation; reobserve")
        role, name, _ = native_semantics(aria, current)
        keys = ("type", "safe", "disabled", "readonly", "href", "form", "expanded", "checked", "selected", "value", "blocked_by_modal",
                "context", "controls", "pressed", "busy", "required", "invalid", "validation_message",
                "description", "describedby", "labelledby", "labels", "placeholder")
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
        return locator, element, handle
