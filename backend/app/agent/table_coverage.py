"""Bounded, read-only counterevidence for both table collection paths."""
import re


# Keep the rendered reader and the independent quote check on the same
# interval grammar. A page number is never an inventory denominator.
_UNITS = r"(?:rows?|records?|results?|items?|entr(?:y|ies)|listings?)"
_RANGE = re.compile(
    rf"(?:showing\s+)?(?:{_UNITS}\s+)?([\d,]+)\s*(?:[-–—]|to)\s*([\d,]+)\s+(?:of|out of)\s+"
    rf"([\d,]+)(?:\s+(?:matching\s+)?{_UNITS})?\.?", re.I | re.ASCII,
)
_INTEGER = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)", re.ASCII)


def interval_count(quote):
    match = _RANGE.fullmatch(quote)
    if not match:
        return None
    if not all(_INTEGER.fullmatch(part) for part in match.groups()):
        raise ValueError("The observed page interval has an invalid count")
    start, end, total = (int(part.replace(",", "")) for part in match.groups())
    if not 1 <= start <= end <= total < 2**53:
        raise ValueError("The observed page interval contradicts the collection count")
    return total


def table_progress(previous, coverage, observed, collected, expected, *, fresh=True):
    """Check cumulative progress even when an earlier denominator disappears.

    Count distinct batches only. Revisiting a stuck pager cannot satisfy
    another page and a new advertisement cannot shorten a prior inventory.
    """
    prior = previous.get("table_progress") or {}
    batches = prior.get("batches", 0) + int(fresh)
    pages = prior.get("pages") or coverage["pages"]
    full = expected is not None and collected >= expected
    gap = (coverage["conflict"]
           or coverage["end"] is not None and coverage["end"] != collected
           or coverage["earlier"] and collected <= observed
           or coverage["forward"] and full
           or coverage["pages"] is not None and coverage["pages"] != pages
           or (coverage["current"] or 0) > batches
           or pages is not None and (batches > pages or full and batches != pages))
    return {"batches": batches, "pages": pages}, gap


# A detected control is only evidence of paging. The existing action selector
# and controller decide whether any particular link/button may be followed.
# Discard the scan at the end of each evaluation. Never emit raw control text,
# link destinations, page queries or field values in this evidence.
TABLE_COVERAGE = r"""
 const coverageCache=new WeakMap();
 const tableCoverage=(table,scope,count,group=null)=>{
   const info={total:null,end:null,current:null,pages:null,paged:false,forward:false,control:false,earlier:false,conflict:false};
   // The directory reader collects every body. Structured mappings select
   // one group and cannot use a header, footer or one of several bodies to
   // substantiate a table-wide count, even when the sizes happen to match.
   if(group && table.tagName==='TABLE' && (table.tBodies.length!==1 || table.tBodies[0]!==group))
     return {...info,conflict:true};
   if(coverageCache.has(table))return coverageCache.get(table);
   const integer=value=>/^__INTEGER__$/.test(value) ? Number(value.replace(/,/g,'')) : NaN;
   const note=(key,n)=>{
     if(!Number.isSafeInteger(n) || n<(key==='total'?0:1) || info[key]!==null && info[key]!==n)info.conflict=true;
     else info[key]=n;
   };
   if(table.hasAttribute('aria-rowcount'))note('total',Number(/^\d+$/.exec(table.getAttribute('aria-rowcount'))?.[0]));
   const indexed=table.querySelectorAll('tbody tr[aria-rowindex],[role=row][aria-rowindex]:not(thead *)');
   if(indexed.length){
     // A partially materialized window can expose two records with indices
     // 6 and 7. A nearby "2 rows" cannot make that the whole inventory.
     if(indexed.length!==count || count>250)info.conflict=true;
     else{
       const positions=[...indexed].map(e=>Number(/^\d+$/.exec(e.getAttribute('aria-rowindex'))?.[0]));
       const first=positions[0],headers=table.tHead?.rows.length || 0;
       if(positions.some((n,i)=>!Number.isSafeInteger(n) || n<1 || n!==first+i))info.conflict=true;
       const start=first>headers ? first-headers : first;
       note('end',start+count-1);
       info.earlier=start>1;
     }
   }
   const pageIndex=url=>/(?:[?&#](?:page|p)=|\/page\/)(\d+)(?:[&#/?]|$)/i.exec(url)?.[1];
   const here=pageIndex(location.href);
   if(here)note('current',Number(here));
   if(/[?&#]offset=\d+/i.test(location.href)){
     info.paged=true;
     info.earlier ||=/[?&#]offset=0*[1-9]/i.test(location.href);
   }
   const status=text=>{
     const page=/^page\s+(\d+)\s*(?:of|\/)\s*(\d+)\.?$/i.exec(text);
     if(page){
       const number=Number(page[1]),last=Number(page[2]);
       note('current',number);
       note('pages',last);
       if(number>last)info.conflict=true;
       info.forward ||= number<last;
       return;
     }
     const current=/^page\s+(\d+)$/i.exec(text);
     if(current)note('current',Number(current[1]));
     const pages=/^(\d+)\s+pages?$/i.exec(text);
     if(pages)note('pages',Number(pages[1]));
     const range=/^__RANGE__$/i.exec(text);
     if(range){
       const [first,last,total]=range.slice(1).map(integer);
       note('total',total);
       note('end',last);
       if(!Number.isSafeInteger(first) || first<1 || last-first+1!==count || last>total)info.conflict=true;
       info.earlier ||= first>1;
       info.forward ||= last<total;
       return;
     }
     const named=/^(?:total:?\s+)?([\d,]+)\s+(?:matching\s+)?__UNITS__(?:\s+(?:found|available))?\.?$/i.exec(text);
     const aggregate=/^(?:total(?:\s+__UNITS__)?\s*:?|__UNITS__:)\s*([\d,]+)\.?$/i.exec(text);
     if(named || aggregate)note('total',integer((named || aggregate)[1]));
   };
   const report=value=>{
     const text=clean(value);
     if(text.length<=180 && /\d/.test(text))text.split(/\s*[|•;()]\s*/).forEach(status);
   };
   const numbered=[],clusters=new Map();
   const pager=e=>{
     const nav=e.closest('nav,[role=navigation]');
     const current=e.matches('[aria-current=page]');
     const label=clean(e.getAttribute('aria-label') || e.getAttribute('title')).slice(0,180);
     if(nav===e && /paginat|pages/i.test(label))info.paged=true;
     const names=[label,clean(e.innerText).slice(0,180)];
     for(const id of (e.getAttribute('aria-labelledby')||'').split(/\s+/).slice(0,4)){
       const node=id && e.getRootNode().getElementById(id);
       if(node && readable(node))names.push(clean(node.innerText).slice(0,180));
     }
     const page=names.map(s=>/^(?:page\s+)?(\d+)$/i.exec(s)?.[1]).find(Boolean);
     const disabled=e.matches(':disabled') || !!e.closest('[aria-disabled=true]');
     if(page && !nav){
       const cluster=clusters.get(e.parentElement)||new Map();
       cluster.set(Number(page),!current && !disabled);
       clusters.set(e.parentElement,cluster);
     }
     if(current){
       info.paged=true;
       if(page)note('current',Number(page));
       return;
     }
     if(!e.matches('a[href],button,[role=button],[role=link]'))return;
     const href=e.getAttribute('href')||'';
     const number=pageIndex(href) || (nav || names.some(s=>/^page\s+\d+$/i.test(s)) ? page : null);
     const next=e.matches('[rel~="next" i]') || names.some(s=>
       /^(?:(?:go to (?:the )?)?next|(?:load|show|view) more)(?: (?:pages?|__UNITS__))?[ →›»]*$/i.test(s));
     const prev=e.matches('[rel~="prev" i]') || names.some(s=>
       /^[ ←‹«]*(?:go to (?:the )?)?(?:previous|prev)(?: page)?$/i.test(s));
     const offset=/[?&#]offset=(\d+)/i.exec(href);
     if(!number && !offset && !next && !prev)return;
     info.paged=true;
     if(disabled)return;
     if(number)numbered.push(Number(number));
     info.control ||= next || !!offset && !prev;
     info.earlier ||= prev;
   };
   // Look at surrounding status text and footer controls, never data cells or the
   // contents of other tables. Stop conservatively on an oversized region.
   const region=scope.contains(table)?scope:document.body;
   const walker=document.createTreeWalker(region,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT,{acceptNode:e=>{
     if(e.nodeType===Node.TEXT_NODE)return e.parentElement.contains(table) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
     return e.matches('thead,tbody,script,style,template,textarea,select,input') ||
       e.matches('tr,[role=row]') && !e.closest('tfoot') ||
       e!==table && e.matches('table,[role=grid],[role=treegrid],[role=table]')
         ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
   }});
   let scanned=0;
   for(let e=walker.nextNode();e;e=walker.nextNode()){
     if(++scanned>1000){info.conflict=true;break;}
     if(e.nodeType===Node.TEXT_NODE){
       if(shown(e.parentElement) && !e.parentElement.closest('form,[contenteditable]'))report(e.data);
       continue;
     }
     if(!shown(e))continue;
     if(e.matches('nav,[role=navigation],[aria-current=page],a[href],button,[role=link],[role=button]'))pager(e);
     if(e===table || e.contains(table) || e.childElementCount>8 || e.closest('form,button,a[href]') ||
        e.closest('li,[role=listitem]') && !e.closest('nav,[role=navigation]') || !readable(e))continue;
     report(e.innerText);
   }
   for(const cluster of clusters.values()){
     if(!cluster.has(1) || !cluster.has(2))continue;
     info.paged=true;
     for(const [number,enabled] of cluster)if(enabled)numbered.push(number);
   }
   info.paged ||= info.current!==null || info.pages!==null || info.forward || info.earlier;
   info.earlier ||= info.current>1 || numbered.some(n=>n<info.current);
   info.control ||= numbered.some(n=>n>(info.current||1));
   info.forward ||= info.control;
   if(info.total!==null && (info.total<count || info.total===count && (info.earlier || info.forward)))info.conflict=true;
   coverageCache.set(table,info);
   return info;
 };
""".replace("__INTEGER__", _INTEGER.pattern).replace("__RANGE__", _RANGE.pattern).replace("__UNITS__", _UNITS)
