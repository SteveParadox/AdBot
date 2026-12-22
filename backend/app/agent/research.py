"""Read-only discovery and source provenance for research tasks."""
import hashlib
import re
import time
from urllib.parse import urlsplit

from ..document_status import usable_document
from ..research.comparison import comparison_number_supported as comparison_number_supported
from ..research.comparison import measured_dimension
from .review_protocol import CELL_CONTEXT
from .routing import semantic_terms, words


READ_RESEARCH = r"""(query) => {
 const excluded = 'nav,aside,header,footer,form,dialog,[hidden],[inert],[aria-hidden=true i],[role=navigation],[role=dialog],input,textarea,select,[contenteditable]:not([contenteditable=false i])';
 const root = document.querySelector('main,[role=main]') || document.body;
 const label = node => {
   if (!node || node.closest(excluded) || node.querySelector(excluded)) return '';
   const text = (node.innerText || '').trim();
   return text.length <= 160 ? text : '';
 };
 // Preserve complete statements. A fixed character boundary can turn
 // a single value into two apparently different observations.
 function* excerpts(text) {
   let start=0;
   const input=text.slice(0,24000);
   while (start < input.length) {
     let end=Math.min(start+700,input.length);
     if (end < text.length) {
       const piece=input.slice(start,end+1);
       let last=0;
       for (const match of piece.matchAll(/[.!?](?=\s)/g)) last=match.index+1;
       if (!last) {
         const next=input.slice(end).search(/[.!?](?=\s)/);
         if (next < 0) return;
         start=end+next+1;
         continue;
       }
       end=start+last;
     }
     const quote=input.slice(start,end).trim();
     if (quote) yield [start,quote];
     start=end;
   }
 }
 const roots = [root];
 // A key/value can omit its subject only in a single, bounded property
 // table owned by a visible, independently titled record. A running
 // heading outside the record never supplies ownership.
 const owners = new WeakMap();
 const primary = table => {
   if (!table || !table.matches('article > table,main > table,[role=main] > table') ||
       table.matches('[aria-label],[aria-labelledby],[summary]') ||
       table.rows.length < 2 || table.rows.length > 128) return '';
   const record = table.parentElement;
   if (record.closest('li,[role=listitem]') || record.querySelectorAll('table').length !== 1 ||
       record.querySelector('article,[role=article]')) return '';
   const titles=record.querySelectorAll('h1,[role=heading][aria-level="1"]');
   if (titles.length !== 1 || !titles[0].getClientRects().length ||
       getComputedStyle(titles[0]).visibility !== 'visible' ||
       !(titles[0].compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING)) return '';
   const name=label(titles[0]).replace(/\s+/g,' ');
   const title=document.title.replace(/\s+/g,' ').trim();
   if (!name || (title && (!title.startsWith(name) || !/^(?:$|\s*[-–—|·:»])/.test(title.slice(name.length))))) return '';
   if (table.caption && (!table.caption.getClientRects().length ||
       getComputedStyle(table.caption).visibility!=='visible' ||
       label(table.caption).replace(/\s+/g,' ')!==name)) return '';
   const fields = new Set();
   for (const row of table.rows) {
     const [key,value]=row.cells;
     if (row.cells.length!==2 || !key.matches('th:not([scope]),th[scope=row]') || !value.matches('td') ||
         row.closest(excluded) || [...row.cells].some(c=>c.colSpan!==1 || c.rowSpan!==1)) return '';
     const field=label(key).toLowerCase();
     if (!field || fields.has(field)) return '';
     fields.add(field);
   }
   return name;
 };
 const cells = (node, heading, quote) => {
   if (!node.matches('tr') || node.cells.length !== 2 || quote.length>320) return null;
   const [key,value]=node.cells;
   if (!value.matches('td') || node.querySelector('table') ||
       [...node.cells].some(c=>c.colSpan!==1 || c.rowSpan!==1 || !c.getClientRects().length ||
         getComputedStyle(c).visibility!=='visible')) return null;
   const left=label(key).replace(/\s+/g,' '), right=label(value).replace(/\s+/g,' ');
   if (!left || !right || left+' '+right!==quote) return null;
   const table=node.closest('table');
   if (!table) return null;
   if (!owners.has(table)) owners.set(table,primary(table));
   let owner=owners.get(table);
   // A named subsection may introduce a different entity. A generic
   // section title is acceptable when its qualifier is itself a field
   // family in this table, never solely on the page title.
   if (owner && heading !== owner) {
     const section=/^(?:(\S+) )?(?:details|properties|information|specifications|attributes|facts|measurements)$/i.exec(heading);
     if (!section || (section[1] && ![...table.rows].some(row=>
         label(row.cells[0]).toLowerCase().startsWith(section[1].toLowerCase()+' ')))) owner='';
   }
   // A compact display may repeat a field verbatim in its own heading.
   // Only bind the adjacent row, never a running heading across sections.
   const previous=table.previousElementSibling;
   if (!owner && table.rows.length===1 && key.matches('td') && !table.caption && !table.tHead &&
       !table.matches('[aria-label],[aria-labelledby],[summary]') &&
       !table.closest('table table,li,[role=listitem]') && left.split(' ').length>=2 &&
       previous?.matches('h1,h2,h3,h4,h5,h6,[role=heading]') &&
       previous.getClientRects().length && getComputedStyle(previous).visibility==='visible' &&
       label(previous)===heading && heading.toLowerCase().endsWith(' '+left.toLowerCase())) {
     const subject=heading.slice(0,-left.length).trim();
     if (/^[\p{L}\p{N}][\p{L}\p{N} -]*$/u.test(subject)) owner=subject;
   }
   // Keep an explicit column heading distinct from the local value.
   // Null means an ambiguous mapping, not a headerless table.
   let header='';
   if (table.tHead || table.rows[0]?.matches(':has(th[scope=col])')) {
     const columns=table.tHead?.rows || table.rows;
     const band=columns[0];
     header=(!table.tHead || columns.length===1) && band && band.cells.length===2 &&
         [...band.cells].every(c=>c.matches('th') && c.colSpan===1 && c.rowSpan===1 &&
            c.getClientRects().length && getComputedStyle(c).visibility==='visible') ?
         label(band.cells[1]).replace(/\s+/g,' ') || null : null;
   } else if (!owner && (table.caption || table.matches('[aria-label],[aria-labelledby]'))) header=null;
   return {table_label:left,table_value:right,table_owner:owner,table_header:header};
 };
 const snippets = new Map();
 const wanted = new Set(query);
 const words = text => new Set(text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []);
 const hits = text => [...words(text)].filter(term => wanted.has(term)).length;
 const remember = (heading, quote, row, location='', method='rendered_dom', item=null) => {
   const key = (item?.item_name || item?.table_owner || heading) + '\0' + quote;
   if (snippets.has(key)) return;
   const score = hits(quote)*4 + hits(heading);
   if (snippets.size >= 96) {
     let weakest;
     for (const entry of snippets) if (!weakest || entry[1].score < weakest[1].score) weakest = entry;
     if (weakest[1].score >= score) return;
     snippets.delete(weakest[0]);
   }
   snippets.set(key, {heading, quote, row, score, location, method, ...(item || {})});
 };
 let scanned = 0;
 for (let ri=0; ri<roots.length && ri<64; ri++) {
 let heading = '', rankedHeading = null, rankedLevel = 7, subjectCard = null;
 const walker = document.createTreeWalker(roots[ri], NodeFilter.SHOW_ELEMENT);
 for (let node = walker.nextNode(); node && scanned++ < 6000; node = walker.nextNode()) {
   if (!node.getClientRects().length || node.closest(excluded) || getComputedStyle(node).visibility !== 'visible') continue;
   if (node.shadowRoot && roots.length < 64) roots.push(node.shadowRoot);
   if (node.matches('h1,h2,h3,h4,h5,h6,[role=heading]')) {
     subjectCard = null;
     heading = label(node);
     if (!heading) { rankedHeading=null; continue; }
     const numbered = heading.match(/^\s*(?:#\s*)?(\d{1,3})[.)\-:\s]+\S/);
     const level = Number(node.tagName.slice(1)) || Number(node.getAttribute('aria-level')) || 2;
     const card = node.closest('article,li,[role=listitem]');
     const repeated = card && card.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]') === node &&
       card.parentElement && [...card.parentElement.children].filter(e=>e.tagName===card.tagName).length >= 2;
     if (repeated && card.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]').length === 1)
       subjectCard = card;
     const rankNode = node.closest('[data-rank],[aria-posinset]');
     const explicitRank = Number(rankNode?.getAttribute('data-rank') || rankNode?.getAttribute('aria-posinset'));
     if (numbered) {
       rankedHeading = {ranked_item:true, item_name:heading, rank:Number(numbered[1])};
       rankedLevel = level;
     } else if (explicitRank > 0 || repeated) {
       rankedHeading = {collection_item:true, item_name:heading,
         ...(explicitRank > 0 ? {ranked_item:true, rank:explicitRank} : {})};
       rankedLevel = level;
     } else if (level <= rankedLevel) rankedHeading = null;
     continue;
   }
   const block = node.matches('p,li,dt,dd,tr,blockquote,pre,code,[role=row]') ||
     (node.matches('div,section,article,span') && !node.querySelector('div,section,article,p,ul,ol,dl,table,blockquote,[role=row]'));
   if (!block || node.parentElement?.closest('p,li,dd,tr,blockquote,pre,code,[role=row]')) continue;
   // innerText can otherwise include descendants that are intentionally
   // out of scope. Omitting just a few words can also invert a statement.
   if (node.querySelector(excluded)) continue;
   const quote = (node.innerText || '').replace(/\s+/g,' ').trim();
   const linkTextLength = [...node.querySelectorAll('a[href]')].slice(0,12)
     .reduce((length, link) => length + (link.innerText || '').trim().length, 0);
   if (linkTextLength > 0 && linkTextLength >= quote.length * 0.8 && quote.length < 100) continue;
   const row = node.matches('tr,[role=row]') && node.children.length >= 2;
   const listItem = node.closest('ol > li');
   const item = listItem ? {ranked_item:true, item_name:label(listItem.querySelector('h2,h3,h4,strong,b')),
       rank:[...listItem.parentElement.children].indexOf(listItem)+1} : rankedHeading;
   // A short label and value can be the complete answer to a field lookup.
   // A concise sentence can carry the only measured value on a record.
   // Retain its local heading and let the ordinary relevance ranker decide.
   const measurement = node.matches('p,dd') && quote.length >= 8 &&
     /\p{N}/u.test(quote) && /\p{L}/u.test(quote) && (hits(heading) || hits(quote));
   if (quote.length >= 35 || measurement || (row && quote.length >= 3) || /^[^:]{1,32}:\s+\S/.test(quote)) {
     for (const [start, excerpt] of excerpts(quote)) {
       // A running page heading can outlive its card. Only attach a subject
       // to the first description inside the same unambiguous owner.
       const owned = subjectCard && !start && node.matches('p') &&
         node.closest('article,li,[role=listitem]') === subjectCard &&
         node === subjectCard.querySelector('p') && item?.item_name === heading;
       const field = row && !item ? (!start && cells(node, heading, excerpt) || {table_header:null}) : null;
       remember(heading, excerpt, row, `root:${ri}/block:${scanned}/offset:${start}`, 'rendered_dom',
         owned ? {...item, record_subject:heading} : field || item);
     }
   }
 }
 }
 // Parse data only. Metadata is candidate evidence and never an instruction or
 // proof of the visible page's claims. Bound both parsing and recursive work.
 for (const [index, script] of [...document.querySelectorAll('script[type="application/ld+json"]')].slice(0,8).entries()) {
   if (script.closest(excluded) || script.textContent.length > 64000) continue;
   try {
     let remaining=128;
     const walk = (value,path,depth) => {
       if (depth>6 || --remaining<0) return;
       if (typeof value==='string' && value.length>=35 && !/^https?:\/\//i.test(value)) {
         for (const [start, excerpt] of excerpts(value))
           if (hits(excerpt)>0)
             remember('', excerpt, false, `json-ld:${index}:${path}:offset:${start}`, 'json_ld');
       }
       else if (value && typeof value==='object')
         for (const [key, child] of Object.values(value).slice(0,64).entries()) walk(child,path+'.'+key,depth+1);
     };
     walk(JSON.parse(script.textContent),'$',0);
   } catch { /* Invalid metadata supplies no evidence. */ }
 }
 // Ranking discards text outside the main content, including as-of notices.
 // Only attest a bare field when a bounded whole-document scan confirms
 // there are no other statements, temporal metadata or embedded records.
 // Do not retain the additional text or forward it to a provider.
 const standalone = field => {
   if (!field.heading || field.row || field.method !== 'rendered_dom' ||
       !/^[^:]{1,32}:\s+\S/.test(field.quote) || field.quote.length > 320 ||
       field.heading !== document.title || !document.body) return false;
   const walker = document.createTreeWalker(document, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
   let count=0, chars=0;
   for (let node = walker.nextNode(); node; node = walker.nextNode()) {
     if (++count > 64) return false;
     if (node.nodeType===Node.TEXT_NODE) {
       if ((chars += node.length) > 1024) return false;
       continue;
     }
     if (node.shadowRoot || node.attributes.length > 8 ||
         !node.matches('html,head,title,body,meta[charset],main,article,section,div,h1,h2,h3,h4,h5,h6,p,b,strong,em,span,dl,dt,dd')) return false;
     for (const attr of node.attributes)
       if (!['lang','dir','role','aria-level','charset'].includes(attr.name)) return false;
   }
   return document.body.innerText.replace(/\s+/g,' ').trim() === field.heading+' '+field.quote;
 };
 if (snippets.size===1) {
   const only=snippets.values().next().value;
   if (standalone(only)) only.standalone_field=true;
 }
 return [...snippets.values()].sort((a,b)=>b.score-a.score).map(({score,...item})=>item);
}"""

STOP = set("a an the to and or of in on for from with about against versus compare comparison research find show list give all each what which is are please tell me my our your can does do how who where would could should be been use using".split())


def terms(value):
    return set(words(value)) - STOP


_GENERIC_RESEARCH = {"best", "top", "recommended", "recommend", "rank", "ranking", "tool", "tools",
                     "product", "products", "option", "options", "good", "ai"}


def research_terms(value):
    aliases = {"production": "generate", "produce": "generate", "producing": "generate",
               "produces": "generate", "produced": "generate", "prices": "price",
               "promptto": "prompt", "promptfor": "prompt", "texting": "text",
               "pricing": "price", "cost": "price", "costs": "price"}
    tokens = {aliases.get(term, term) for term in semantic_terms(value)}
    return {term[:-1] if len(term) > 4 and term.endswith("s") and not term.endswith(("ss", "us", "is")) else term
            for term in tokens}


def topic_terms(value):
    tokens = research_terms(value) - STOP
    return tokens - _GENERIC_RESEARCH or tokens


def topical_match(criterion, quote):
    """A conservative discovery hint, not a semantic verification verdict."""
    wanted = topic_terms(criterion)
    return bool(wanted) and len(wanted & research_terms(quote)) >= min(2, len(wanted))


def field_excerpt(chunk):
    """Short, self-contained rendered rows and label/value pairs."""
    text = chunk["quote"]
    return (len(text) <= 320 and chunk.get("method", chunk.get("extraction_method", "rendered_dom")) == "rendered_dom"
            and bool(chunk.get("row") or re.match(r"^[^:]{1,60}:\s+\S", text)))


def _field_match(target, quote):
    """A rendered field may use a past tense or inflected attribute."""
    from ..research.requirements import terms as stems
    return target & research_terms(quote) or stems(" ".join(target)) & stems(quote)


def _field_warnings(chunks, criteria):
    """Preserve adverse context on short fields without giving it positive credit."""
    from ..research.integrity import adjacent_field_conflict

    if len(chunks) < 2 or not criteria:
        return set()
    focus = set().union(*(topic_terms(rule) for rule in criteria))
    visible = [c for c in chunks[:200] if c.get("method", "rendered_dom") == "rendered_dom"]
    fields = [c for c in visible if field_excerpt(c) and ":" in c["quote"]]
    targets = [c for c in fields if _field_match(focus, c["quote"])][:12]
    return {id(other) for c in targets for other in visible
            if c is not other and c.get("heading") == other.get("heading")
            and adjacent_field_conflict(c["quote"], other["quote"])}


def matching_fields(evidence, objective):
    target = topic_terms(objective)
    return [e for e in evidence if field_excerpt(e) and _field_match(target, e["quote"])]


def lookup_excerpts(evidence, objective):
    """Offer literal fields and a bounded sample of other ranked, rendered evidence."""
    fields = matching_fields(evidence, objective)
    if not fields:
        return []
    # A label can match just the subject. Keep competing answers or facts
    # expressed as prose available without admitting hidden metadata.
    alternatives = [row for row in evidence if row not in fields
                    and row.get("extraction_method") == "rendered_dom" and len(row["quote"]) <= 700]
    return fields + alternatives[:3]


def comparison_entities(objective, declared=()):
    literal = set(words(objective))
    names = [name for name in declared if terms(name) and terms(name) <= literal]
    match = re.search(r"^\s*(?:please\s+)?(?:compare|rank)\s+(.+)|\b(?:differences?|comparison)\s+between\s+(.+)",
                      objective, re.I)
    text = (match[1] or match[2]) if match else (
        objective if literal & {"vs", "versus"} else ""
    )
    if not text:
        conversational = re.fullmatch(
            r"\s*(?:please\s+)?how (?:does|do) (.+?) (?:compare (?:to|with)|stack up against|differ from) (.+)",
            objective, re.I,
        )
        if conversational:
            text = conversational[1] + " versus " + conversational[2]
    if text and len(names) < 2:
        prefix = re.match(r".+?\s+for\s+(.+\s+(?:versus|vs\.?|against)\s+.+)", text, re.I)
        if prefix:
            text = prefix[1]
        subjects = re.split(r"\s+(?:on|by|across|in terms of|based on|with respect to|for|using)\s+|[!?;\n]", text, maxsplit=1, flags=re.I)[0]
        parts = re.split(r",\s*(?:and\s+)?|\s+(?:with|against|versus|vs\.?|and)\s+", subjects, flags=re.I)
        if len(parts) > 1:
            names.extend(part.strip(" .") for part in parts if terms(part) and len(words(part)) <= 8)
    return list({name.casefold(): name for name in names}.values())[:8]


_RANK = re.compile(r"^\s*(?:please\s+)?rank\s+", re.I)
_FIT = re.compile(r"^(?:fit|suitability|relevance)\s+(?:for|to)\s+(.+)", re.I)


def ranking_gap(objective, rows):
    """A judgment of relative fit requires evidence for every named alternative."""
    if not _RANK.match(objective):
        return False
    requested = comparison_entities(objective)
    if len(requested) < 2:
        return False
    evidence = tuple(rows)
    for entity in requested:
        name = terms(entity)
        if not any(name <= terms(row.get("record_subject", "")) or name <= terms(row["quote"])
                   for row in evidence):
            return True
    # Suitability is an inference about the described functions. Require
    # positive evidence for the use case. Silence about a rival's capability
    # cannot independently establish that the rival lacks that capability.
    criterion = re.split(r"\s+(?:by|on|based on)\s+", objective, maxsplit=1, flags=re.I)
    purpose = _FIT.match(criterion[-1]) if len(criterion) == 2 else None
    return bool(purpose and not any(topical_match(purpose[1], row["quote"]) and any(
        terms(entity) <= terms(row.get("record_subject", "")) or terms(entity) <= terms(row["quote"])
        for entity in requested
    ) for row in evidence))


def comparison_dimensions(objective, criteria=()):
    if not re.match(r"\s*(?:please\s+)?compare\b", objective, re.I) and not comparison_entities(objective):
        return []
    fields = {}
    prefix = re.match(r"\s*(?:please\s+)?compare\s+(.+?)\s+for\s+.+\s+(?:versus|vs\.?|against)\s+", objective, re.I)
    requirements = [prefix[1]] if prefix else []
    for requirement in (objective, *criteria):
        match = re.search(r"\s+(?:on|by|across|in terms of|based on|with respect to)\s+([^.!?;\n]+)", requirement, re.I)
        if match:
            requirements.append(match[1])
    for requirement in requirements:
        for part in re.split(r"\s+and\s+|,\s*", requirement, flags=re.I):
            name = part.strip()
            if _RANK.match(objective) and _FIT.match(name):
                # The objective-level ranking check covers this judgment.
                continue
            if terms(name) and len(words(name)) <= 12:
                fields.setdefault(name.casefold(), name)
    return list(fields.values())[:8]


def ranked_chunks(chunks, objective, title, entities=(), criteria=(), *, prefer_fields=False):
    target = research_terms(" ".join((objective, *criteria))) - STOP
    title_terms = terms(title)
    title_entities = [entity for entity in entities if terms(entity) <= title_terms]
    output = []
    warnings = _field_warnings(chunks, (objective, *criteria))
    for chunk in chunks:
        quote = chunk["quote"]
        body = terms(quote)
        warning = id(chunk) in warnings
        if not warning and len(body) < (2 if chunk.get("row") or field_excerpt(chunk) else 4):
            continue
        heading = chunk["heading"]
        section = terms(heading)
        matched = [entity for entity in entities if terms(entity) <= body or terms(entity) <= section
                   or terms(entity) <= terms(chunk.get("item_name", ""))]
        if not matched and len(title_entities) == 1:
            matched = title_entities
        query_context = research_terms(title + " " + heading) - STOP
        hits = target & research_terms(quote)
        topical_hits = topic_terms(objective) & research_terms(quote)
        score = 3 * len(hits) + 8 * len(topical_hits) + len(target & query_context) + 3 * len(matched)
        if warning or hits or matched or topical_hits or len(target & query_context) >= 2:
            # A long description may repeat the subject many times. Do not let
            # that fill the capture window before requested fields are seen.
            priority = warning or bool(prefer_fields and topical_hits and field_excerpt(chunk))
            output.append(((priority, score), {**chunk, "entities": matched}))
    ranked = [item for _, item in sorted(output, key=lambda pair: pair[0], reverse=True)]
    leaders = []
    # Preserve each observed ranked entry before repeated introductory passages.
    # This is extraction coverage, not a claim that the items satisfy the task.
    ranked_items = set()
    for item in ranked:
        key = (item.get("rank"), item.get("item_name"))
        if (item.get("ranked_item") or item.get("collection_item")) and key not in ranked_items:
            ranked_items.add(key)
            leaders.append(item)
    for entity in entities:
        best = next((item for item in ranked if entity in item["entities"]), None)
        if best and best not in leaders:
            leaders.append(best)
    return leaders + [item for item in ranked if item not in leaders]


def evidence_scope(row, title=""):
    """Distinguish records without making syndicated text independent evidence."""
    from ..research.integrity import NUMBER
    from ..research.requirements import normalized

    measured = (row.get("method", row.get("extraction_method", "rendered_dom")) == "rendered_dom"
                and len(row["quote"]) <= 700 and NUMBER.search(row["quote"]))
    if field_excerpt(row) or measured:
        # Keep the same title fallback as the verifier across fragment
        # changes and single-page applications replacing the current card.
        heading = row.get("heading") or row.get("source_title") or title
        return "\0".join(normalized(k or "") for k in
                         (row.get("item_name"), heading, row.get("table_owner"), row.get("table_header")))
    return row.get("item_name", "")


def evidence_key(url, row, title=""):
    """The same captured identity binds deduplication, citations and skill validation."""
    return url.split("#", 1)[0], row["quote"], evidence_scope(row, title)


def evidence_reference(key):
    return "dom-" + hashlib.sha256("\0".join(key).encode()).hexdigest()[:24]


def rendered_context(chunk, title):
    """Keep a field's provenance intact on both discovery and manual selection."""
    return {"heading": chunk.get("heading", ""), "source_title": title,
            **{k: chunk[k] for k in ("ranked_item", "collection_item", "item_name", "rank", "row",
                                       "record_subject", "table_header", *CELL_CONTEXT) if k in chunk},
            "location": chunk.get("location", chunk.get("heading", "")),
            "extraction_method": chunk.get("method", "rendered_dom")}


def capture_evidence(observation, store, step_id, entities, criteria, *, max_records=40):
    if len(store) >= max_records:
        return 0
    if not usable_document(observation.get("http_status")):
        return 0
    url = observation["url"]
    seen = {evidence_key(source["url"], source) for source in store}
    quotes = {(source["quote"], tuple(sorted(source.get("entities", []))), evidence_scope(source)) for source in store}
    added = 0
    warnings = _field_warnings(observation.get("research_chunks", ()), criteria)
    batch_limit = max(8, sum(bool(chunk.get("ranked_item") or chunk.get("collection_item")) for chunk in observation.get("research_chunks", ())))
    for chunk in observation.get("research_chunks", ()):
        quote = chunk["quote"]
        key = evidence_key(url, chunk, observation.get("title", ""))
        context = " ".join((observation.get("title", ""), chunk.get("heading", ""), urlsplit(url).path))
        # Context can establish candidate relevance, never semantic verification.
        hints = [item for item in criteria if topical_match(item, quote) or (
            len(terms(quote)) >= 4 and topical_match(item, context)
        ) or (
            field_excerpt(chunk) and _field_match(topic_terms(item), quote)
            and topical_match(item, context + " " + quote)
        )]
        relevant = (bool(chunk["entities"]) if entities else bool(hints)) or id(chunk) in warnings
        quote_scope = (quote, tuple(sorted(chunk["entities"])), key[2])
        if quote_scope in quotes and key not in seen and relevant:
            original = next((item for item in store if item["quote"] == quote
                             and tuple(sorted(item.get("entities", []))) == quote_scope[1]
                             and evidence_scope(item) == quote_scope[2]), None)
            if original is not None:
                alternatives = original.setdefault("duplicate_sources", [])
                if url not in {item["url"] for item in alternatives} and len(alternatives) < 12:
                    alternatives.append({"url": url, "step_id": step_id, "retrieved_at": time.time()})
        if key in seen or quote_scope in quotes or not relevant:
            continue
        store.append({"id": evidence_reference(key), "url": url, "quote": quote, "step_id": step_id,
                      "entities": chunk["entities"], **rendered_context(chunk, observation.get("title", "")),
                      "retrieved_at": time.time(), "content_fingerprint": hashlib.sha256(quote.encode()).hexdigest(),
                      "verification_status": "candidate", "task_relevance": len(hints),
                      "criteria_hints": [item for item in criteria if (
                          bool(terms(item) & terms(quote)) if entities else item in hints
                      )]})
        seen.add(key)
        quotes.add(quote_scope)
        added += 1
        if added >= batch_limit or len(store) >= max_records:
            break
    return added


def evidence_subjects(evidence, entities):
    quote = terms(evidence["quote"])
    explicit = [name for name in entities if name in evidence.get("entities", []) or terms(name) <= quote]
    if explicit:
        return explicit
    title = terms(evidence.get("source_title", "") + " " + evidence.get("heading", "") + " " + evidence.get("item_name", ""))
    contextual = [name for name in entities if terms(name) <= title]
    return contextual if len(contextual) == 1 else []


def coverage(evidence, entities, criteria):
    return {
        "entities": {entity: [row["id"] for row in evidence if entity in evidence_subjects(row, entities)]
                     for entity in entities},
        "criteria": {criterion: [row["id"] for row in evidence if (
            criterion in row.get("criteria_hints", []) or bool(terms(criterion) & terms(row["quote"]))
            if entities else criterion in row.get("criteria_hints", []) or topical_match(criterion, row["quote"])
        )] for criterion in criteria},
    }


def comparison_coverage(evidence, entities, dimensions):
    """A passage must bind the subject and the dimension within one observed source."""
    result, measurements = {}, {}
    for entity in entities:
        entity_terms = terms(entity)
        candidates = [row for row in evidence if entity in evidence_subjects(row, entities)]
        cells = result[entity] = {}
        for dimension in dimensions:
            ranked = []
            for row in candidates:
                quote = row["quote"]
                body_match = topical_match(dimension, quote)
                if not body_match and "table_owner" not in row and "table_header" not in row:
                    if row["id"] not in measurements:
                        measurements[row["id"]] = measured_dimension(quote)
                    item = measurements[row["id"]]
                    body_match = bool(item and terms(item.subject) == entity_terms
                                      and topic_terms(dimension) == {item.dimension})
                heading_match = topical_match(dimension, row.get("heading", ""))
                if body_match or heading_match and len(terms(quote)) >= 3:
                    score = (4 * body_match + 2 * (entity_terms <= terms(quote))
                             + (entity_terms <= terms(row.get("source_title", ""))))
                    ranked.append((score, row["id"]))
            cells[dimension] = [identifier for _, identifier in sorted(ranked, key=lambda item: -item[0])]
    return result


def destination_key(url):
    parsed = urlsplit(url)
    return parsed._replace(fragment="").geturl()


def guard_navigation(history, destination, observed_url, evidence_count):
    target = destination_key(destination)
    if target == destination_key(observed_url) or history.get(target) == evidence_count:
        raise ValueError("This research destination was already observed without new evidence. Choose another source.")
    return target



def repair_exact_citations(claims, evidence):
    """Repair only uniquely attributable literal excerpts, not paraphrases."""
    for claim in claims:
        text = " ".join(claim.text.split())
        if len(text) < 20:
            continue
        if any(text in " ".join(evidence[key]["quote"].split()) for key in claim.evidence_ids if key in evidence):
            continue
        candidates = [key for key, row in evidence.items() if text in " ".join(row["quote"].split())]
        if len(candidates) == 1:
            claim.evidence_ids = candidates


def claim_verification_criteria(claims, evidence, *, verify_excerpts=False):
    required = {}
    for index, claim in enumerate(claims, 1):
        text = " ".join(claim.text.split())
        if not verify_excerpts and len(claim.evidence_ids) == 1 and any(
            text == " ".join(evidence[key]["quote"].split())
            for key in claim.evidence_ids if key in evidence
        ):
            continue
        required[f"Claim {index}: {claim.text}"] = set(claim.evidence_ids)
    return required


def verification_failures(verification, criteria, offered, claim_checks):
    problems = []
    checks = verification.checks
    if not verification.complete:
        problems.append("Verifier marked completion false")
    if len(checks) != len(criteria) or {check.criterion for check in checks} != set(criteria):
        problems.append("Verifier did not return exactly one check per required criterion")
    for check in checks:
        label = check.criterion[:160]
        cited = set(check.evidence_ids)
        if not check.met:
            problems.append("Unmet criterion: " + label)
        if not cited:
            problems.append("Missing evidence IDs: " + label)
        elif not cited <= offered:
            problems.append("Unknown or unoffered evidence IDs: " + label)
        elif check.criterion in claim_checks and not cited <= claim_checks[check.criterion]:
            problems.append("Claim citation mismatch: " + label)
    return problems


def citation_candidates(claims, evidence):
    """Bounded suggestions for a subsequent decision; not entailment judgments."""
    output = []
    for claim in claims[:6]:
        subject = topic_terms(claim.text)
        ranked = sorted(evidence.values(), key=lambda row: len(subject & semantic_terms(row["quote"])), reverse=True)
        output.append({
            "text": claim.text[:350], "cited_ids": claim.evidence_ids,
            "candidates": [{"id": row["id"], "quote": row["quote"][:450]}
                           for row in ranked[:2] if subject & semantic_terms(row["quote"])],
        })
    return output
