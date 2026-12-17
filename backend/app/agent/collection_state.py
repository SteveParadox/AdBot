"""Shared, read-only guards for observed collections."""
import re
from urllib.parse import parse_qsl, unquote, urlsplit


_CREDENTIAL = re.compile(
    r"(?:^|[-_.])(?:api[-_]?key|(?:access|refresh|auth|id)?[-_]?token|pass(?:word|wd)|secret|"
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


def filtered_url(url):
    """An unrecognized selector cannot certify an unfiltered inventory."""
    page = urlsplit(url)
    fragment = page.fragment.split("?", 1)[-1]
    fields = parse_qsl(page.query)
    if "=" in fragment:
        fields.extend(parse_qsl(fragment))
    return any(name.casefold() not in {"page", "p", "offset", "cursor"} for name, _ in fields)


# Form values are live properties. Reading attributes (or select.innerText,
# which contains *every* option) cannot establish the active result set.
# Never include entered values in evidence or the observation cache key.
COLLECTION_STATE = r"""
 // Microdata and link relations are token lists. A wrapper or an extra
 // itemprop must not silently demote a tag into ordinary descriptive prose.
 const categorySelector='[itemprop~="category" i],[data-category-label],.category';
 const topicSelector='a[href],[rel~="tag" i],[itemprop~="keywords" i],[data-tag-label]';
 const titleSelector='h2,h3,h4,[role=heading],[itemprop~="name" i],th[scope=row],td:first-child';
 const topicLink=e=>e.matches('[rel~="tag" i],[itemprop~="keywords" i],[data-tag-label]') ||
   /\/(?:tags?|topics?|categor(?:y|ies))\/[^/]+\/?$/i.test(e.pathname || '');
 const shown = e => !e.closest('[hidden],[inert],[aria-hidden=true],dialog,[role=dialog]') &&
   e.getClientRects().length && e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true});
 const readable = e => {
   const privateRegion = 'form,input,select,textarea,[contenteditable]:not([contenteditable=false])';
   if (!shown(e) || e.closest(privateRegion) || e.querySelector(privateRegion)) return false;
   // innerText may contain rendered but aria-hidden, inert or transparent text.
   // Do not send such text to a classifier or emit it as public evidence.
   const descendants=e.querySelectorAll('*');
   if (descendants.length>256) return false;
   for (const n of descendants) {
     if (n.getClientRects().length && n.innerText?.trim() && !shown(n)) return false;
   }
   return true;
 };
 const collectionFiltered = scope => {
   const controls = document.querySelectorAll('select,input,[role=searchbox],[aria-checked=true],'+
     '[aria-pressed=true],[role=option][aria-selected=true],[role=tab][aria-selected=true]');
   if (controls.length>1000) return true;
   const label = e=>e ? [
     e.getAttribute('aria-label'),e.name,e.id,e.placeholder,
     ...(e.getAttribute('aria-labelledby')||'').split(/\s+/).slice(0,8).map(id=>document.getElementById(id)?.innerText),
     ...[...(e.labels||[])].map(l=>l.innerText),
     e.querySelector(':scope > legend')?.innerText
   ].join(' ').replace(/[_-]+/g,' ') : '';
   const facet = /\b(?:filters?|facets?|tags?|categor(?:y|ies)|topics?|price|pricing|search|query)\b/i;
   const neutral = (value,context) => {
     const match = /^(?:all|any)(?:\s+(.+))?$/i.exec(clean(value));
     const unit = s=>s.toLowerCase().replace(/ies$/,'y').replace(/s$/,'');
     return !!match && (!match[1] || clean(context).split(' ').map(unit).includes(unit(match[1])));
   };
   for (const e of controls) {
     const collapsed=e.closest('details:not([open])');
     if ((!shown(e) && !collapsed) || e.matches('input[type=password],input[type=hidden]')) continue;
     const group=e.closest('fieldset,[role=group],[role=radiogroup],[role=listbox],[role=tablist],details,section,aside,form');
     const context=label(e)+' '+label(group);
     const search = e.matches('input[type=search],[role=searchbox],input[name=q]');
     // Detect the shape of a facet even when the group name is unfamiliar.
     // An unrelated standalone opt-in or a sort order isn't a narrowed set.
     const siblings=e.matches('[role=tab],[role=option],[aria-pressed]') ? e.parentElement?.children : [];
     const allChoice = val => /^(?:all|any)(?:\s|$)/i.test(clean(val));
     const alternatives = [...(siblings||[])].some(node=>allChoice(node.innerText)) ||
       (e.matches('select') && [...e.options].some(o=>allChoice(o.label)));
     const groupedChoice = !!group?.matches('fieldset,[role=group],[role=radiogroup],[role=listbox],[role=tablist],details') &&
       e.matches('input[type=radio],input[type=checkbox],[aria-checked],[aria-selected]');
     const relevant = alternatives || groupedChoice || facet.test(context) || !!e.closest('[role=search]') ||
       (search && !e.closest('nav,header,footer'));
     if (!scope.contains(e) && !relevant) continue;
     if (e.matches('select')) {
       if (!relevant && ![...e.options].some(o=>neutral(o.label,context))) continue;
       if ([...e.selectedOptions].some(o=>!neutral(o.label,context) && !allChoice(o.label) &&
          !(o.value==='' && /^(?:select|choose)\b/i.test(clean(o.label))))) return true;
     } else if (e.matches('input[type=checkbox],input[type=radio],[aria-checked=true],[aria-pressed=true],[aria-selected=true]')) {
       if (!relevant || (e.matches('input') && !e.checked)) continue;
       const choice=clean(e.innerText) || clean(e.labels?.[0]?.innerText) || e.getAttribute('aria-label') || e.value;
       if (!neutral(choice,context) && !(alternatives && allChoice(choice))) return true;
     } else if ((relevant || search) && clean(e.value ?? e.innerText)) return true;
   }
   return false;
 };
"""
