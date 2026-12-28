"""Read-only, source-bound inventory discovery. No page text selects a tool.

The browser supplies a bounded ordering of rendered text runs and structural
edges. Only the host constructs row identities, public links and bindings.
A candidate, a declared size, or a pagination hint never proves coverage.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit
import re
import unicodedata

from ...public_urls import credential_name, sensitive_url
from ..rendering import PAINTED_EVIDENCE
from ..report_contract import _SENSITIVE as PRIVATE_FIELD
from ..semantics import ORDINARY_LINK
from .logic import fingerprint

# Don't flatten whole regions with textContent or innerText. The former
# includes invisible words and the latter can expose an editor, transparent
# content or clipped terms. Preserve inline adjacency (e.g. split negation).
READ_INVENTORY = (
    r"""s => {
"""
    + PAINTED_EVIDENCE
    + r"""
 const ordinary=ORDINARY_LINK, reasons=new Set(), range=document.createRange();
 const stop=performance.now()+500;
 const omit='script,style,noscript,template,[hidden],head';
 const privateNode='form,button,input,textarea,select,dialog,[inert],[aria-hidden=true],'+
    '[contenteditable]:not([contenteditable=false]),[role=dialog],[role=alertdialog],'+
    '[role=button],[role=textbox],[role=combobox],[role=searchbox]';
 let remaining=160000, nodes=6000;
 const read=(e, depth)=>{
   if(depth>36){reasons.add('depth_limit'); return null}
   const style=getComputedStyle(e);
   if(e.matches(omit) || style.display==='none')return null;
   const role=e.getAttribute('role');
   const k=e.matches('a[href]')?'a':role==='heading'&&e.getAttribute('aria-level')==='1'?'h1':role||e.localName;
   const out={k:k.slice(0,48),c:[]};
   if(!/^(inline|contents)$/.test(style.display))out.block=true;
   if(e.matches('del,s,strike,[role=deletion]') || style.textDecorationLine.includes('line-through'))out.cut=true;
   if(e.matches(privateNode)||e.isContentEditable){
     if(e.getClientRects().length)out.cut=true;
     return out;
   }
   if(e.matches('[aria-busy=true],details:not([open]),iframe,canvas')||e.shadowRoot){
     reasons.add('unread_region'); out.cut=true; return out;
   }
   // CSS-generated text is missing from the source-run sequence. Its
   // absence may change polarity, so the sequence cannot support a verdict.
   if(['::before','::after'].some(p=>!['none','normal','""', "''"].includes(getComputedStyle(e,p).content)))
      out.cut=true;
   if(e.matches('a[href]')){
     const href=e.getAttribute('href').trim();
     if(href && !href.startsWith('#') && ordinary(e) && e.href.length<=2048 &&
       e.matches(':not([aria-disabled=true]):not([ping])') && /^https?:$/.test(e.protocol)){
       if(e.href.length<=remaining){out.href=e.href;remaining-=e.href.length}
       else {reasons.add('link_limit');out.cut=true}
     }
     out.paging=e.relList.contains('next')||e.relList.contains('prev');
   }
   if(e.matches('[aria-current=page]'))out.current=true;
   if(e.matches('[scope=row]'))out.subject=true;
   if(e.matches('[rowspan]:not([rowspan="1"]),[colspan]:not([colspan="1"]),'+
                '[aria-rowspan]:not([aria-rowspan="1"]),[aria-colspan]:not([aria-colspan="1"]),'+
                '[headers],[aria-colindex],[scope=rowgroup],[scope=colgroup]'))out.cut=true;
   for(const attr of ['aria-rowcount','aria-setsize']){
     if(e.hasAttribute(attr))out.size=e.getAttribute(attr).slice(0,16);
   }
   for(let n=e.firstChild;n;n=n.nextSibling){
     if(--nodes<0 || remaining<=0 || performance.now()>stop){
       reasons.add('scan_limit');out.cut=true;break;
     }
     if(n.nodeType===Node.ELEMENT_NODE){
       const child=read(n,depth+1);
       if(child)out.c.push(child);
     } else if(n.nodeType===Node.TEXT_NODE){
       const value=n.data.slice(0,remaining);
       remaining-=n.length;
       if(remaining<0){reasons.add('text_limit');out.cut=true;break}
       if(!value.trim()){out.c.push(' ');continue}
       if(!painted(e)){out.cut=true;continue}
       range.selectNodeContents(n);
       const b=range.getBoundingClientRect(), area=bounds(e);
       if(!b.width||!b.height||b.bottom+scrollY<=0||b.right+scrollX<=0||
          b.left<area[0]-1||b.top<area[1]-1||b.right>area[2]+1||b.bottom>area[3]+1||
          !['none',''].includes(style.textTransform)){
         out.cut=true;continue;
       }
       out.c.push(value.replace(/\s+/g,' '));
     }
   }
   return out;
 };
 if(s.document!==document||s.root!==document.documentElement||!document.body)return null;
 const tree=read(document.body,0);
 return {tree,reasons:[...reasons],url:location.href};
}""".replace("ORDINARY_LINK", ORDINARY_LINK)
)

HEAD = {"h1", "h2", "h3", "h4", "h5", "h6", "heading"}
TABLE = {"table", "grid", "treegrid"}
ROW = {"row", "tr"}
CELL = {"th", "td", "cell", "gridcell", "rowheader", "columnheader"}
ITEM = {"article", "li", "listitem"}
NAV = {"nav", "navigation"}
PAIR = {"dt", "dd", "term", "definition"}
SKIP = NAV | {"aside", "footer", "complementary", "contentinfo"}


@dataclass(slots=True, eq=False)
class Block:
    kind: str
    text: str
    children: list[Block]
    attrs: dict
    cut: bool = False
    leading_space: bool = False
    trailing_space: bool = False

    @classmethod
    def read(cls, tree):
        children, text = [], []
        for part in tree["c"]:
            if isinstance(part, str):
                text.append(part)
                if part.strip():
                    children.append(cls("#", part.strip(), [], {}))
            else:
                child = cls.read(part)
                if (
                    child.text
                    or child.cut
                    or child.children
                    or child.kind in CELL | ITEM | TABLE
                    or child.attrs.get("paging")
                    or child.attrs.get("current")
                ):
                    children.append(child)
                block = part.get("block") or child.kind == "br"
                text.extend(
                    (
                        " " if block or child.leading_space else "",
                        child.text,
                        " " if block or child.trailing_space else "",
                    )
                )
        raw = "".join(text)
        return cls(
            tree["k"],
            " ".join(raw.split()),
            children,
            tree,
            bool(tree.get("cut")) or tree["k"] in {"s", "strike", "del", "deletion"} or any(c.cut for c in children),
            raw.startswith(" "),
            raw.endswith(" "),
        )

    def walk(self, *, omit=()):
        if self.kind in omit:
            return
        yield self
        for child in self.children:
            yield from child.walk(omit=omit)

    def find(self, kinds):
        return [block for block in self.walk(omit=SKIP) if block.kind in kinds]


def _multiple(values):
    return len({v.casefold() for v in values}) != len(values)


_PRIVATE_PROSE = re.compile(
    r"\b(?:pass\s?(?:word|code|phrase|wd)|otp|credentials?|one\s?time\s?(?:code|password)|"
    r"(?:2fa|mfa|verification|security|login|recovery|authentication|sign\s?in|reset|"
    r"secret|access|auth|session|private|api|refresh|id|bearer)\s?(?:code|pin|phrase|id|token|key)|"
    r"(?:your|enter|personal)\s+pin|pin(?=\s*(?:is\b|of\b|code\b|[:=#]|\d))|"
    r"(?:billing\s+address|card\s+number)|bearer\s+\w+|(?:token|secret)\s+(?:is|was)\b)\b|"
    r"(?<!\d)\+?\d(?:[\s.()/\-]{0,3}\d){9,14}(?!\d)",
    re.I,
)


def private_prose(text):
    """Withhold possible secret assignments, including visually joined runs."""
    normal = unicodedata.normalize("NFKC", text)
    normal = "".join(c for c in normal if unicodedata.category(c) != "Cf")
    labels = re.sub(r"[_\s.\-‐‑‒–—]+", " ", normal)
    return bool(PRIVATE_FIELD.search(normal) or _PRIVATE_PROSE.search(normal) or _PRIVATE_PROSE.search(labels))


def _private_label(label):
    # Apply the report's existing privacy restriction only to explicit
    # field labels. This veto is independent of any classification decision.
    label = label.strip(":： ").replace("_", " ")
    return credential_name(label.replace(" ", "_")) or PRIVATE_FIELD.search(label)


def private_address(raw):
    """Apply the same field exclusions to values embedded in a read target."""
    if sensitive_url(raw):
        return True
    try:
        return any(
            _private_label(k) for k, _ in parse_qsl(urlsplit(raw).query, keep_blank_values=True, max_num_fields=128)
        )
    except (ValueError, UnicodeError):
        return True


def _withheld(block):
    """Screen labels before deciding whether a field is structured enough to extract."""
    for node in block.walk():
        # Boundaries are typographical as well as structural. Adjacent inline
        # fragments can be parts of a single key or a single sensitive value.
        if private_prose(node.text) or any(_private_label(label) for label in re.split(r"[:：=—]", node.text)[:-1]):
            return True
        for sibling in node.children[:-1]:
            if len(sibling.text) <= 160 and _private_label(sibling.text):
                return True
    return False


def _private_context(root):
    """An unattached label can govern a sibling heading, count or whole section.

    Decide whether structural isolation is possible before deriving any
    metadata. A self-contained, private row is screened separately.
    """
    for node in root.walk(omit=ITEM):
        if node.kind in {"caption"} and _withheld(node):
            return True
        # Do not reclassify an entire catalog by joining the private
        # contents of a self-contained article with its public siblings.
        if node.children and any(n.kind in ITEM for n in node.walk()):
            continue
        value = node.text
        if not value or len(value) > 160:
            continue
        parts = re.split(r"[:：=—]", value, maxsplit=1)
        if (len(parts) == 1 or not parts[1].strip()) and _private_label(parts[0]):
            return True
    return False


def _positions(node, start=0):
    """Bind text offsets by walking the same ordered fragments as Block.read."""
    yield node, start
    cursor = 0
    for child in node.children:
        if not child.text:
            continue
        position = node.text.index(child.text, cursor)
        yield from _positions(child, start + position)
        cursor = position + len(child.text)


def _pairs(block, offsets=None):
    # Pair only immediate, rendered siblings. Never shift a value over
    # an absent field or infer a label from invisible accessibility text.
    fields = []
    positions = dict(_positions(block)) if offsets is not None else {}
    for owner in block.walk(omit=SKIP):
        if len(owner.children) == 2:
            left, right = owner.children
            if left.kind in {"b", "strong", "span"} and (
                left.text.endswith((":", "：")) or right.text.startswith((":", "：")) or _private_label(left.text)
            ):
                key, value = left.text.rstrip(":： "), right.text.lstrip(":： ")
                if key and value:
                    fields.append((key, value))
                    if offsets is not None:
                        offsets[key] = positions[right] + len(right.text) - len(value)
        pending = None
        for child in owner.children:
            if child.kind in {"dd", "definition"}:
                if not pending or not child.text:
                    return None
                fields.append((pending, child.text))
                if offsets is not None:
                    offsets[pending] = positions[child]
                pending = None
            elif pending:
                return None
            elif child.kind in {"dt", "term"}:
                pending = child.text
        if pending:
            return None
    return fields


def _parallel_sections(owner, starts):
    """Keep each heading with its own adjacent prose, never the next subject."""
    for start, stop in zip(starts, [*starts[1:], len(owner.children)]):
        siblings = owner.children[start:stop]
        while siblings and siblings[-1].kind in SKIP:
            siblings.pop()
        quote = " ".join(c.text for c in siblings if c.text)
        # A whitespace join over arbitrary inline boundaries is not a quote.
        if quote and quote in owner.text:
            yield Block("section", quote, siblings, {}, any(c.cut for c in siblings)), "section"
        else:
            yield Block("section", "", [], {}, True), "section"


def _inventory_regions(block):
    """Prefer native boundaries. Infer sibling groups only from structure."""
    if block.kind in SKIP:
        return
    if block.kind in TABLE | ITEM:
        yield block, block.kind
        return
    children = block.children
    headings = [i for i, child in enumerate(children) if child.kind in HEAD - {"h1"}]
    if (
        headings
        and not block.find(TABLE | ITEM)
        and (len(headings) > 1 or headings[0] == 0 and block.kind not in {"main", "body"})
    ):
        yield from _parallel_sections(block, headings)
        return

    def shape(child):
        return child.kind, tuple(c.kind for c in child.children[:2])

    peers = Counter(shape(child) for child in children if len(child.children) >= 2)
    for child in children:
        if child.kind in SKIP | HEAD | PAIR | {"#", "dl", "header"}:
            continue
        if (
            peers[shape(child)] >= 2
            and len(child.children) >= 2
            and child.kind not in TABLE
            and not any(n is not child for n in child.find(TABLE | ITEM))
            and len(child.find(HEAD)) <= 1
            and child.children[0].kind not in {"#", "p", "paragraph", "blockquote", *PAIR}
            and child.children[0].text
            and child.children[0].text != child.text
        ):
            yield child, "repeated"
        else:
            yield from _inventory_regions(child)


def _outline(block):
    """Unwrap layout only when the source fragments retain their exact text.

    A section may group a heading and its list. It may not bind prose to
    an outer heading. A navigation region or quotation is never transparent.
    """
    for child in block.children:
        while (
            child.kind in {"div", "header"} and not child.cut
            and len(child.children) == 1 and child.children[0].text == child.text
        ):
            child = child.children[0]
        if (
            child.kind == "section" and len(child.children) == 2 and not child.cut
            and child.children[0].kind in HEAD
            and child.children[1].kind in {"ul", "ol", "list"}
            and child.text == " ".join(n.text for n in child.children)
        ):
            yield from child.children
        else:
            yield child


def _subordinate(block):
    """Read a single named article with subordinate lists of short noun phrases.

    A secondary title must be lower in the outline and label a complete
    list, never another action or a sibling subject. Preserve all text in
    the quote. The item paragraph is still the only local assertion.
    """
    from .assertions import restricted_header
    from .language import DETERMINER, UNIVERSAL, tokenize
    from .quantities import bounds

    children = list(_outline(block))
    if block.kind != "article" or block.cut or not 4 <= len(children) <= 10:
        return None
    title = children[0]
    if (
        title.kind not in HEAD - {"heading"} or not title.text
        or len(title.find({"a"})) != 1 or title.find({"a"}) != block.find({"a"})
        or title.find({"a"})[0].text != title.text
    ):
        return None
    notes = []
    prose = None
    i = 1
    while i < len(children):
        part = children[i]
        if part.kind in {"p", "paragraph"} and not prose and not part.cut and part.text:
            if any(w.kind != "#" for w in part.children):
                return None
            prose = part
            i += 1
            continue
        if (
            part.kind not in HEAD - {"heading"} or part.kind <= title.kind
            or i+1 >= len(children) or children[i+1].kind not in {"ul", "ol", "list"}
        ):
            return None
        points = children[i+1].children
        if not 2 <= len(points) <= 16 or any(p.kind not in {"li", "listitem"} for p in points):
            return None
        for item in [part, *points]:
            if not item.text or item.cut or any(c.kind != "#" for c in item.children):
                return None
            try:
                terms = tokenize(item.text)
                if (
                    not 1 <= len(terms) <= 6 or bounds(item.text)
                    or restricted_header(terms, allow_participles=True)
                    or any(not w.value.isalpha() or w.value in UNIVERSAL | DETERMINER for w in terms)
                    or _scope_warning(item.text, allow_directive=False)
                ):
                    return None
            except ValueError:
                return None
            notes.append(item.text)
        i += 2
    if (
        not notes or not prose or len(notes) > 32
        or block.text.count(prose.text) != 1 or not block.text.startswith(title.text+" ")
    ):
        return None
    return title, block.text, prose.text, [], notes


def _card(block, role):
    if (
        block.kind in {"li", "listitem"} and not block.cut
        and len(block.children) == 1 and block.children[0].kind == "article"
        and block.text == block.children[0].text
    ):
        return _card(block.children[0], "article")
    titles = block.find(HEAD)
    if len(titles) > 1:
        return _subordinate(block)
    if block.kind in ITEM and any(
        node is not block and node.kind in SKIP | {"article", "section", "blockquote", "q"}
        for node in block.walk()
    ):
        return None
    if not titles and block.children:
        first = block.children[0]
        if first.kind in {"a", "strong", "b"} or role == "repeated":
            titles = [first]
    if len(titles) != 1 or block.find(TABLE):
        return None
    if any(
        inner is not block and inner.children and inner.children[0].kind in {"a", "b", "strong"}
        for inner in block.find(ITEM)
    ):
        return None
    (title,) = titles
    parts = _pairs(block)
    if parts is None or not title.text:
        return None
    # A personal name can also start the body. Only the actual heading
    # node establishes its position. Middle headings are ambiguous.
    try:
        start = dict(_positions(block)).get(title)
    except ValueError:
        return None
    if start != 0:
        if (
            not start
            or block.kind not in ITEM
            or title.kind not in HEAD
            or parts
            or block.cut
            or len(block.find(ITEM)) != 1
            or block.text[start:] != title.text
            or not block.text[start - 1].isspace()
            or block.find({"a"}) != title.find({"a"})
        ):
            return None
        return title, block.text, block.text[:start].rstrip(), parts
    # Free prose remains separate from field labels and values. The quote
    # always retains the full span in original order, including counterclaims.
    quote = block.text
    if role == "profile":
        for node in reversed(block.children):
            if node.kind not in SKIP | {"a"}:
                break
            tail = node.text
            if tail:
                quote = quote.removesuffix(tail).rstrip()
    description = quote[len(title.text) :].strip()
    # Remove only a structurally trailing definition block. A field value can
    # equal the last word of an unrelated negation or correction.
    for node in reversed(block.children):
        if role == "profile" and node.kind in SKIP | {"a"}:
            continue
        if node.kind not in PAIR | {"dl"}:
            break
        description = description.removesuffix(node.text).rstrip()
    return title, quote, description, parts


def _prose_span(block, title, quote):
    """Permit one separable paragraph. Keep field adjacency out of optional ranking.

    The full ordered quote, including inline and leading fields, remains
    available to local evidence assessment. Offsets are sealed with the row.
    """
    parts = [n for n in block.children if n is not title and n.kind != "dl"]
    if len(parts) != 1 or title not in block.children:
        return None
    paragraph = parts[0]
    if (
        paragraph.kind not in {"p", "paragraph"}
        or not paragraph.text
        or paragraph.cut
        or any(n.kind != "#" for n in paragraph.children)
        or re.search(r"[:：=—]", paragraph.text)
    ):
        return None
    start = dict(_positions(block)).get(paragraph)
    if start is None or not quote.startswith(paragraph.text, start):
        return None
    return [start, start + len(paragraph.text)]


def _layout_cards(block):
    """An all-article layout may provide boundaries but no field semantics.

    Mixed grids, headers, spans, captions and unattached text cannot
    silently disappear just because some cells contain complete articles.
    """
    if block.kind != "table" or block.cut:
        return None
    articles = []
    for node in block.walk(omit={"article"}):
        if node.kind == "td":
            if (
                node.attrs.get("subject")
                or len(node.children) != 1
                or node.children[0].kind != "article"
                or len(node.find(ITEM)) != 1
                or node.text != node.children[0].text
            ):
                return None
            articles.append(node.children[0])
        elif node.kind not in {"table", "tr", "tbody"}:
            return None
    if not articles or articles != block.find(ITEM):
        return None
    return articles


def _table(block):
    rows = block.find(ROW)
    if not rows or len(block.find(TABLE)) != 1:
        yield None
        return
    if articles := _layout_cards(block):
        for article in articles:
            yield article, _card(article, "article")
        return
    # Never turn the concatenation of multiple records into a cell.
    if block.find(ITEM):
        yield None
        return
    header, *body = rows
    headings = [n.text for n in header.children if n.kind in {"th", "columnheader"}]
    if (
        header.cut
        or len(headings) != len(header.children)
        or len(headings) < 2
        or _multiple(headings)
        or not all(headings)
        or len(headings) > 24
        or not body
    ):
        yield None
        return
    for row in body:
        cells = row.children
        identifiers = [c for c in cells if c.attrs.get("subject") or c.kind == "rowheader"]
        if not identifiers:
            identifiers = [c for c in cells if c.kind == "th"] or cells[:1]
        if len(identifiers) != 1 or len(cells) != len(headings) or row.cut or any(c.kind not in CELL for c in cells):
            yield None
            continue
        (title,) = identifiers
        fields = [(label, cell.text) for label, cell in zip(headings, cells)]
        # Avoid inventing a sentence by joining cells across the row header.
        description = row.text.removeprefix(title.text).strip() if cells[0] is title else row.text
        yield row, (title, row.text, description, fields)


def _size_signals(content, regions):
    if not regions:
        return
    for block in content.walk(omit=SKIP):
        if size := block.attrs.get("size"):
            yield (int(size) - int(block.kind in TABLE) if re.fullmatch(r"[0-9]{1,9}", size) else -1), ""
    for title in content.find({"h1"}):
        if size := re.search(r"\((\d{1,9})\)\s*$", title.text):
            yield int(size[1]), title.text
    # A short isolated number next to a collection is only a coverage
    # hypothesis. Retain its exact context for independent validation.
    for block in content.children:
        if block.kind in SKIP | HEAD or block.cut:
            continue
        if block.kind not in {"p", "output", "status", "span", "small"}:
            continue
        if len(block.text) <= 128 and (
            summary := re.search(r"\b\d{1,9}\s*[-–—]\s*\d{1,9}\s*(?:of|/)\s*(\d{1,9})\b", block.text, re.I)
        ):
            yield int(summary[1]), block.text
        if len(block.text) <= 80 and len(block.text.split()) <= 5 and re.fullmatch(r"[\w\s:：()]+", block.text):
            numbers = re.findall(r"\d+", block.text)
            if len(numbers) == 1 and re.search(r"\b\d{1,9}\b", block.text):
                yield int(numbers[0]), block.text


def field_offsets(role, pairs, quote):
    """Walk actual cells in order. Never substitute the same value in another cell."""
    offsets = {}
    cursor = 0
    for label, value in pairs:
        if not value:
            continue
        if role != "row":
            key = quote.find(label, cursor)
            if key == -1:
                raise ValueError("Missing field label in the observed span")
            cursor = key + len(label)
        start = quote.find(value, cursor)
        if start == -1 or quote[cursor:start].strip(" ：:"):
            raise ValueError("Ambiguous cell association")
        cursor = start + len(value)
        offsets[label] = start
    return offsets


def same_read(previous, current):
    """Recheck the entire current page. The index separately validates prior-page leads."""

    def stable(data):
        read = data["inventory"]
        if not verify_render(read, data["url"]):
            raise ValueError("Malformed adaptive inspection")
        rows = [{k: v for k, v in row.items() if k != "binding"} for row in read["rows"]]
        fields = {k: v for k, v in read.items() if k not in {"generation", "render", "rows"}}
        return data["url"], data["http_status"], data.get("tab_id"), fields, rows

    return stable(previous) == stable(current)


def _seal(read, source):
    read["render"] = fingerprint([source, read])
    for index, row in enumerate(read["rows"]):
        row["binding"] = fingerprint([read["render"], index, row])
    return read


def verify_render(read, source):
    """Rebuild the exact public projection without trusting a row's digest.

    Use the source from the original stored observation. Content addressing
    detects inconsistent evidence. A digest supplied by a web page, a model
    or a caller replacing the entire observation cannot authenticate itself.
    """
    if not isinstance(read, dict) or private_address(source):
        return False
    try:
        if (
            read["version"] != 1
            or type(read["generation"]) is not int
            or read["generation"] < 1
            or not isinstance(read["rows"], list)
            or len(read["rows"]) > 250
        ):
            return False
        rows = []
        for row in read["rows"]:
            if not isinstance(row, dict):
                return False
            rows.append({k: v for k, v in row.items() if k != "binding"})
        content = {k: v for k, v in read.items() if k != "render"}
        content["rows"] = rows
        return _seal(content, source) == read
    except (KeyError, TypeError, ValueError, RecursionError):
        return False


def _scope_warning(text, *, allow_directive, structural=False):
    """A free-standing negative imperative offers no descriptive fact.

    Keep every qualifier in its complement, as well as restrictions in
    headings and ordinary subject-predicate negations. No directive enters
    a planner, destination policy, attribute or proof.
    """
    from .language import NEGATIVE, CONDITIONAL, tokenize

    from .assertions import _scope, contested

    tokens = tokenize(text)
    scope = _scope(tokens)
    if structural and contested(tokens):
        return True
    if structural and scope in {"historical", "future"}:
        # A temporal modifier of the pagination link alone is not
        # a temporal qualification on all the neighboring assertions.
        scope = None
    if scope and (not allow_directive or scope in {"historical", "future", "conditional", "modal"}):
        return True
    words = [w.value for w in tokens]
    # Unbound indicative assertions can qualify an entire list. Do not
    # project the assertion onto any one entity. Keep coverage unresolved.
    if allow_directive and set(words) & {"is", "are", "am", "was", "were"}:
        return True
    for i, word in enumerate(words):
        if word in CONDITIONAL | {"none", "only", "false", "hypothetical", "expired", "retracted"}:
            return True
        if word not in NEGATIVE and not word.endswith("n't"):
            continue
        start = i - int(word == "not")
        if (
            allow_directive
            and start >= 0
            and (not start or words[start - 1] in {".", "!", "?"})
            and words[start : i + 1] in (["do", "not"], ["don't"])
            and i + 1 < len(words)
            and words[i + 1].isalpha()
        ):
            continue
        return True
    return False


def _context(content, regions, read, safe, reasons):
    """Retain nearby instructions and limitations without attaching them as claims."""

    covered = set()
    for group, kind in regions:
        # A caption can disavow all cells. Trailing links and page furniture
        # can challenge a profile even though neither is a positive source.
        if kind in TABLE:
            covered.update(n for row in group.find(ROW) for n in row.walk())
        elif kind == "profile":
            for c in reversed(group.children):
                if c.kind not in SKIP | {"a"}:
                    break
            else:
                continue
            covered.update(n for b in group.children[: group.children.index(c) + 1] for n in b.walk())
        else:
            covered.update(group.walk())
    surrounding = []
    if content in covered:
        return surrounding
    # A label and value may live in separate DOM leaves. Screen their
    # common context first, before any leaf can reach the observation log.
    if _withheld(content) or safe(content.text) != content.text:
        reasons.add("withheld_context")
        return []
    # A short link with an explicit ordering relation and a current
    # sibling is structural. It cannot lend its tense to an adjacent row.
    # Keep all warnings and denials, including one-word disavowals.
    for parent in content.walk():
        grouped = any(c.attrs.get("current") for c in parent.children)
        for link in parent.children:
            if (
                link.kind != "a"
                or not link.attrs.get("paging")
                or link.cut
                or not link.attrs.get("href")
                or len(link.text.split()) > 1 + int(grouped)
                or len(link.text) > 80
            ):
                continue
            if _scope_warning(link.text, allow_directive=True, structural=True):
                reasons.add("unresolved_context")
            covered.update(link.walk())
    # A navigation region and siblings outside the principal landmark can
    # qualify an entire collection. They can veto, never supply row facts.
    for node in content.walk():
        if node in covered or node.children or not node.text or node.text in (read["heading"], read.get("total_quote")):
            continue
        if len(surrounding) >= 24 or sum(map(len, surrounding)) + len(node.text) > 2400:
            reasons.add("clipped_context")
            break
        if _withheld(node) or safe(node.text) != node.text:
            reasons.add("withheld_context")
            return []
        surrounding.append(node.text)
    return surrounding


def _check_context(read, reasons):
    # The title can corroborate a repeated name only after the row
    # itself passes structural, attachment and privacy validation.
    from .profile_scope import echo

    try:
        context = " ".join(read["context"])
        if _scope_warning(read["heading"], allow_directive=False) or (
            _scope_warning(context, allow_directive=True) and not echo(context, read)
        ):
            reasons.add("unresolved_context")
    except ValueError:
        reasons.add("clipped_context")


def inventory(snapshot, *, source, generation, limit, safe, blocked=False, incomplete=False):
    """Return public rows only. Never turn redacted text into a citation or URL."""
    reasons = set()
    result = {
        "version": 1,
        "generation": generation,
        "rows": [],
        "pages": [],
        "total": None,
        "heading": "",
        "expanded": 0,
        "context": [],
        "truncated": True,
        "uncertain": [],
    }
    if blocked or not snapshot or source != snapshot["url"] or private_address(source) or safe(source) != source:
        result["uncertain"] = ["modal" if blocked else "unavailable_source"]
        return _seal(result, source)
    reasons.update(snapshot["reasons"])
    if incomplete:
        reasons.add("incomplete_scope")
    if not snapshot["tree"]:
        result["uncertain"] = ["missing_document"]
        return _seal(result, source)
    root = Block.read(snapshot["tree"])
    if _private_context(root):
        result["uncertain"] = ["withheld_context"]
        return _seal(result, source)
    mains = root.find({"main"})
    if len(mains) > 1:
        result["uncertain"] = ["ambiguous_region"]
        return _seal(result, source)
    content = mains[0] if mains else root
    regions = list(_inventory_regions(content))
    if content is not root:
        inside = set(content.walk())
        if any(b not in inside and b.kind in ITEM | TABLE for b in root.walk(omit=NAV)):
            reasons.add("unscoped_collection")
    seen = {n for block, _ in regions for n in block.walk()}
    if regions and any(
        node not in seen
        and (
            node.kind in ITEM | TABLE
            or (
                len(node.children) > 1
                and node.children[0].kind in {"strong", "b", "a"}
                and any(c.attrs.get("block") for c in node.children[1:])
            )
        )
        for node in content.walk(omit=NAV)
    ):
        reasons.add("unbound_record")
    titles = content.find(HEAD)
    if titles and titles[0].kind == "h1" and not titles[0].cut:
        title = titles[0].text
        if len(title) <= 240 and safe(title) == title and not _withheld(titles[0]) and not _private_label(title):
            result["heading"] = title
    sizes = list(_size_signals(content, regions))
    if len({size for size, _ in sizes}) > 1 or any(size < 0 for size, _ in sizes):
        reasons.add("ambiguous_size")
    elif any(safe(quote) != quote or _private_label(re.sub(r"\d+", "", quote)) for _, quote in sizes):
        reasons.add("withheld_size")
    elif sizes:
        result["total"], result["total_quote"] = sizes[-1]

    def public_links(nodes):
        links = []
        for node in nodes:
            url = node.attrs.get("href")
            if not url or node.cut or private_address(url) or safe(url) != url:
                reasons.add("unavailable_link")
            elif url not in links:
                links.append(url)
        if len(links) > 24:
            reasons.add("link_limit")
        return links[:24]

    paging = [n for n in root.walk() if n.attrs.get("paging")]
    for nav in root.walk():
        if nav.kind not in NAV and not any(n.attrs.get("current") for n in nav.children):
            continue
        current = any(n.attrs.get("current") for n in nav.walk())
        members = list(nav.walk()) if nav.kind in NAV else nav.children
        links = [n for n in members if n.kind == "a" and re.fullmatch(r"\d{1,6}", n.text)]
        number = any(n.kind not in {"a", "#"} and re.fullmatch(r"\d{1,6}", n.text) for n in members)
        labels = " ".join(n.text for n in nav.walk() if n.kind == "#")
        sequence = re.search(r"\b(\d{1,6})\s*(?:of|/)\s*(\d{1,6})\b", labels, re.I)
        if current or len(links) > 1 or (links and number):
            paging.extend(n for n in links if not n.attrs.get("current"))
        if sequence and int(sequence[2]) > 1:
            result.setdefault("positions", []).append([int(sequence[1]), int(sequence[2])])
        if (current or sequence) and (nav.cut or not paging):
            reasons.add("unresolved_navigation")
        # A lone navigation edge following the records can signal an
        # unobserved continuation. Wording does not authorize a read.
        if nav.kind in NAV and not current and not paging and sum(n.kind == "a" for n in members) == 1:
            if nav in content.children and any(b in seen for b in content.children[: content.children.index(nav)]):
                reasons.add("unresolved_navigation")
    result["pages"] = public_links(paging)

    if not regions and len(titles) == 1:
        regions = [(content, "profile")]
    elif (
        len(regions) == 1
        and regions[0][0].kind == "article"
        and len(titles) == 1
        and titles[0].kind == "h1"
        and not sizes
        and not paging
    ):
        # A single authored document can put its only subject heading just
        # outside its article. It has no evidence of a collection by itself.
        article = regions[0][0]
        regions = [(article if article.find(HEAD) else content, "profile")]
    result["context"] = _context(root, regions, result, safe, reasons)
    if content.cut:
        reasons.add("incomplete_context")
    rows = result["rows"]
    for region, role in regions:
        candidates = _table(region) if role in TABLE else [(region, _card(region, role))]
        for candidate in candidates:
            if len(rows) >= limit:
                reasons.add("row_limit")
                break
            if not candidate or not candidate[1]:
                reasons.add("ambiguous_record")
                continue
            block, (title, quote, text, pairs, *notes) = candidate
            name = title.text
            if not name or len(name) > 240 or title.cut or name not in quote:
                reasons.add("unbound_subject")
                continue
            if len(pairs) > 24 or _multiple([key for key, _ in pairs]):
                reasons.add("ambiguous_fields")
                continue
            if (
                _withheld(block)
                or any(_private_label(key) or safe(key) != key or safe(value) != value for key, value in pairs)
                or safe(quote) != quote
                or safe(text) != text
                or safe(name) != name
            ):
                reasons.add("withheld_record")
                continue
            # Expand from the coherent, already-screened read. Never collect
            # another page to compensate for a clipping or visibility error.
            cut = block.cut or any(len(k) > 160 or len(v) > 1024 for k, v in pairs)
            if len(quote) > 4096:
                if not cut and len(quote) <= 12000 and result["expanded"] < 4:
                    result["expanded"] += 1
                else:
                    cut = True
            if cut:
                reasons.add("clipped_record")
            anchors = title.find({"a"})
            if not anchors:
                # Separate direct links are leads. Nested references inside
                # other claims have no structural link to the row subject.
                anchors = [n for n in block.children if n.kind == "a"]
            links = [] if role == "profile" or cut else public_links(anchors)
            if role in TABLE:
                kind = "article" if block.kind == "article" else "row"
            else:
                kind = block.kind if role == "repeated" and block.kind in ITEM else role
            row = {
                "name": name,
                "quote": name if cut else quote,
                "text": "" if cut else text,
                "fields": {} if cut else dict(pairs),
                "links": links,
                "truncated": cut,
                "role": kind,
            }
            if notes and not cut:
                row["notes"] = notes[0]
                # An intact article boundary can isolate an unresolved
                # attachment. Keep that item and the source text. It may
                # neither authorize a read nor certify a requirement.
                from .annotations import nominal_note
                from .language import tokenize

                if not all(nominal_note(tokenize(note), incidental=True) for note in notes[0]):
                    if links:
                        row["unresolved_links"] = links
                    row["links"] = []
            if title.kind in HEAD and kind not in {"row", "profile"} and not cut:
                row["named_heading"] = True
            try:
                if not cut and text and kind != "row" and quote == text + " " + name and dict(_positions(block))[title]:
                    row["title_last"] = True
                if not cut and role not in TABLE and (span := _prose_span(block, title, quote)):
                    row["prose_span"] = span
                if row["role"] == "row" or not row["fields"]:
                    row["offsets"] = field_offsets(row["role"], row["fields"].items(), row["quote"])
                else:
                    row["offsets"] = {}
                    _pairs(block, row["offsets"])
                    if any(quote[i : i + len(row["fields"][k])] != row["fields"][k] for k, i in row["offsets"].items()):
                        raise ValueError("Definition is outside the retained quote")
            except ValueError:
                reasons.add("ambiguous_cell")
                continue
            rows.append(row)
        if "row_limit" in reasons:
            break
    if not rows:
        reasons.add("no_bound_subject")
    names = Counter(row["name"].casefold() for row in rows)
    for row in rows:
        if names[row["name"].casefold()] > 1:
            reasons.add("ambiguous_subject")
            row["truncated"] = True
    if result["total"] is not None and (
        result["total"] < len(rows) or result["total"] > len(rows) and not result["pages"]
    ):
        reasons.add("incomplete_count")
    _check_context(result, reasons)
    result.update(truncated=bool(reasons), uncertain=sorted(reasons))
    return _seal(result, source)
