"""Shared, read-only guards for observed collections."""
import re
from urllib.parse import parse_qsl, unquote, urlsplit


_CREDENTIAL = re.compile(
    r"(?:^|[-_.])(?:api[-_]?key|(?:access|refresh|auth|id)?[-_]?token|pass[-_]?(?:word|wd|code)|secret|"
    r"otp|pin|one[-_]?time[-_]?code|"
    r"session(?:[-_]?id)?|sid|sig(?:nature)?|credential|authorization|auth|private[-_]?key)$", re.I,
)


def sensitive_url(url: str) -> bool:
    """Flag credential-bearing destinations before admission to public history."""
    if not isinstance(url, str) or not url or "[redacted]" in url or any(c in url for c in "\r\n\t"):
        return True
    try:
        page = urlsplit(url)
        if page.scheme not in {"https", "http"}:
            return url not in {"about:blank", "about:srcdoc"}
        if page.username is not None or page.password is not None:
            return True
        if not page.hostname or page.port == 0:
            return True
        # Check fragment parameters too, including client-side routing and
        # percent-encoded names. Never serialize values for these destinations.
        for component in (page.query, page.fragment):
            for name in re.findall(r"(?:^|[?&;#])([^?&;#=]+)=", unquote(component)):
                if _CREDENTIAL.search(name.strip()):
                    return True
        return False
    except ValueError:
        return True


def redact_url(url: str) -> str:
    return "[redacted]" if sensitive_url(url) else url


def _paging(name, value):
    return (name.casefold() in {"page", "p", "offset"} and re.fullmatch(r"[0-9]{1,10}", value)
            and (name.casefold() == "offset" or int(value) > 0))


def filtered_url(url):
    """An unrecognized selector cannot certify an unfiltered inventory."""
    # Bare query flags, blank values and opaque cursors can all select
    # subsets. Only a single, explicit numeric paging field is unambiguous.
    page = urlsplit(url)
    fields = parse_qsl(page.query, keep_blank_values=True)
    if page.fragment:
        fields.extend(parse_qsl(page.fragment.removeprefix("?"), keep_blank_values=True))
    if not fields:
        return bool(page.query or page.fragment)
    return len(fields) != 1 or not _paging(*fields[0])


def same_partial_view(previous, current):
    """Permit cycle detection in an already partial view, never prove coverage."""
    def selectors(url):
        page = urlsplit(url)
        fields, paging = [], 0
        for section, raw in enumerate((page.query, page.fragment.removeprefix("?"))):
            for name, value in parse_qsl(raw, keep_blank_values=True):
                if _paging(name, value):
                    paging += 1
                else:
                    fields.append((section, name, value))
        return fields if paging <= 1 else []

    source = selectors(previous)
    return bool(source) and source == selectors(current)


# Use the same conservative test for the cache stamp and evidence itself.
# checkVisibility() alone accepts zero-area boxes and transparent glyphs.
# Unknown clip geometry cannot prove that the underlying text was rendered.
PAINTED_EVIDENCE = r"""
 const paintBounds=new WeakMap(),paintedNodes=new WeakMap();
 const bounds=(node,depth=0)=>{
   if(!node)return [-Infinity,-Infinity,Infinity,Infinity];
   if(paintBounds.has(node))return paintBounds.get(node);
   if(depth>=64)return null;
   const parent=node.parentElement || node.getRootNode().host;
   let area=bounds(parent,depth+1);
   if(area){
     const s=getComputedStyle(node);
     if(s.contentVisibility==='hidden'||(s.clipPath&&s.clipPath!=='none')||(s.clip&&s.clip!=='auto')||
        /\bopacity\(0(?:\.0+)?%?\)/i.test(s.filter))area=null;
     else{
       const x=/^(?:hidden|clip)$/.test(s.overflowX),y=/^(?:hidden|clip)$/.test(s.overflowY);
       if(x||y){
         const r=node.getBoundingClientRect();
         area=[x?Math.max(r.left,area[0]):area[0],y?Math.max(r.top,area[1]):area[1],
               x?Math.min(r.right,area[2]):area[2],y?Math.min(r.bottom,area[3]):area[3]];
       }
     }
   }
   paintBounds.set(node,area);
   return area;
 };
 const painted=e=>{
   if(paintedNodes.has(e))return paintedNodes.get(e);
   const area=e.checkVisibility({checkOpacity:true,opacityProperty:true,
     checkVisibilityCSS:true,visibilityProperty:true})&&bounds(e);
   let ok=false;
   if(area){
     const box=e.getBoundingClientRect(),style=getComputedStyle(e);
     const ink=style.webkitTextFillColor||style.color;
     ok=Math.min(box.right,area[2])>Math.max(box.left,area[0]) &&
        Math.min(box.bottom,area[3])>Math.max(box.top,area[1]) && parseFloat(style.fontSize)>0 &&
        !/^(?:transparent|rgba\([^)]*,\s*0(?:\.0+)?\)|.*\/\s*0(?:\.0+)?%?\))$/i.test(ink);
   }
   paintedNodes.set(e,ok);
   return ok;
 };
"""


# CSSOM changes do not necessarily mutate the tree or change innerText.
# A cache entry is valid only when the complete bounded rendering agrees.
RENDER_REVISION = """s=>{
""" + PAINTED_EVIDENCE + """
 const roots=[document], flags=[];
 const text=document.body?.innerText ?? '';
 let complete=text.length<=131072;
 for(let i=0;i<roots.length&&complete;i++){
   const walker=document.createTreeWalker(roots[i],NodeFilter.SHOW_ELEMENT);
   for(let node=walker.nextNode();node;node=walker.nextNode()){
     if(flags.length>=6000 || (node.shadowRoot&&roots.length>=64)){complete=false;break;}
     if(node.shadowRoot)roots.push(node.shadowRoot);
     flags.push(painted(node) ? '1':'0');
   }
 }
 const signature=complete ? flags.join('') : null;
 if(!complete || s.rendered!==text || s.visibility!==signature){
   s.rendered=complete ? text : undefined;
   s.visibility=signature;
   s.renderRevision=(s.renderRevision||0)+1;
 }
 return s.renderRevision;
}"""


RENDERED_EVIDENCE = PAINTED_EVIDENCE + r"""
 const shownIn = (e,dialog) => {
   let owner=null;
   for(let n=e;n;n=n.getRootNode().host){
     if(n.closest('[hidden],[inert],[aria-hidden=true]'))return false;
     owner ||= n.closest('dialog,[role=dialog],[role=alertdialog]');
   }
   return owner===dialog && painted(e);
 };
 const shown = e => shownIn(e,null);
 const readableIn = (e,dialog) => {
   const privateRegion = 'form,input,select,textarea,[contenteditable]:not([contenteditable=false])';
   if (!shownIn(e,dialog) || e.closest(privateRegion) || e.querySelector(privateRegion)) return false;
   // innerText may contain rendered but aria-hidden, inert or transparent text.
   // Do not send such text to a classifier or emit it as public evidence.
   const descendants=e.querySelectorAll('*');
   if (descendants.length>256) return false;
   for (const n of descendants) {
     if (n.getClientRects().length && !shownIn(n,dialog) && n.innerText?.trim()) return false;
   }
   return true;
 };
 const readable = e => readableIn(e,null);
"""


# Form values are live properties. Reading attributes or all option text
# cannot establish the active result set. Return only a filter indicator.
COLLECTION_STATE = RENDERED_EVIDENCE + r"""
 // Microdata and link relations are token lists. A wrapper or an extra
 // itemprop must not silently demote a tag into ordinary descriptive prose.
 const ariaLabels=(...labels)=>labels.map(label=>'[aria-label="'+label+'" i]').join(',');
 const categorySelector='[itemprop~="category" i],[data-category-label],.category,'+ariaLabels('category','categories');
 const topicMetadata='[rel~="tag" i],[itemprop~="keywords" i],[data-tag-label],'+
   ariaLabels('tag','tags','topic','topics','keyword','keywords');
 const topicSelector='a[href],'+topicMetadata;
 const titleSelector='h2,h3,h4,[role=heading],[itemprop~="name" i],'+ariaLabels('title','name');
 const topicLink=e=>e.matches(topicMetadata) ||
   /\/(?:tags?|topics?|categor(?:y|ies))\/[^/]+\/?$/i.test(e.pathname || '');
 const collectionFiltered = scope => {
   const controls=document.querySelectorAll('select,input,textarea,[role=searchbox],[aria-checked=true],'+
     '[aria-pressed=true],[role=option][aria-selected=true],[role=tab][aria-selected=true]');
   if (controls.length>1000) return true;
   const label=e=>e ? [
     e.getAttribute('aria-label'),e.name,e.id,e.placeholder,
     ...(e.getAttribute('aria-labelledby')||'').split(/\s+/).slice(0,8).map(id=>e.getRootNode().getElementById(id)?.innerText),
     ...[...(e.labels||[])].slice(0,8).map(l=>l.innerText),
     e.querySelector(':scope > legend,:scope > summary')?.innerText
   ].join(' ').replace(/[_-]+/g,' ').slice(0,1000) : '';
   const facet=/\b(?:filters?|refine|facets?|tags?|categor(?:y|ies)|topics?|price|pricing|search|query)\b/i;
   const presentation=/\b(?:sort(?:ed)?|order by|per page|page size|layout|view mode)\b/i;
   const neutral=(value,context)=>{
     // "All" may reset a facet. A longer value must actually name that
     // facet or the collection, without adding a qualifying phrase.
     const match=/^(?:all|any)(?:\s+(\S+))?$/i.exec(clean(value));
     const unit=s=>s.toLowerCase().replace(/ies$/,'y').replace(/s$/,'');
     return !!match && (!match[1] || clean(context).split(' ').map(unit).includes(unit(match[1])));
   };
   const heading=scope.querySelector('h1,[role=heading]');
   const subject=heading && readable(heading) ? clean(heading.innerText).slice(0,200) : '';
   for (const e of controls) {
     if (e.matches('input[type=password],input[type=hidden],input[type=file],input[type=button],'+
                   'input[type=reset],input[type=submit],input[type=image]')) continue;
     const selected=e.matches('input[type=checkbox],input[type=radio],[aria-checked=true],[aria-pressed=true],[aria-selected=true]');
     if (selected && e.matches('input') && !e.checked) continue;
     const group=e.closest('fieldset,[role=group],[role=radiogroup],[role=listbox],[role=tablist],details,section,aside,form');
     const groupName=label(group);
     const context=clean(label(e)+' '+groupName);
     const explicit=facet.test(context) || !!e.closest('[role=search]');
     // A collapsed drawer can still constrain the results. An unrelated
     // hidden text/search field cannot supply evidence about the list.
     if (!shown(e) && !e.closest('details:not([open])') && !(selected && explicit)) continue;
     const central=scope.contains(e) && !e.closest('header,footer,nav,article,tbody,[role=listitem]');
     const search=e.matches('input[type=search],[role=searchbox],input[name=q]');
     const grouped=!!group?.matches('fieldset,[role=group],[role=radiogroup],[role=listbox],[role=tablist],details');
     const choices=e.matches('select') ? e.options :
       (e.matches('[role=tab],[role=option],[aria-pressed]') ? e.parentElement?.children : null);
     if (choices?.length>1000) return true;
     const alternatives=[...(choices||[])].some(n=>n!==e && /^(?:all|any)(?:\s|$)/i.test(clean(n.label||n.innerText)));
     const candidate=explicit||grouped||alternatives;
     if (e.matches('select')) {
       if (!candidate && (!central||presentation.test(context))) continue;
       if ([...e.selectedOptions].some(o=>!neutral(o.label,context+' '+subject) &&
          !(o.value==='' && /^(?:select|choose)\b/i.test(clean(o.label))))) return true;
     } else if (selected) {
       const choice=clean(e.innerText) || clean(e.labels?.[0]?.innerText) || e.getAttribute('aria-label') || e.value;
       if (!candidate && !(central && (e.type==='radio' || /\b(?:only|include|exclude|show|hide)\b/i.test(choice)))) continue;
       if (!neutral(choice,groupName+' '+subject)) return true;
     } else {
       const field=central && e.matches('input:not([type]),input[type=text],input[type=number]') &&
         !e.closest('form') && !!context && !presentation.test(context);
       if ((explicit || search && central || field) && clean(e.value ?? e.innerText)) return true;
     }
   }
   return false;
 };
"""
