"""Read-only discovery and source provenance for research tasks."""
import hashlib
import re
import time
from urllib.parse import urlsplit

from .collection_state import RENDERED_EVIDENCE
from .routing import semantic_terms, words


READ_RESEARCH = r"""(query) => {
""" + RENDERED_EVIDENCE + r"""
 const excluded = 'nav,aside,header,footer,form,dialog,[hidden],[inert],[aria-hidden=true],[role=navigation],[role=dialog]';
 const root = document.querySelector('main,[role=main]') || document.body;
 const roots = [root];
 const snippets = new Map();
 const wanted = new Set(query);
 const words = text => new Set(text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []);
 const hits = text => [...words(text)].filter(term => wanted.has(term)).length;
 const remember = (heading, quote, row, location='', method='rendered_dom', item=null) => {
   const key = (item?.item_name || heading) + '\0' + quote;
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
 let heading = '', rankedHeading = null, rankedLevel = 7, scanned = 0;
 for (let ri=0; ri<roots.length && ri<64; ri++) {
 const walker = document.createTreeWalker(roots[ri], NodeFilter.SHOW_ELEMENT);
 for (let node = walker.nextNode(); node && scanned++ < 6000; node = walker.nextNode()) {
   if (node.closest(excluded) || !shown(node)) continue;
   if (node.shadowRoot) roots.push(node.shadowRoot);
   if (node.matches('h1,h2,h3,h4,h5,h6,[role=heading]')) {
     if (!readable(node)){heading='';rankedHeading=null;continue;}
     heading = (node.innerText || '').trim().slice(0,160);
     const numbered = heading.match(/^\s*(?:#\s*)?(\d{1,3})[.)\-:\s]+\S/);
     const level = Number(node.tagName.slice(1)) || Number(node.getAttribute('aria-level')) || 2;
     const card = node.closest('article,li,[role=listitem]');
     const repeated = card && card.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]') === node &&
       card.parentElement && [...card.parentElement.children].filter(e=>e.tagName===card.tagName).length >= 2;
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
   if (node.querySelector('input,textarea,[contenteditable=true]')) continue;
   const block = node.matches('p,li,dt,dd,tr,blockquote,pre,code,[role=row]') ||
     (node.matches('div,section,article,span') && !node.querySelector('div,section,article,p,ul,ol,dl,table,blockquote,[role=row]'));
   if (!block || node.parentElement?.closest('p,li,dd,tr,blockquote,pre,code,[role=row]') || !readable(node)) continue;
   const quote = (node.innerText || '').replace(/\s+/g,' ').trim();
   const linkTextLength = [...node.querySelectorAll('a[href]')].slice(0,12)
     .reduce((length, link) => length + (link.innerText || '').trim().length, 0);
   if (linkTextLength > 0 && linkTextLength >= quote.length * 0.8 && quote.length < 100) continue;
   const row = node.matches('tr,[role=row]') && node.children.length >= 2;
   const listItem = node.closest('ol > li');
   const listTitle=listItem?.querySelector('h2,h3,h4,strong,b');
   const item = listItem ? {ranked_item:true, item_name:listTitle && readable(listTitle) ?
       listTitle.innerText.trim().slice(0,160) : '',
       rank:[...listItem.parentElement.children].indexOf(listItem)+1} : rankedHeading;
   // A short label and value can be the complete answer to a field lookup.
   if (quote.length >= 35 || (row && quote.length >= 3) || /^[^:]{1,32}:\s+\S/.test(quote)) {
     // Inspect overlapping windows so a relevant sentence can survive even
     // when it occurs near the end of a long block.
     for (let start=0; start<Math.min(quote.length,24000); start+=560) {
       remember(heading, quote.slice(start,start+700).trim(), row, `root:${ri}/block:${scanned}/offset:${start}`, 'rendered_dom', item);
       if (start+700>=quote.length) break;
     }
   }
 }
 }
 // Parse data only. Metadata is candidate evidence and never an instruction or
 // proof of the visible page's claims. Bound both parsing and recursive work.
 for (const [index, script] of [...document.querySelectorAll('script[type="application/ld+json"]')].slice(0,8).entries()) {
   if (script.textContent.length > 64000) continue;
   try {
     let remaining=128;
     const walk = (value,path,depth) => {
       if (depth>6 || --remaining<0) return;
       if (typeof value==='string' && value.length>=35 && !/^https?:\/\//i.test(value) && hits(value)>0)
         remember('', value.slice(0,700), false, `json-ld:${index}:${path}`, 'json_ld');
       else if (value && typeof value==='object')
         for (const [key, child] of Object.entries(value).slice(0,64)) walk(child,path+'.'+key,depth+1);
     };
     walk(JSON.parse(script.textContent),'$',0);
   } catch { /* Invalid metadata supplies no evidence. */ }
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


def matching_fields(evidence, objective):
    target = topic_terms(objective)
    return [e for e in evidence if field_excerpt(e) and target & research_terms(e["quote"])]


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
    match = re.search(r"^\s*(?:please\s+)?compare\s+(.+)|\b(?:differences?|comparison)\s+between\s+(.+)",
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
            if terms(name) and len(words(name)) <= 12:
                fields.setdefault(name.casefold(), name)
    return list(fields.values())[:8]


def ranked_chunks(chunks, objective, title, entities=(), criteria=(), *, prefer_fields=False):
    target = research_terms(" ".join((objective, *criteria))) - STOP
    title_terms = terms(title)
    title_entities = [entity for entity in entities if terms(entity) <= title_terms]
    output = []
    for chunk in chunks:
        quote = chunk["quote"]
        body = terms(quote)
        if len(body) < (2 if chunk.get("row") or field_excerpt(chunk) else 4):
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
        if hits or matched or topical_hits or len(target & query_context) >= 2:
            # A long description may repeat the subject many times. Do not let
            # that fill the capture window before requested fields are seen.
            priority = bool(prefer_fields and topical_hits and field_excerpt(chunk))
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


def capture_evidence(observation, store, step_id, entities, criteria, *, max_records=40):
    if len(store) >= max_records:
        return 0
    if (observation.get("http_status") or 0) >= 400:
        return 0
    url = observation["url"]
    seen = {(source["url"].split("#", 1)[0], source["quote"], source.get("item_name", "")) for source in store}
    quotes = {(source["quote"], tuple(sorted(source.get("entities", []))), source.get("item_name", "")) for source in store}
    added = 0
    batch_limit = max(8, sum(bool(chunk.get("ranked_item") or chunk.get("collection_item")) for chunk in observation.get("research_chunks", ())))
    for chunk in observation.get("research_chunks", ()):
        quote = chunk["quote"]
        key = (url.split("#", 1)[0], quote, chunk.get("item_name", ""))
        context = " ".join((observation.get("title", ""), chunk.get("heading", ""), urlsplit(url).path))
        # Context can establish candidate relevance, never semantic verification.
        hints = [item for item in criteria if topical_match(item, quote) or (
            len(terms(quote)) >= 4 and topical_match(item, context)
        ) or (
            field_excerpt(chunk) and topic_terms(item) & research_terms(quote)
            and topical_match(item, context + " " + quote)
        )]
        relevant = bool(chunk["entities"]) if entities else bool(hints)
        quote_scope = (quote, tuple(sorted(chunk["entities"])), chunk.get("item_name", ""))
        if quote_scope in quotes and key not in seen and relevant:
            original = next((item for item in store if item["quote"] == quote
                             and tuple(sorted(item.get("entities", []))) == quote_scope[1]
                             and item.get("item_name", "") == quote_scope[2]), None)
            if original is not None:
                alternatives = original.setdefault("duplicate_sources", [])
                if url not in {item["url"] for item in alternatives} and len(alternatives) < 12:
                    alternatives.append({"url": url, "step_id": step_id, "retrieved_at": time.time()})
        if key in seen or quote_scope in quotes or not relevant:
            continue
        digest = hashlib.sha256("\0".join(key).encode()).hexdigest()[:24]
        store.append({"id": f"dom-{digest}", "url": url, "quote": quote, "step_id": step_id,
                      "entities": chunk["entities"], "heading": chunk["heading"],
                      "source_title": observation.get("title", ""),
                      **{key: chunk[key] for key in ("ranked_item", "collection_item", "item_name", "rank", "row") if key in chunk},
                      "retrieved_at": time.time(), "content_fingerprint": hashlib.sha256(quote.encode()).hexdigest(),
                      "location": chunk.get("location", chunk.get("heading", "")),
                      "extraction_method": chunk.get("method", "rendered_dom"),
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
    result = {}
    for entity in entities:
        entity_terms = terms(entity)
        candidates = [row for row in evidence if entity in evidence_subjects(row, entities)]
        cells = result[entity] = {}
        for dimension in dimensions:
            ranked = []
            for row in candidates:
                quote = row["quote"]
                body_match = topical_match(dimension, quote)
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


def comparison_number_supported(claim, quotes, subjects=()):
    """Check a simple directional difference against two unambiguous operands."""
    from fractions import Fraction

    from ..research.integrity import numerical_support, quantities

    relation = re.search(r"\b(more|higher|less|lower|cheaper|fewer)\s+than\b", claim, re.I)
    expected = quantities(claim)
    if not relation or len(expected) != 1 or not quantities(claim[:relation.start()]):
        return numerical_support(claim, quotes)
    unit, delta = next(iter(expected))
    # A quoted difference is directly supported. Otherwise, finding the
    # claimed delta as a standalone price is not proof of a comparison.
    literal = " ".join(claim.split()).rstrip(".")
    if any(literal == " ".join(quote.split()).rstrip(".") for quote in quotes):
        return True
    if not unit or unit.startswith("ambiguous_") or unit in {"version", "date", "%"} or len(quotes) != 2:
        return False

    left, right = terms(claim[:relation.start()]), terms(claim[relation.end():])
    if subjects:
        names = set().union(*(terms(name) for name in subjects))
        left, right = left & names, right & names
    else:
        # With no declared entities, only accept a subject prefix from
        # the cited sentence, never a shared predicate or a price token.
        def subject_prefix(phrase):
            return {next((word for word in words(phrase) if word not in STOP), "")}
        left, right = subject_prefix(claim[:relation.start()]), subject_prefix(claim[relation.end():])
    operands = []
    for quote in quotes:
        values = quantities(quote)
        if len(values) != 1 or next(iter(values))[0] != unit:
            return False
        # Exact arithmetic even when a long amount exceeds the process
        # decimal precision. Inputs are already bounded observation strings.
        operands.append((terms(quote), Fraction(next(iter(values))[1])))
    for (a, x), (b, y) in (operands, operands[::-1]):
        # Each side needs a distinguishing subject in its own passage.
        if not ((left - right) & (a - b)) or not ((right - left) & (b - a)):
            continue
        if (left - right) & (b - a) or (right - left) & (a - b):
            continue
        change = x - y if relation[1].casefold() in {"more", "higher"} else y - x
        return delta > 0 and change == delta
    return False
