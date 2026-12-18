"""Read-only directory collection using visible records and the existing controller."""
from datetime import datetime, timezone
import hashlib
import json
import re
from urllib.parse import urlsplit

from . import classification
from .classification import (
    classification_scope, direct_assessment, grounded_assessment, safe_excerpt, same_label, verdict_digest,
)
from .collection_state import COLLECTION_STATE, filtered_url, same_partial_view, sensitive_url
from .contracts import Decision, Target
from .offline_collection import METHOD as OFFLINE_METHOD
from .progress import canonical_url
from .qualifiers import evidence_view
from .routing import collection_kinds, collection_role, collection_topic, directory_intent, words  # noqa: F401
from .table_coverage import TABLE_COVERAGE, table_progress

_FORWARD = re.compile(r"(?:next(?: page| results| products| tools| articles| prompts)?(?:[ \u2192\u203a\u00bb]+)?|(?:load|show) more(?: results| tools| products| articles| prompts| entries)?)", re.I)
_PAGE = re.compile(r"(?:page\s+)?(\d+)", re.I)
_CATALOG_LABEL = re.compile(r"(?:(?:browse|view|explore) )?(?:all )?(?:tools?|products?|directory|articles?|tables?|prompts?|rankings?|guides?|collections?|reviews?)(?: (?:catalog|directory|library))?")


def pagination_element(element):
    if element.get("role") not in {"button", "link"}:
        return False
    region = (element.get("context") or {}).get("name", "")
    return ("next" in (element.get("rel") or "").split() or bool(_FORWARD.fullmatch(element.get("name", "").strip()))
            or bool(re.search(r"pag(?:e|ination)|results", region, re.I) and _PAGE.fullmatch(element.get("name", "").strip())))


# DOM reads only. Skip hidden/sensitive containers and bound both cardinality and output.
READ_DIRECTORY = r"""options => {
 const {limit=250, table=false, subject=""} = options || {};
 const scope = document.querySelector('main,[role=main]') || document.body;
 if (!scope) return null;
 const clean = s => (s || '').replace(/\s+/g, ' ').trim();
""" + COLLECTION_STATE + TABLE_COVERAGE + r"""
 const visible = e => shown(e) && !e.closest('form,nav,aside,footer,[role=navigation]');
 const filtered = collectionFiltered(scope);
 const totalPattern = /^(?:showing\s+(?:\d+\s*[-\u2013]\s*)?\d+\s+(?:of|out of)\s+|total:\s*)?([\d,]+)\s+(?:matching\s+)?(tools|products|results?|entries|articles|items?|rows?|records?|listings?|rankings|guides|collections|reviews|prompts)(?:\s+found)?[.]?$/i;
 const subjectTotal = /^(?:showing\s+(?:\d+\s*[-\u2013]\s*)?\d+\s+(?:of|out of)\s+|total:\s*)?([\d,]+)\s+(?:matching\s+)?(.+?)(?:\s+found)?[.]?$/i;
 const parseTotal = text=>{
   const aggregate=/^(?:showing\s+(?:\d+\s*[-–]\s*)?\d+\s+(?:of|out of)\s+|total:\s*)([\d,]+)\.?$/i.exec(text);
   if (aggregate) return [text,aggregate[1],'results'];
   const named = subject && subjectTotal.exec(text);
   if (named && named[2].toLowerCase()===subject) return named;
   return totalPattern.exec(text);
 };
 const countNodes = [...scope.querySelectorAll('p,caption,output,[role=status],[aria-live],[data-total-results]')]
   .filter(e=>!e.closest('article,[role=listitem],li,tr,[itemscope]'));
 const totals = countNodes.slice(0,500).filter(visible)
   .map(e=>[e,parseTotal(clean(e.innerText))]).filter(([,match])=>match);
 const first = totals[0]?.[1];
 const total = first && totals.every(([e,match])=>{
   const count = Number(match[1].replace(/,/g,''));
   const range = /^showing\s+(?:(\d+)\s*[-–]\s*)?(\d+)/i.exec(match[0]);
   return readable(e) && /^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(match[1]) &&
     Number.isSafeInteger(count) && (!range || (Number(range[1] || 0)<=Number(range[2]) && Number(range[2])<=count)) &&
     match[1]===first[1] && match[2].toLowerCase()===first[2].toLowerCase();
 }) ? first : null;
 const incompleteCount = countNodes.length>500 || (totals.length>0 && !total);
 const reported = total ? Number(total[1].replace(/,/g,'')) : null;
 const candidates = [...scope.querySelectorAll('a[href],button,[role=button],[role=link]')];
 const controlVisible = shown;
 const controlName = e=>clean(e.getAttribute('aria-label') || e.innerText);
 const forward = candidates.filter(e=>controlVisible(e) && (e.rel?.split(/\s+/).includes('next') ||
   /^(?:next(?: page| results| products| tools| articles| prompts)?(?:[ \u2192\u203a\u00bb]+)?|(?:load|show) more(?: results| tools| products| articles| prompts| entries)?)$/i.test(controlName(e))));
 const pagination = [...scope.querySelectorAll('nav[aria-label],[role=navigation][aria-label]')]
   .filter(e=>/paginat|pages/i.test(e.getAttribute('aria-label')) && controlVisible(e));
 const currentNumbers = pagination.flatMap(nav=>[...nav.querySelectorAll('[aria-current=page]')].map(e=>/^(?:page\s+)?(\d+)$/i.exec(controlName(e))?.[1]).filter(Boolean));
 const current = currentNumbers.length && currentNumbers.every(n=>n===currentNumbers[0]) ? Number(currentNumbers[0]) : null;
 const numbered = pagination.flatMap(nav=>[...nav.querySelectorAll('a[href],button,[role=link],[role=button]')]).filter(e=>{
   const page = /^(?:page\s+)?(\d+)$/i.exec(controlName(e));
   return controlVisible(e) && page && (current===null || Number(page[1])>current);
 });
 const enabled = e=>!e.matches(':disabled,[aria-disabled=true]') && !e.closest('[aria-disabled=true]');
 const busy = !!scope.closest('[aria-busy=true]') || [...scope.querySelectorAll('[aria-busy=true]')].some(shown);
 const headingNode = [...scope.querySelectorAll('h1,[role=heading]')].find(visible);
 const heading = headingNode && readable(headingNode) ? clean(headingNode.innerText) : '';
 const incomplete = incompleteCount || !!headingNode && (!heading || heading.length>220);
 const countKind = total?.[2]?.toLowerCase();
 const headingText = heading.replace(/\s*\(\d{4}\)\s*$/, '');
 const headingKind = /\b(?:prompts|rankings|guides|collections|reviews|articles|tools|products)\s*$/i.exec(headingText)?.[0]?.toLowerCase();
 const scopedTotal = countKind && countKind===subject && !headingKind;
 const namedCount = countKind && !/^(?:results?|entries|items?|records?|listings?)$/i.test(countKind);
 const kindConflict = namedCount && countKind!==subject && headingKind && countKind!==headingKind &&
   ![countKind,headingKind].every(value=>['tools','products'].includes(value));
 const kind = kindConflict ? null : (scopedTotal ? subject : (namedCount && countKind!==subject ? countKind : headingKind || countKind || null));
 const availableForward = new Set([...forward,...numbered].filter(enabled)).size;
 if (table) {
   const tables = [...scope.querySelectorAll('table')].filter(visible);
   if (tables.length!==1) return null;
   const t = tables[0];
   const headers = [...t.querySelectorAll('thead tr:last-child th,thead tr:last-child td')];
   const headingValues = headers.filter(readable).map(e=>clean(e.innerText));
   const badHeaders = headers.length>32 || headingValues.length!==headers.length || headingValues.some(s=>s.length>100);
   const members = [...t.querySelectorAll('tbody tr')].filter(e=>e.querySelector('td') && e.closest('table')===t);
   const rows = members.slice(0,limit).filter(readable).map((row,index)=>{
     const values = [...row.cells].filter(visible).map(e=>clean(e.innerText));
     const quote = values.join(' | ');
     const truncated = badHeaders || values.length!==row.cells.length ||
       (headingValues.length>0 && values.length!==headingValues.length) || values.length>32 ||
       values.some(s=>s.length>250) || quote.length>800;
     const cells = values.slice(0,32).map(s=>s.slice(0,250));
     return {name:quote.slice(0,800),category:'',description:'',href:location.href,quote:quote.slice(0,1400),truncated,
             cells,headers:badHeaders?[]:headingValues,row_key:JSON.stringify(cells),row_index:index};
   }).filter(row=>row.quote);
   const coverage = tableCoverage(t,scope,members.length);
   const countConflict = coverage.conflict || reported!==null && coverage.total!==null && reported!==coverage.total;
   const staticTable = !countConflict && !coverage.paged && coverage.total===null &&
     !total && !incomplete && !filtered && !forward.length && !pagination.length && !busy &&
     !t.querySelector('[aria-rowindex]') && !t.hasAttribute('aria-rowcount') && !t.closest('[data-virtualized]');
   return {rows,total:incomplete || countConflict ? null : reported??coverage.total??(staticTable?members.length:null),kind:'rows',
     filtered,truncated:incomplete || countConflict || badHeaders || rows.length!==members.length || rows.some(row=>row.truncated),
     table_coverage:coverage,current_page:current??coverage.current,
     forward_enabled:Math.max(availableForward,Number(coverage.control)),busy,unpaginated:staticTable};
 }
 const semanticSelector = 'article,[role=listitem],li,tbody tr,[itemscope]';
 const allCards = [...scope.querySelectorAll(semanticSelector)];
 const cards = allCards.filter(visible);
 // Identify repeated sibling cards with a direct link and visible content.
 const overlayCandidates = new Map();
 const scanLimit = Math.max(500,limit*3);
 const overlayLinks = [...scope.querySelectorAll('div > a[href]')].filter(visible);
 for (const anchor of overlayLinks.slice(0, scanLimit)) {
   const card = anchor.parentElement;
   const group = card.parentElement;
   if (!group || card.closest(semanticSelector) || !visible(card) || !visible(anchor)) continue;
   const name = clean(anchor.getAttribute('aria-label') || anchor.innerText);
   const text = clean(card.innerText);
   const content = [...card.children].find(child => child !== anchor && visible(child));
   if (!name || !text.includes(name) || !content || text.length < name.length + 20) continue;
   const siblings = overlayCandidates.get(group) || new Map();
   if (!siblings.has(card)) siblings.set(card, {anchor, name});
   overlayCandidates.set(group, siblings);
 }
 const overlays = new Map();
 for (const siblings of overlayCandidates.values()) {
   if (siblings.size < 2) continue;
   for (const [card, value] of siblings) {
     cards.push(card);
     overlays.set(card, value);
   }
 }
 const groups = new Map();
 const suppressed = new Set();
 const skipped = [];
 // A link covering a repeated card can contain a visually clipped copy
 // of its accessible name. Do not read the clipped subtree as evidence.
 // Accept the single visible sibling only when it independently supplies
 // the same title. Extra statements, children and mixed controls veto it.
 const cardContent=(card,overlay)=>{
   if(readable(card))return card;
   if(!overlay || card.children.length!==2 || [...card.childNodes].some(n=>n.nodeType===3&&clean(n.data)))return null;
   const {anchor,name}=overlay;
   const content=[...card.children].find(n=>n!==anchor);
   if(!content || !readable(content) || clean(anchor.getAttribute('aria-label'))!==name ||
      clean(anchor.innerText)!==name || anchor.children.length!==1 ||
      anchor.querySelector('form,input,select,textarea,[contenteditable],button,[role=button],[rel~=tag]'))return null;
   const copy=anchor.firstElementChild;
   if(copy.childElementCount || !copy.getClientRects().length || painted(copy) ||
      clean(copy.innerText)!==name || copy.closest('[hidden],[inert],[aria-hidden=true]'))return null;
   const titles=[...content.querySelectorAll(titleSelector)].filter(visible);
   if(titles.length)return titles.every(e=>clean(e.innerText)===name) ? content : null;
   // Some cards use an untyped block instead of a heading. The name must
   // be a complete, independently readable line, never part of a sentence
   // or a metadata value. It is removed from the prose below.
   const labels=[...content.querySelectorAll(categorySelector+','+topicSelector)];
   if(labels.some(e=>clean(e.innerText)===name))return null;
   return content.innerText.split('\n').map(clean).filter(line=>line===name).length===1 ? content : null;
 };
 // Align rendered runs in DOM order before using any inline prose. Removing
 // every occurrence of a tag string would also erase a genuine statement.
 const metadataRanges=(card,quote,typed)=>{
   if(!typed.size)return [];
   const offsets=[], walker=document.createTreeWalker(card,NodeFilter.SHOW_TEXT);
   const range=document.createRange();
   let offset=0,count=0;
   for(let node=walker.nextNode();node;node=walker.nextNode()){
     if(++count>512)return null;
     if(!clean(node.data))continue;
     range.selectNodeContents(node);
     if(!range.getClientRects().length)continue;
     const value=renderedRun(node);
     const start=offset+Number(quote[offset]===' ');
     if(!value || !quote.startsWith(value,start))return null;
     offset=start+value.length;
     for(let owner=node.parentElement;owner&&owner!==card;owner=owner.parentElement){
       if(typed.has(owner)){offsets.push([start,offset]);break;}
     }
   }
   return offsets;
 };
 for (const card of cards.slice(0, scanLimit)) {
   if (suppressed.has(card)) continue;
   const overlay = overlays.get(card);
   const content = cardContent(card,overlay);
   if (!content) {skipped.push(card); continue;}
   const titles = [...content.querySelectorAll(titleSelector+',th[scope=row],td:first-child')].filter(visible);
   const title = titles[0];
   const links = [...card.querySelectorAll('a[href]')].filter(e=>visible(e) && !topicLink(e));
   const named = title?.closest('a[href]') || links.find(e=>title?.contains(e));
   const anchor = named || overlay?.anchor || links[0];
   if (!anchor || !visible(anchor) || topicLink(anchor)) {skipped.push(card); continue;}
   const name = clean(title?.innerText || overlay?.name || anchor.innerText);
   const quote = clean(content.innerText);
   if (!name || !quote.includes(name)) {skipped.push(card); continue;}
   const labelNodes = [...content.querySelectorAll(categorySelector)].filter(visible);
   const labels = labelNodes.map(e=>clean(e.innerText)).filter(Boolean);
   const inline = [...content.innerText.matchAll(/(?:^|\n)\s*(?:category|type):\s*([^\n]+)/gi)].map(m=>clean(m[1]));
   const category = labels[0] || inline[0] || '';
   // A label or tag can itself be marked up as a paragraph. Keep metadata
   // separate from claims about the record's function, even under wrappers.
   const tagNodes = [...content.querySelectorAll(topicSelector)]
     .filter(e=>visible(e) && topicLink(e));
   const topics = tagNodes.map(e=>clean(e.innerText)).filter(Boolean);
   const ranges=metadataRanges(content,quote,new Set([...labelNodes,...tagNodes,...titles]));
   const conflictingTypes=tagNodes.some(tag=>labelNodes.some(label=>label.contains(tag)||tag.contains(label)));
   // Cards often repeat their accessible title between badges and prose.
   // Joining across an omitted title or tag would invent a non-verbatim
   // citation. Keep adjacent lines together, including nearby disclaimers.
   const passages = [];
   const metadata = [name,...labels,...topics].filter(Boolean);
   const metadataOnly = line => {
     // Two adjacent inline elements may have no whitespace between them.
     // Remove a line only if the *entire* value is typed metadata.
     let rest = line;
     for (const value of metadata) {
       if (rest.startsWith(value)) rest = rest.slice(value.length).trimStart();
     }
     return !rest;
   };
   let current = [];
   const flush = () => {
     if (current.length) passages.push(current.join(' '));
     current = [];
   };
   let offset=0;
   for (const line of content.innerText.split('\n').map(clean).filter(Boolean)) {
     const start=quote.indexOf(line,offset);
     offset=start+line.length;
     if (line===name || labels.includes(line) || topics.includes(line) || metadataOnly(line) ||
         /^(?:category|type|tags?|keywords?):\s*/i.test(line)) flush();
     else if (ranges!==null) {
       let position=start;
       for(const [left,right] of ranges){
         if(left<start||right>offset)continue;
         const part=clean(quote.slice(position,left));
         if(part && part!==name)current.push(part);
         flush();
         position=right;
       }
       const tail=clean(quote.slice(position,offset));
       if(tail && tail!==name)current.push(tail);
     }
   }
   flush();
   const description = passages.sort((a,b)=>b.length-a.length)[0] || '';
   // A second independent assertion outside the chosen passage can
   // reverse it. Do not let a stronger-looking label outrank that uncertainty.
   const competing = passages.slice(1).some(s=>/[.!?](?:\s|$)/.test(s) ||
     /\b(?:is|are|was|were|not|no|never|without|only|instead|cannot|can['’]t)\b/i.test(s));
   const href = anchor.href;
   if (!/^https?:\/\//i.test(href) || href.length > 1800) {skipped.push(card); continue;}
   const ambiguous = conflictingTypes || ranges===null || competing || !quote.includes(description) ||
     titles.some(e=>clean(e.innerText)!==name) ||
     links.some(e=>(!named || title.contains(e)) && e.href!==href) ||
     [...labels,...inline].some(value=>value.toLowerCase()!==category.toLowerCase());
   const truncated = name.length>180 || quote.length>1400 || category.length>160 ||
     description.length>1000 || topics.length>12 || topics.some(s=>s.length>80);
   // Count one record per card, even when the card contains its own tag list.
   for (const nested of card.querySelectorAll('article,[role=listitem],li,tbody tr,[itemscope]')) suppressed.add(nested);
   const group = groups.get(card.parentElement) || [];
   group.push({name:name.slice(0,180),category:category.slice(0,160),description:description.slice(0,1000),href,
     quote:quote.slice(0,1400),topics:topics.slice(0,12).map(s=>s.slice(0,80)),truncated,classification_conflict:ambiguous});
   groups.set(card.parentElement, group);
 }
 let batches = [...groups.entries()];
 // Count and pagination controls can identify the catalog inside a page with
 // other visible lists. Keep completeness checks within that shared region.
 const pagers = [...forward,...numbered];
 let collectionRegion = scope;
 if (total && pagers.length) {
   for (let parent=totals[0][0].parentElement;parent && parent!==scope;parent=parent.parentElement) {
     const local = batches.filter(([group])=>parent.contains(group));
     if (local.length && pagers.some(control=>parent.contains(control))) {
       collectionRegion=parent;
       batches=local;
       break;
     }
   }
 }
 batches.sort((a,b)=>b[1].length-a[1].length);
 const rows = batches[0]?.[1] || [];
 if (!total && rows.length<2 && !busy) return null;
 return {rows:rows.slice(0, limit), total:reported, kind, label:heading.slice(0,220), kind_conflict:!!kindConflict, filtered,
   truncated:incomplete || cards.length>scanLimit || overlayLinks.length>scanLimit || rows.length>limit || batches.length>1 ||
     rows.some(row=>row.truncated) || allCards.some(e=>e.parentElement===batches[0]?.[0] && !visible(e)) ||
     skipped.some(e=>collectionRegion.contains(e) &&
       (e.parentElement===batches[0]?.[0] || overlays.has(e) || e.matches('article,[role=listitem],[itemscope]'))),
   current_page:current, forward_enabled:new Set(pagers.filter(e=>collectionRegion.contains(e) && enabled(e))).size, busy};
}"""


def _classify(entity, row):
    return direct_assessment(entity, row)


def _action(action, reason, **kwargs):
    return Decision(observation="Visible directory controls and record coverage", decision=action, reason=reason,
                    confidence=1, expected_result="Advance the directory collection", **kwargs)


def _subject(entity):
    return collection_topic(entity) or entity.removeprefix("semantic:")


def directory_link(element, entity=None):
    name = element.get("name", "").casefold()
    if entity and same_label(name, entity.removeprefix("semantic:")):
        return True
    match = re.match(
        r"^(?:(?:browse|view|explore)\s+(?:all\s+)?)?(?:(.+?)\s+)?"
        r"(tools|products|directory|articles|tables|prompts|rankings|guides|collections|reviews)"
        r"(?:$|\s+(?:browse|directory|catalog|library|find|discover)\b)", name,
    )
    if not match:
        return False
    if match[1] and (not entity or not set(match[1].split()) <= set(_subject(entity).split())):
        return False
    kind = "rows" if match[2] == "tables" else match[2]
    expected = collection_kinds(entity)
    return kind in (expected or {"tools", "products", "directory"}) if entity else True


def matching_collection(entity, batch):
    if batch.get("kind_conflict"):
        return False
    expected = collection_kinds(entity)
    if expected:
        return batch.get("kind") in expected
    if collection_topic(entity):
        # Unfamiliar entities may have a dedicated collection or appear in a
        # broad catalog. Editorial lists cannot substitute for a catalog.
        return (batch.get("kind") in {"tools", "products", "entries", "item", "items", "result", "results",
                                     "record", "records", "listing", "listings", "directory"}
                or same_label(batch.get("label", ""), _subject(entity))
                or same_label(batch.get("kind") or "", _subject(entity)))
    return True


def narrower_heading(entity, batch):
    label = " ".join(batch.get("label", "").casefold().split())
    if not label or entity == "table rows" or _CATALOG_LABEL.fullmatch(label):
        return False
    terms = label.split()
    if terms[:1] in (["all"], ["browse"], ["explore"]):
        terms.pop(0)
    if len(terms) > 1 and terms[-1] in {"catalog", "directory", "library"}:
        terms.pop()
    if same_label(" ".join(terms), _subject(entity)) or same_label(" ".join(terms), entity.removeprefix("semantic:")):
        return False
    kind = batch.get("kind")
    if kind and terms and terms[-1] in {kind, kind.removesuffix("s")}:
        return not set(terms[:-1]) <= set(_subject(entity).split())
    # Generic result counts cannot prove coverage of a narrower heading.
    return bool(collection_topic(entity) or collection_role(entity))


def _collection_path(path):
    return re.sub(r"/page/\d+$", "", path.rstrip("/")) or "/"


# Change this whenever the reader changes which content counts as public
# evidence or how it distinguishes metadata, prose and coverage. Re-running a
# classifier cannot recover a lost role or determine if old text was visible.
_SOURCE_GENERATION = "directory-v6"


def _observation_digest(state):
    """Bind direct and reviewed decisions to the original evidence and coverage.

    As with structured captures this detects stale or changed checkpoint data.
    Classifier output is checked separately and cannot refresh the observations.
    """
    scope = [state.get(key) for key in (
        "entity", "classification_scope", "scope", "source_relevance", "collection_kind",
        "collection_url", "pages", "totals", "truncated", "filtered", "resource_limit", "terminal",
    )]
    if "table_progress" in state:
        scope.append(state["table_progress"])
    inputs = ("name", "category", "description", "quote", "topics", "collection_kind", "cells", "headers",
              "source_url", "observed_url", "observed_at", "id", "step_id", "classification_conflict")
    rows = {key: [row.get(field) for field in inputs] for key, row in state["records"].items()}
    payload = json.dumps([state.get("source_generation"), scope, rows],
                         ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _intact(state):
    if state.get("source_generation") != _SOURCE_GENERATION:
        # An unbound candidate queue can be classified but cannot be advanced
        # or published as captured rows. Any prior traversal must be current.
        return not any(key in state for key in (
            "entity", "classification_scope", "source_generation", "observation_digest",
            "source_relevance", "attempted", "pages", "scope", "totals", "terminal",
        ))
    if "observation_digest" not in state:
        return not state.get("pages") and not state.get("source_relevance")
    try:
        return state["observation_digest"] == _observation_digest(state)
    except (TypeError, ValueError, KeyError, AttributeError):
        return False


class DirectoryCollection:
    def __init__(self, entity, state, *, objective=None, max_rows=2000, max_bytes=4_000_000):
        self.entity = entity
        self.objective = objective or entity.removeprefix("semantic:")
        scope = classification_scope(entity, self.objective)
        if (state.get("entity", entity) != entity or state.get("classification_scope", scope) != scope
                or (state.get("pages") and not state.get("classification_scope")) or not _intact(state)):
            # Invalidate traversal and claims together, without refunding
            # model calls or dropping the local inference accounting snapshot.
            charges = {key: state[key] for key in ("classification_calls", "offline_semantics") if key in state}
            state.clear()
            state.update(charges)
        state["entity"] = entity
        state["source_generation"] = _SOURCE_GENERATION
        state["classification_scope"] = scope
        self.max_rows = max_rows
        self.max_bytes = max_bytes
        self.state = state
        for name, default in (("records", {}), ("pages", []), ("attempted", []), ("totals", [])):
            state.setdefault(name, default)
        upgraded = state.get("assessment_policy") != classification.REVIEW_POLICY
        for row in state["records"].values():
            # An abstention can become decidable with newer deterministic
            # rules. Otherwise observing the identical card again would
            # misinterpret the policy change as a source contradiction.
            if row.get("classification") == "unknown" and (
                    not upgraded or not row.get("id") or row.get("classification_conflict")):
                continue
            if not _supported(state, row):
                verdict, quote = _classify(entity, row)
                row.update(classification=verdict, method="visible_directory")
                row.pop("review_digest", None)
                row.pop("classification_quote", None)
                if quote:
                    row["classification_quote"] = quote
        state["assessment_policy"] = classification.REVIEW_POLICY
        # Rebuild from the verified checkpoint. An older writer may have
        # counted only row values, or used a larger allowance.
        state["record_bytes"] = self.record_size(state["records"])
        if self._fit_records() and "observation_digest" in state:
            state["observation_digest"] = _observation_digest(state)

    def _fit_records(self):
        state = self.state
        rows = state["records"]
        trimmed = False
        while rows and (len(rows) > self.max_rows or state["record_bytes"] > self.max_bytes):
            key, value = rows.popitem()
            state["record_bytes"] -= self._entry_size(key, value, rows)
            state["resource_limit"] = True
            trimmed = True
        return trimmed

    def advance(self, observation, step_id, policy):
        """Return a validated existing browser action, a terminal reason, or general fallback."""
        if not _intact(self.state) or (self.state["records"] and not self.state.get("observation_digest")):
            return None, "The observed directory evidence changed before collection resumed"
        if self.state.get("resource_limit"):
            return None, self.blocker()
        action, reason = self._advance(observation, step_id, policy)
        if self.state["pages"]:
            self.state["observation_digest"] = _observation_digest(self.state)
        return action, reason

    def _advance(self, observation, step_id, policy):
        state = self.state
        url = observation["url"]
        state["terminal"] = False
        if sensitive_url(url):
            return None, "The directory location cannot be retained as public evidence"
        try:
            policy.check(url)
        except ValueError:
            return None, "The directory location is outside the authorized collection scope"
        if (observation.get("http_status") or 0) >= 400:
            return None, "The server returned an error instead of an accessible directory"
        controls = [e for e in observation.get("elements", []) if e.get("visible") and not e.get("blocked_by_modal")]
        batch = observation.get("directory")
        if any(dialog.get("visible") for dialog in observation.get("dialogs", [])):
            return None, "A dialog obstructs the directory" if state["pages"] else None
        wrong_kind = batch and not matching_collection(self.entity, batch)
        parsed = urlsplit(url)
        # Opaque selectors prevent a completeness claim. If the initial view
        # already had them, keep reading that same partial inventory across
        # numeric pages to retain useful evidence and detect repeated pages.
        if state.get("filtered") and state.get("collection_url"):
            selector_changed = not same_partial_view(state["collection_url"], url)
        else:
            selector_changed = filtered_url(url)
        filtered = batch and (batch["filtered"] or selector_changed)
        narrow = batch and narrower_heading(self.entity, batch)
        if not batch or wrong_kind or filtered or narrow:
            if state["pages"]:
                if filtered or narrow:
                    state["filtered"] = True
                    return None, "The directory was filtered before coverage could be verified"
                return None, ("The visible collection changed to a different record type" if wrong_kind
                              else "Directory records disappeared before coverage could be verified")
            links = {}
            for element in controls:
                href = element.get("href")
                if (element.get("actionable") and element.get("role") == "link" and not sensitive_url(href)
                        and directory_link(element, self.entity)):
                    try:
                        href = policy.check(href)
                    except ValueError:
                        continue
                    if (href != url and href not in state["attempted"]
                            and (not narrow or _CATALOG_LABEL.fullmatch(" ".join(words(element["name"]))))):
                        links[href] = element
            if len(links) == 1:
                href = next(iter(links))
                state["attempted"].append(href)
                return _action("NAVIGATE", "Open the observed directory link", url=href), None
            if not batch or wrong_kind:
                return None, None
            # When a broader authorized catalog is unavailable, retain observed
            # candidates from a filtered/narrow catalog but never certify it as
            # the full inventory. Coverage remains distinct from classification.
            if not (filtered or narrow):
                return None, None
        if batch["busy"]:
            state["loading_checks"] = state.get("loading_checks", 0) + 1
            if state["loading_checks"] <= 2:
                return _action("WAIT", "Wait for the directory to finish loading"), None
            return None, "The directory still reports that results are loading"
        state["loading_checks"] = 0

        scope = [parsed.scheme, parsed.netloc, _collection_path(parsed.path)]
        prior_scope = state.setdefault("scope", scope)
        if [*prior_scope[:2], _collection_path(prior_scope[2])] != scope:
            return None, "Traversal left the original directory scope"
        state["scope"] = scope
        state["source_relevance"] = True
        state["collection_kind"] = batch.get("kind")
        state["collection_url"] = url
        state["filtered"] = state.get("filtered", False) or bool(filtered or narrow)
        state["truncated"] = state.get("truncated", False) or batch["truncated"]
        if batch["total"] is not None and batch["total"] not in state["totals"]:
            state["totals"].append(batch["total"])
        record_ids = set()
        for row in batch["rows"]:
            if sensitive_url(row["href"]):
                state["truncated"] = True
                continue
            try:
                source = policy.check(row["href"])
            except ValueError:
                state["truncated"] = True
                continue
            # Retain the exact policy-checked source for the citation.
            # Conflicting facts on aliases below veto publication.
            key = canonical_url(source, record_identity=True)
            if self.entity == "table rows":
                key = "table-row:" + hashlib.sha256(row["row_key"].encode()).hexdigest()
                if batch.get("unpaginated"):
                    key += f":{row['row_index']}"
            record_ids.add(key)
            entry = {key: row[key] for key in ("name", "category", "description", "quote")}
            entry["collection_kind"] = batch.get("kind")
            if row.get("topics"):
                entry["topics"] = row["topics"]
            if self.entity == "table rows":
                entry.update(cells=row["cells"], headers=row["headers"])
            # Even a partial result must not publish a verdict based on a
            # clipped excerpt or competing identities within the same card.
            if row.get("truncated") or row.get("classification_conflict"):
                entry["classification_conflict"] = True
            if row.get("truncated"):
                state["truncated"] = True
            observed, classification_quote = _classify(self.entity, entry)
            entry.update({"source_url": source, "observed_url": url, "classification": observed,
                     "method": "visible_directory", "observed_at": datetime.now(timezone.utc).isoformat(),
                     "step_id": step_id, "id": "directory-" + hashlib.sha256(key.encode()).hexdigest()[:24]})
            if classification_quote:
                entry["classification_quote"] = classification_quote
            prior = state["records"].get(key)
            if prior:
                if (entry.get("classification_conflict")
                        or any(prior.get(field) != entry.get(field)
                               for field in ("name", "category", "description", "quote", "topics", "headers", "collection_kind"))
                        or (observed != "unknown" and observed != prior["classification"])):
                    old_size = self.record_size(prior)
                    prior.update(classification="unknown", classification_conflict=True, method="visible_directory")
                    prior.pop("classification_quote", None)
                    prior.pop("review_digest", None)
                    state["record_bytes"] += self.record_size(prior) - old_size
                    self._fit_records()
            else:
                size = self._entry_size(key, entry, state["records"])
                if len(state["records"]) >= self.max_rows or state["record_bytes"] + size > self.max_bytes:
                    state["resource_limit"] = True
                    continue
                state["records"][key] = entry
                state["record_bytes"] += size
        signature = hashlib.sha256(json.dumps(sorted(record_ids)).encode()).hexdigest()
        repeated = signature in state["pages"]
        if not repeated:
            state["pages"].append(signature)
        elif state.get("repeat_at") != signature:
            state["repeated_pages"] = state.get("repeated_pages", 0) + 1
        state["repeat_at"] = signature if repeated else None
        if state.get("resource_limit"):
            return None, "Collection reached its configured record or storage budget"
        if self.entity == "table rows" and batch.get("table_coverage"):
            state["table_progress"], gap = table_progress(
                state, batch["table_coverage"], len(batch["rows"]), len(state["records"]),
                next(iter(state["totals"]), None), fresh=not repeated,
            )
            state["truncated"] |= gap
        return self.traverse(observation, batch, controls, signature, repeated, policy)

    def traverse(self, observation, batch, controls, signature, repeated, policy):
        state = self.state
        url = observation["url"]
        tried = state.setdefault("traversal_attempts", {})
        forward = [element for element in controls if pagination_element(element)]
        choices = []
        for element in forward:
            if not element.get("actionable") or element.get("form") or element.get("disabled"):
                continue
            name = element.get("name", "").strip()
            match = _PAGE.fullmatch(name)
            number = int(match[1]) if match else None
            current = batch.get("current_page")
            if number is not None and current is not None and number <= current:
                continue
            href = element.get("href")
            if href:
                if sensitive_url(href):
                    continue
                try:
                    href = policy.check(href)
                except ValueError:
                    continue
                if href == url or href in state["attempted"]:
                    continue
                destination = urlsplit(href)
                if [destination.scheme, destination.netloc, _collection_path(destination.path)] != state["scope"]:
                    continue
            key = f"{signature}:{href or name.casefold()}"
            if key in tried:
                continue
            # An explicit forward control is preferred. On recovery choose the
            # next numbered link or other observed path once per record state.
            choices.append((number is not None, number or 0, href or name, key, href, element))
        if choices:
            choices.sort(key=lambda item: item[:3])
            _, _, _, key, href, element = choices[0]
            if len(tried) >= 500:
                return None, "Collection reached its bounded traversal attempt limit"
            tried[key] = True
            if repeated:
                state["recovery_actions"] = state.get("recovery_actions", 0) + 1
            if href:
                state["attempted"].append(href)
                return _action("NAVIGATE", "Read an alternative directory page" if repeated else "Read the next directory page", url=href), None
            state["last_pager"] = {"signature": signature, "url": url, "name": element["name"].casefold()}
            return _action("CLICK", "Try an alternative observed pagination control" if repeated else "Load the next visible directory batch",
                           target=Target(element_id=element["element_id"])), None
        # Some client-rendered pagers are enabled before their handler is ready.
        # Wait and reassess the live control once before a single read-only retry.
        previous = state.get("last_pager") or {}
        same_pager = [element for element in forward if not element.get("href") and not element.get("form")
                      and element.get("actionable") and not element.get("disabled")
                      and element.get("name", "").casefold() == previous.get("name")]
        retry_key = f"{signature}:ready_retry"
        if repeated and previous.get("signature") == signature and previous.get("url") == url and len(same_pager) == 1:
            if retry_key not in tried:
                tried[retry_key] = "waiting"
                state["recovery_actions"] = state.get("recovery_actions", 0) + 1
                return _action("WAIT", "Wait for the client-rendered pager before reassessing it"), None
            if tried[retry_key] == "waiting":
                tried[retry_key] = "retried"
                state["recovery_actions"] = state.get("recovery_actions", 0) + 1
                return _action("CLICK", "Retry the revalidated read-only pagination control once",
                               target=Target(element_id=same_pager[0]["element_id"])), None
        scroll = observation.get("scroll", {})
        total = batch.get("total")
        end_reached = scroll.get("at_end", True)
        # Use a bounded scroll only if there is evidence of potentially missing
        # records and more of the document remains below the viewport.
        scroll_key = f"{signature}:scroll"
        can_scroll = total is not None and len(state["records"]) < total and not end_reached
        if can_scroll and (not batch.get("forward_enabled") or repeated) and scroll_key not in tried:
            tried[scroll_key] = True
            state["recovery_actions"] = state.get("recovery_actions", 0) + 1
            return _action("SCROLL", "Inspect the unvisited portion of the visible collection"), None
        if (repeated and len(state["pages"]) == 1 and len(same_pager) == 1 and tried.get(retry_key) == "retried"
                and not state.get("initial_reload") and total is not None and len(state["records"]) < total):
            # A fresh document can restore a stalled client-side pager. One reload
            # on the first batch preserves observed records and a bounded retry.
            state["initial_reload"] = True
            state["recovery_actions"] = state.get("recovery_actions", 0) + 1
            tried.pop(f"{signature}:{previous['name']}", None)
            tried.pop(retry_key)
            return _action("NAVIGATE", "Reload the observed catalog once to recover its pager", url=policy.check(url)), None
        terminal_page = [url, signature]
        if repeated and state.get("terminal_page") != terminal_page:
            return None, "Pagination returned a previously collected record batch. Available recovery paths were exhausted"
        if batch.get("forward_enabled") or any(
            not element.get("disabled") and not _PAGE.fullmatch(element.get("name", "").strip()) for element in forward
        ):
            return None, "No authorized forward pagination control was available"
        state["terminal"] = True
        state["terminal_page"] = terminal_page
        return None, self.blocker() or ""

    @staticmethod
    def record_size(row):
        return len(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())

    def _entry_size(self, key, value, others):
        """Compact UTF-8 JSON mapping delta including the key, colon and optional comma."""
        return self.record_size(key) + 1 + self.record_size(value) + bool(others)

    def save_classification(self, row, verdict):
        if (not _supported(self.state, verdict) or row.get("classification_conflict")
                or any(row.get(k) != verdict.get(k) for k in ("name", "category", "topics", "description", "quote", "collection_kind"))):
            return
        fields = {key: verdict[key] for key in ("classification", "method", "classification_quote") if key in verdict}
        if fields.get("method") in {"semantic_directory", OFFLINE_METHOD}:
            fields["review_digest"] = verdict_digest(self.state["classification_scope"], {**row, **fields})
        growth = self.record_size({**row, **fields}) - self.record_size(row)
        if self.state["record_bytes"] + growth <= self.max_bytes:
            row.update(fields)
            self.state["record_bytes"] += growth

    def blocker(self):
        state = self.state
        if state.get("resource_limit"):
            return "Collection reached its configured record or storage budget"
        if not state.get("source_relevance"):
            return "The source was not verified as the requested collection"
        if state.get("filtered") or state.get("truncated"):
            return "The directory was filtered or only part of it could be read"
        if not state["totals"]:
            return "The collection has no observable total. Exhaustive coverage could not be confirmed"
        if len(state["totals"]) != 1 or len(state["records"]) != state["totals"][0]:
            return "Unique records do not match the directory's advertised total"
        if any(not _supported(state, row) for row in state["records"].values()):
            return "Some records could not be classified from their visible category or description"
        return None


def _supported(state, row):
    if (row.get("classification") not in {"match", "excluded"} or row.get("classification_conflict")
            or not state.get("entity") or not state.get("classification_scope")):
        return False
    quote = row.get("classification_quote")
    if row.get("method") in {"semantic_directory", OFFLINE_METHOD}:
        if (not safe_excerpt(quote, row["quote"])
                or row.get("review_digest") != verdict_digest(state["classification_scope"], row)):
            return False
        if row["method"] == OFFLINE_METHOD:
            view = evidence_view(row, state["entity"].removeprefix("semantic:"))
            return bool(view and quote in view["quote"])
        return grounded_assessment(row["classification"], quote, row, state["entity"])
    return row.get("method") == "visible_directory" and _classify(state["entity"], row) == (row["classification"], quote)


def directory_result(state, reason=None):
    if not _intact(state) or (state.get("records") and not state.get("observation_digest")):
        state = {}
        reason = "The directory observation or its coverage changed after capture"
    rows = list(state.get("records", {}).values())
    supported = [row for row in rows if _supported(state, row)]
    matches = [row for row in supported if row["classification"] == "match"]
    total = state["totals"][0] if len(state.get("totals", [])) == 1 else None
    table = state.get("entity") == "table rows"
    checks = {
        "source_relevance": state.get("source_relevance") is True,
        "directory_coverage": bool(state.get("terminal") and total is not None and len(rows) == total and not state.get("filtered")),
        "extraction_complete": bool(state.get("pages") and not state.get("truncated") and not state.get("resource_limit")),
        "entity_correctness": bool(state.get("source_relevance") and len(supported) == len(rows)),
    }
    complete = reason is None and all(checks.values())
    name = "prompt catalog" if state.get("collection_kind") == "prompts" else "visible directory"
    explanation = (reason or "The requested collection could not be verified" if not complete else
                   f"Collected all {len(rows)} rows in the visible table." if table else
                   f"Classified all {len(rows)} unique records in the {name} and reached its last page.")
    return {
        "strategy": "table_extraction" if table else "directory_collection",
        "partial": not complete,
        "directory": {"records": matches, "unique_records": len(rows), "advertised_total": total,
                      **({"offline_semantics": state["offline_semantics"]} if state.get("offline_semantics") else {}),
                      "collection_kind": state.get("collection_kind"), "collection_url": state.get("collection_url"),
                      "unknown": len(rows) - len(supported),
                      "pages": len(state.get("pages", [])), "repeated_pages": state.get("repeated_pages", 0),
                      "recovery_actions": state.get("recovery_actions", 0)},
        "claims": [{"text": row["name"], "evidence_ids": [row["id"]]} for row in matches],
        "evidence": [{"id": row["id"], "url": row["observed_url"], "quote": row["quote"], "step_id": row["step_id"],
                      "source_url": row["source_url"], "method": row["method"], "observed_at": row["observed_at"],
                      **({"classification_quote": row["classification_quote"]} if row.get("classification_quote") else {})}
                     for row in matches],
        "verification": {"complete": complete, "explanation": explanation,
                         "dimensions": {**checks, "objective_satisfied": complete}},
    }
