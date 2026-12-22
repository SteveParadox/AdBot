"""Bounded extraction-first helpers for authorized read-side tasks.

Ranking and structural mapping produce candidates, never evidence of semantic
membership or coverage. The existing capture, classifier and verifier remain
authoritative. No site-specific selectors, paths or product names.
"""
import re
from urllib.parse import unquote, urlsplit

from ..document_status import usable_document
from .contracts import Decision
from .outcomes import normalized as normalized_identity
from .routing import words, semantic_terms
from .research import destination_key
from .progress import canonical_url
from .structure import RecordCapture, group_signature, map_group, rejected_group

_GENERIC = set("a an the list show find collect identify give provide please of for to and or all every best top ai software tool tools product products option options".split())
_CATALOG = {"catalog", "catalogue", "directory", "marketplace", "listings", "categories", "browse", "library", "inventory"}
_EDITORIAL = {"article", "articles", "guide", "guides", "blog", "rankings", "tutorial", "pages", "publish", "publishing"}
_IDENTITY = {"record heading", "name", "title", "product", "tool", "item", "company", "provider", "service"}
_DESCRIPTION = {"description", "purpose", "function", "category", "summary", "features", "details", "use case"}
_ALIASES = {"buying": "buy", "buyers": "buy", "buyer": "buy", "shopping": "buy", "purchase": "buy",
            "purchasing": "buy", "comparison": "compare", "comparisons": "compare",
            "comparing": "compare", "compares": "compare", "utilities": "utility"}


def concepts(value):
    return {_ALIASES.get(word, word) for word in semantic_terms(value)} - _GENERIC


def relevance(objective, value):
    return len(concepts(objective) & concepts(value))


def source_score(objective, element):
    name = element.get("name") or ""
    label = set(words(name))
    href = element.get("href") or ""
    try:
        path = set(words(urlsplit(href).path))
    except ValueError:
        return -100
    context = element.get("context")
    labels = ("heading", "row_header", "legend", "item_label", "column_header")
    context = " ".join(str(context.get(key, "")) for key in labels) if isinstance(context, dict) else ""
    topical = relevance(objective, name)
    score = 5 * topical + 2 * relevance(objective, context) + relevance(objective, href)
    score += 8 * bool((label | path) & _CATALOG)
    score += 2 * bool(label & {"tools", "products", "services"})
    score -= 4 * bool(label & _EDITORIAL)
    return score


def source_eligible(objective, element, *, catalog_only=False):
    name = element.get("name") or ""
    path = urlsplit(element.get("href") or "").path
    label = set(words(name))
    path_words = set(words(path))
    family = {"tool", "tools", "product", "products", "software", "app", "apps",
              "application", "applications", "service", "services"}
    generic_catalog = bool((label | path_words) & _CATALOG)
    if catalog_only and (not generic_catalog or label & _EDITORIAL):
        return False
    if relevance(objective, name) or relevance(objective, path):
        return True
    # A broad product inventory is useful for narrower product queries, but
    # unrelated libraries are not automatically relevant just because of type.
    broad_words = family | _CATALOG | {"all", "view", "see", "explore", "open", "our", "the", "by", "use", "case", "cases", "ai", "of", "and"}
    return (generic_catalog and bool(set(words(objective)) & family) and bool(label & family)
            and not (label - broad_words))


def observed_links(observation, objective, policy, *, excluded=(), catalog_only=False, pagination=False):
    if any(dialog.get("visible") for dialog in observation.get("dialogs", [])):
        return []
    excluded = {canonical_url(url) for url in excluded} | {canonical_url(observation["url"])}
    candidates = {}
    for element in observation.get("elements", []):
        href = element.get("href")
        if (not href or not element.get("actionable") or element.get("visible") is False or element.get("disabled")
                or element.get("blocked_by_modal") or element.get("form")
                or element.get("role") != "link"):
            continue
        try:
            parsed = urlsplit(href)
            # Do not normalize an in-page fragment into a full navigation.
            if parsed.fragment:
                continue
            href = policy.check(href)
        except ValueError:
            continue
        if urlsplit(href).scheme not in {"http", "https"} or canonical_url(href) in excluded:
            continue
        forward = False
        if pagination and not catalog_only:
            from .directory import pagination_element

            forward = pagination_element(element)
        if not forward and not source_eligible(objective, {**element, "href": href}, catalog_only=catalog_only):
            continue
        score = max(5 if forward else 0, source_score(objective, {**element, "href": href}))
        if score > 0 and score > candidates.get(destination_key(href), (0, ""))[0]:
            candidates[destination_key(href)] = (score, href)
    return sorted(candidates.values(), key=lambda item: (-item[0], item[1]))


def navigation_candidate(observation, objective, policy, *, excluded=(), minimum=5, catalog_only=False):
    ranked = observed_links(observation, objective, policy, excluded=excluded, catalog_only=catalog_only)
    if not ranked or ranked[0][0] < minimum:
        return None
    return Decision(decision="NAVIGATE", url=ranked[0][1],
                    observation="A relevant unvisited link is available",
                    reason="Explore an observed authorized source likely to contain new information",
                    confidence=0.75, expected_result="New candidate records or source evidence")


def title_navigation_candidate(observation, objective, policy, excluded):
    required = concepts(objective)
    matching = [element for element in observation.get("elements", [])
                if required <= concepts(element.get("name") or "")]
    return navigation_candidate({**observation, "elements": matching}, objective, policy, excluded=excluded)


def source_names(destination):
    """Keep distinguishing qualifiers, including numbers, in their original order."""
    tokens = re.findall(r"[^\W_]+", destination)
    if tokens and tokens[0].casefold() in {"the", "a", "an"}:
        tokens = tokens[1:]
    full = [token.casefold() for token in tokens]
    # A link can end at a proper name even when the request also describes
    # the page. Numbers and other qualifiers must remain in the name.
    end = next((i for i, token in enumerate(tokens) if not token[0].isupper()), len(tokens))
    if end >= 2 and len(tokens) - end <= 2 and all(t.isalpha() and t.islower() for t in tokens[end:]):
        return full, full[:end]
    return full, full


def source_suffix(full, part):
    if not part:
        return False
    if len(part) == 2 and re.search(r"\d", full[-1]):
        # A bare identifier may be explicitly marked as an edition. Other
        # qualifiers, including publication status, remain distinguishing.
        part = [token for token in part if token not in {"edition", "version", "revision"}]
    return bool(part) and full[-len(part):] == part


def source_identity(destination, label, url):
    """Require one complete identity. A shorter suffix can only corroborate."""
    full, short = source_names(destination)
    if not full:
        return "conflict"
    name = source_names(label)[0]
    leaf = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    path = source_names(re.sub(r"\.html?$", "", leaf, flags=re.I))[0]
    if any(value == full and source_suffix(full, other)
           for value, other in ((name, path), (path, name))):
        return "full"
    # A bare edition or version can disagree with the full name without
    # sharing a single token. Keep this check symmetric across both surfaces.
    if any(re.search(r"\d", word) for word in full) and any(
        re.search(r"\d", word) and word not in full for word in (*name, *path)
    ):
        return "conflict"
    if any(set(part).intersection(short) and part not in (short, full) for part in (name, path)):
        return "conflict"
    if full in (name, path):
        return "full"
    return "short" if short in (name, path) else "unknown"


def requested_link(observation, destination, policy, excluded):
    """Navigate only a distinct, observed destination matching the requested source."""
    if not usable_document(observation.get("http_status")) or any(
        dialog.get("visible") for dialog in observation.get("dialogs", [])
    ):
        return None
    _, wanted = source_names(destination)
    if not wanted or not concepts(destination):
        return None
    skip = {canonical_url(url) for url in excluded} | {canonical_url(observation["url"])}
    choices = set()
    competing = set()
    for element in observation.get("elements", []):
        # Ambiguity vetoes a click. It does not obscure a literal hyperlink
        # shared by multiple visible labels. No control is activated here.
        if (not element.get("ordinary_link") or not element.get("href") or element.get("role") != "link"
                or not (element.get("actionable") or element.get("ambiguous"))
                or not element.get("visible") or element.get("disabled") or element.get("frame")
                or element.get("form") or element.get("blocked_by_modal") or element.get("sensitive")):
            continue
        try:
            if urlsplit(element["href"]).fragment:
                continue
            url = policy.check(element["href"])
        except ValueError:
            continue
        if canonical_url(url) in skip:
            continue
        # A generic link name may leave the identity to the path. Never
        # assemble a name from two different partial matches or ignore a
        # conflicting name, direction or version on either surface.
        label = element.get("name") or ""
        match = source_identity(destination, label, url)
        # An extended name can make a shorter name ambiguous, but is not
        # itself permission to choose that variant.
        if match not in {"short", "full"}:
            if any(f" {' '.join(wanted)} " in f" {' '.join(words(text))} "
                   for text in (label, unquote(urlsplit(url).path))):
                competing.add(url)
            continue
        choices.add(url)
    if len(choices) != 1 or competing - choices:
        return None
    return Decision(decision="NAVIGATE", url=choices.pop(), observation="Observed a matching link destination",
                    reason="Inspect the requested source before answering", confidence=0.9,
                    expected_result="Source evidence for the question")


def _field_label(segment):
    return " ".join(words(segment.get("label", "")))


def automatic_capture(observation, groups, objective, *, rejected=(), max_rows=48, diagnostics=None, criteria=()):
    """Map explicit, coherent repeated identities, not arbitrary page headings.

    Validate against full observed rows, not their clipped summaries. Semantic
    classification still decides whether each individual candidate qualifies.
    """
    if not usable_document(observation.get("http_status")) or any(
        dialog.get("visible") for dialog in observation.get("dialogs", [])
    ):
        return None
    from .deliverables import additional_columns, requested_outputs

    required = requested_outputs(objective, criteria).fields
    offered = {group["id"] for group in observation.get("record_groups", [])}
    choices = []
    diagnostics = diagnostics if diagnostics is not None else {}
    diagnostics.update(record_groups=len(offered), candidate_rows=0, mapping_rejections={})
    def reject(reason):
        counts = diagnostics["mapping_rejections"]
        counts[reason] = counts.get(reason, 0) + 1
    for group in groups.values():
        if group["id"] not in offered:
            continue
        if group.get("kind") not in {"repeated", "row", "semantic"} or rejected_group(observation["url"], group, rejected):
            reject("unsupported_or_rejected_group")
            continue
        rows = group.get("records", [])
        diagnostics["candidate_rows"] += len(rows)
        if not 2 <= len(rows) <= max_rows:
            reject("row_count_outside_automatic_budget")
            continue
        example = rows[0].get("segments", [])[:12]
        identities = [index for index, segment in enumerate(example, 1)
                      if _field_label(segment) in _IDENTITY and not segment.get("truncated")]
        if not identities and len(example) >= 2 and not _field_label(example[0]) and 0 < len(example[0].get("value", "")) <= 160:
            if all(row.get("segments") and not _field_label(row["segments"][0]) for row in rows):
                identities = [1]
        if len(identities) != 1:
            reject("ambiguous_identity")
            continue
        identity = identities[0]
        descriptions = []
        for index, segment in enumerate(example, 1):
            value = segment.get("value", "")
            if index == identity or segment.get("truncated") or len(value) < 25:
                continue
            if value == example[identity - 1].get("value"):
                continue
            label = _field_label(segment)
            descriptions.append((int(label in _DESCRIPTION), len(value), index))
        if not descriptions:
            reject("missing_description")
        matched_mapping = False
        extras = additional_columns(example, required, ("Name", "Description")) if required else []
        for _, _, position in sorted(descriptions, reverse=True):
            if any(field["position"] == position for field in extras):
                continue
            capture = RecordCapture(group=group["id"], identity=identity, fields=[
                {"name": "Name", "position": identity}, {"name": "Description", "position": position},
                *extras,
            ], restrict_to_objective=True)
            try:
                # Automatic mapping must not silently skip ambiguous rows.
                strict = map_group(group, capture)
                mapped = map_group(group, capture, preserve_context=True)
            except ValueError:
                continue
            # The contextual view already withholds competing identities.
            if len({normalized_identity(name) for name in strict}) != len(strict):
                reject("duplicate_identity")
                continue
            if len(strict) != len(rows) or set(strict) != set(mapped):
                continue
            if not _field_label(example[position - 1]) and any(
                len(row.get("segments", [])) < position
                or _field_label(row["segments"][position - 1])
                for row in rows
            ):
                continue
            if any(len(name) > 220 or len(words(name)) > 20 or
                   len(fields["Description"]) < 25 or
                   fields["Description"] == fields["Name"]
                   for name, (fields, _) in mapped.items()):
                continue
            relevant = sum(bool(relevance(objective, fields["Description"])) for fields, _ in mapped.values())
            heading_score = relevance(objective, group.get("label", ""))
            # A shared type noun alone (e.g. "model") does not justify
            # classifying unrelated homepage cards for a narrower subject.
            specific = concepts(objective) - {"model", "models"}
            if specific and not any(
                specific & concepts(" ".join([group.get("label", ""), fields["Name"], fields["Description"]]))
                for fields, _ in mapped.values()
            ):
                reject("missing_subject_context")
                continue
            # Unrelated cards remain available to the model, but don't spend a
            # classification batch on them purely because they are repeated.
            generic_catalog = not concepts(objective) and bool(
                set(words(group.get("label", ""))) & (_CATALOG | {"tools", "products", "services"})
            )
            if not relevant and not heading_score and not generic_catalog:
                reject("low_lexical_relevance")
                continue
            choices.append((4 * heading_score + 6 * relevant / len(mapped) - (0.5 if group.get("kind") == "semantic" else 0), relevant, capture))
            matched_mapping = True
            break
        if descriptions and not matched_mapping:
            reject("no_confident_mapping")
    if not choices:
        diagnostics["strategy"] = "model_assisted"
        return None
    diagnostics["strategy"] = "automatic_capture"
    _, _, capture = max(choices, key=lambda choice: (choice[0], choice[1], -choice[2].group))
    return Decision(decision="CAPTURE_RECORDS", capture=capture,
                    observation="Observed repeated records with distinct names and descriptions",
                    reason="Capture coherent candidates before navigating further; qualify each against the objective",
                    confidence=0.9, expected_result="Source-backed candidate records for semantic classification")


def unchanged_scrolls(observation, actions):
    count = 0
    for action in reversed(actions):
        outcome = action.get("outcome")
        if (action.get("action") not in {"SCROLL", "SCROLL_BACK"} or not isinstance(outcome, dict)
                or outcome.get("after_url") != observation.get("url")
                or outcome.get("information_progress", bool(outcome.get("record_groups_changed")
                                                            or outcome.get("content_changed")))):
            break
        count += 1
    return count


def ranked_excerpt(objective, text, *, limit=1400):
    """Return literal bounded excerpts rather than synthetic summaries."""
    if not isinstance(text, str):
        return ""
    chunks, seen = [], set()
    for block in re.split(r"\n{1,}|(?<=[.!?])\s+", text[:160000]):
        block = block.strip()
        for offset in range(0, len(block), 500):
            chunk = block[offset:offset + 500].strip()
            signature = " ".join(chunk.casefold().split())
            if chunk and signature not in seen:
                seen.add(signature)
                chunks.append((relevance(objective, chunk), len(chunks), chunk))
    selected, used = [], 0
    for score, index, chunk in sorted(chunks, key=lambda item: (-item[0], item[1])):
        if used >= limit:
            break
        chunk = chunk[:max(0, limit - used - 2)]
        if chunk:
            selected.append((index, chunk))
            used += len(chunk) + 2
    return "\n\n".join(chunk for _, chunk in sorted(selected))


def compact_page(observation, objective, *, elements, groups, actions=(), form_input=False, read_search=False, approved_posts=()):
    """Preserve exact IDs and small, relevant page excerpts for read-side decisions."""
    available = [element for element in elements if element.get("actionable")
                 and element.get("visible") is not False
                 and not element.get("blocked_by_modal") and not element.get("disabled")]
    if not form_input:
        available = [element for element in available
                     if (read_search and search_control(element, approved_posts)) or (
                         element.get("role") not in {"textbox", "searchbox", "combobox", "spinbutton", "checkbox",
                                                     "radio", "switch", "option"} and not element.get("form"))]
    available.sort(key=lambda element: (not (read_search and search_control(element, approved_posts)),
                                         not element.get("focused"), -source_score(objective, element)))
    fields = {"element_id", "role", "name", "href", "tag", "type", "actionable", "visible",
              "disabled", "readonly", "form", "focused", "context", "expanded", "selected", "blocked_by_modal",
              "search_interface", "controls", "active_descendant", "placeholder", "ambiguous", "sensitive",
              "invalid", "validation_message", "busy", "frame", "shadow_depth"}
    concise = []
    for element in available[:18]:
        row = {key: value for key, value in element.items() if key in fields}
        if row.get("href"):
            try:
                urlsplit(row["href"])
            except ValueError:
                continue
        row["name"] = (row.get("name") or "")[:160]
        if isinstance(row.get("context"), dict):
            row["context"] = {key: str(value)[:120] for key, value in row["context"].items()
                              if key in {"name", "heading", "region", "row_header", "row_index", "legend",
                                         "position", "set_size", "item_label", "column_header"} and value}
        concise.append(row)
    ranked = sorted(groups, key=lambda group: (
        group.get("kind") == "detail",
        -relevance(objective, str(group.get("label", "")) + " " + str(group.get("examples", []))),
    ))
    page = {key: observation[key] for key in (
        "url", "title", "tab_id", "http_status", "scroll", "dialogs", "fingerprint", "directory_candidates", "relevance", "evidence_delta",
    ) if key in observation}
    page.update(text=ranked_excerpt(objective, observation.get("text", "")),
                viewport_text=ranked_excerpt(objective, observation.get("viewport_text", ""), limit=350),
                headings=observation.get("headings", [])[:8], elements=concise,
                record_groups=[{**group, "examples": group.get("examples", [])[:2]} for group in ranked[:5]],
                research_chunks=observation.get("research_chunks", [])[:4],
                unchanged_scrolls=unchanged_scrolls(observation, actions),
                discovery=observation.get("discovery", {}),
                note="Record groups and text are observed candidates, not proof of membership. "
                     "Prefer capturing or classifying records to scrolling unchanged content.")
    return page


def task_token_allowance(maximum, spent, *, fallback_reserve, primary, purpose=None, handoff=False,
                         finalization_estimate=None):
    """Reserve remaining tokens for verification and, when needed, provider handoff."""
    remaining = max(0, maximum - spent)
    final = (min(4000, maximum // 10, remaining // 2) if purpose == "decide" else
             min(2000, maximum // 20, remaining // 3) if purpose == "classify" else 0)
    if purpose == "decide" and finalization_estimate is not None:
        final = min(finalization_estimate, maximum // 3, remaining // 2)
    available = remaining - final
    fallback = min(fallback_reserve, maximum // 3, available // 3) if primary and not handoff else 0
    return max(0, available - fallback), fallback, final


_NEGATIVE_INPUT = r"\b(?:do\s+not|(?:must|may|shall|should)\s+not|mustn['’]t|never|without|no|don['’]t|avoid|refrain\s+from)\s+"
# Only follow the denied operation through its own object. A separate
# prohibition on sending mail or visiting a place must not suppress lookup.
_OWNER = (
    r"(?:(?:the|this|that|a|an|any|your|its|our|their|new|own|on-site|"
    r"(?:web)?site(?:['’]s)?|page(?:['’]s)?|read[- ]only)\s+){0,6}"
)
# A shared negative or passive modifier can govern multiple actions.
# Consume only adjacent recognized phrases and explicit list separators.
# Unrelated prose, new instructions and contrast clauses end the list.
_INTERACTION = re.compile(
    r"\b(?P<form>(?:(?:use|using|fill(?:ing)?(?:\s+(?:in|out))?|complete|completing|"
    r"populate|populating|interact(?:ing)?\s+with|"
    r"enter(?:ing)?\s+(?:data|information|text)\s+(?:into|in))\s+)?"
    + _OWNER + r"(?:(?:online|web|contact|application|registration)\s+)?forms?\b"
    r"(?:\s+(?:input|fields?|filling)\b)?)"
    r"|\b(?P<submission>submit(?:ting)?\s+" + _OWNER
    + r"(?:(?:online|web|contact|application|registration)\s+)?forms?\b)"
    r"|\b(?P<download>(?:(?:initiate|initiating|start|starting)\s+)?"
    r"(?:(?:any|file|data|automatic|automatically)\s+)*download(?:s|ing)?\b"
    r"(?:\s+(?:any|the|files?|attachments?|reports?|documents?)\b){0,3})"
    r"|\b(?P<send>(?:send(?:ing)?|e-?mailing|posting|publishing|submitting)\b"
    r"(?:\s+(?:any|the|messages?|e-?mails?)\b){0,3})"
    r"|\b(?P<entry>enter(?:ing)?\s+(?:data|information|text)\b)", re.I,
)
_JOIN = re.compile(r"(?:\s*,\s*(?:(?:or|nor|and)\s+)?|\s+(?:or|nor|and)\s+)", re.I)
_PROHIBITED = re.compile(
    r"\s+(?:is|are)\s+(?:prohibited|forbidden|disabled|disallowed|not (?:allowed|permitted|authori[sz]ed))\b", re.I,
)
_PASSIVE_ITEM = re.compile(
    r"\b(?:(?P<form>form filling|form input|filling (?:in |out )?forms|forms?)|"
    r"(?P<download>downloads?|downloading(?: (?:files|attachments|documents))?)|"
    r"(?P<submission>submitting(?: forms?)?|form submission|submissions?)|"
    r"(?P<send>sending|e-?mailing|posting|publishing|messages?|e-?mails?))\b", re.I,
)
_PASSIVE_FORM = re.compile(
    r"\bforms?\s+(?:(?:must|may|shall|should)\s+not|cannot|can['’]t)\s+be\s+(?:used|completed)\b", re.I,
)
_PASSIVE_VERB = re.compile(
    r"\b(?:(?:must|may|shall|should)\s+not|cannot|can['’]t)\s+be\s+"
    r"(?:(?P<form>filled|populated)|(?P<download>downloaded)|(?P<submission>submitted)|(?P<send>sent|posted|published))\b", re.I,
)


def _coordinated(text, first, pattern):
    actions = {first.lastgroup}
    end = first.end()
    while join := _JOIN.match(text, end):
        item = pattern.match(text, join.end())
        if not item:
            break
        actions.add(item.lastgroup)
        end = item.end()
    return actions, end


def interaction_denied(text, operation):
    for denial in re.finditer(_NEGATIVE_INPUT, text, re.I):
        first = _INTERACTION.match(text, denial.end())
        if first and operation in _coordinated(text, first, _INTERACTION)[0]:
            return True
    end = 0
    for first in _PASSIVE_ITEM.finditer(text):
        if first.start() < end:
            continue
        actions, end = _coordinated(text, first, _PASSIVE_ITEM)
        if operation in actions and _PROHIBITED.match(text, end):
            return True
    if operation == "form" and _PASSIVE_FORM.search(text):
        return True
    return any(verb.lastgroup == operation for verb in _PASSIVE_VERB.finditer(text))


_NO_TEXT = re.compile(
    _NEGATIVE_INPUT + r"(?:(?:typ(?:e|ing)|past(?:e|ing))\b|(?:enter(?:ing)?|input(?:ting)?|writ(?:e|ing)|put(?:ting)?)\s+"
    r"(?:(?:in|into|on)\s+)?" + _OWNER +
    r"(?:text|data|information|anything|input|fields?|values?|characters?|words?)\b)", re.I,
)
_SEARCH_NAME = r"(?:search(?:es|ing|box(?:es)?)?|quer(?:y|ies|ying))\b"
_SEARCH_VERB = (
    r"(?:use|using|perform(?:ing)?|fill(?:ing)?|run(?:ning)?|send(?:ing)?|enter(?:ing)?|"
    r"input(?:ting)?|submit(?:ting)?|mak(?:e|ing)|execut(?:e|ing)|issu(?:e|ing)|open(?:ing)?|access(?:ing)?)\s+"
)
_NO_SEARCH = re.compile(
    _NEGATIVE_INPUT + rf"(?:(?P<operation>{_SEARCH_VERB})(?:(?:in|into|out|through|via)\s+)?)?" + _OWNER +
    r"(?:(?:(?:text|data|input|information|anything)\s+(?:to|through|via)|"
    r"(?:filters?|forms?)\s+(?:or|and|nor))\s+" + _OWNER + r")?"
    rf"(?:(?P<search>{_SEARCH_NAME})|(?:forms?|form input|submit(?:ting)?|submissions?)\b)", re.I,
)
_PASSIVE_DENIAL = re.compile(
    rf"\b(?:(?P<search>{_SEARCH_NAME})(?:\s+(?:quer(?:y|ies)|features?|bar|box|fields?|function|interface))?|"
    r"(?:typ(?:e|ing)|text entry|form input))\s+"
    r"(?:(?:is|are)\s+(?:prohibited|forbidden|disabled|disallowed|not (?:allowed|permitted|authori[sz]ed))"
    r"|(?:must|may|shall|should)\s+not\s+be\s+(?:used|sent|entered|accessed|opened|submitted))\b", re.I,
)
MAX_SEARCH_ATTEMPTS = 8
_SEARCH_OPENER = re.compile(
    r"(?:open |show |site )?search"
    r"(?: (?:this|the|site|dialog|prompts|tools|documentation|docs|articles|catalog|content|resources|ctrl|k))*"
)


def read_search_permission(objective, options, intent=None, criteria=()):
    """Derive search permission from task options. Intent remains advisory."""
    return (options.get("mode") == "autonomous" and options.get("allow_search_input") is True
            and not search_forbidden(objective, criteria))


def download_forbidden(objective, criteria):
    return any(interaction_denied(text, "download") for text in (objective, *criteria))


def form_forbidden(objective, criteria, *, text_entry=False):
    for text in (objective, *criteria):
        if interaction_denied(text, "form") or (text_entry and _NO_TEXT.search(text)):
            return True
        for match in _PASSIVE_DENIAL.finditer(text):
            if not match["search"] and (text_entry or match[0].lower().startswith("form")):
                return True
    return False


def search_navigation_limit(objective, criteria):
    """A ban on input cannot prohibit ordinary navigation to a shared endpoint."""
    limit = None
    for text in (objective, *criteria):
        for match in _NO_SEARCH.finditer(text):
            if match["search"]:
                verb = (match["operation"] or "").casefold()
                if not verb.startswith(("enter", "input", "send", "submit", "fill")):
                    return "access"
                limit = "submission"
        for match in _PASSIVE_DENIAL.finditer(text):
            if match["search"]:
                if not re.search(r"\b(?:quer(?:y|ies)|sent|entered|submitted)\b", match[0], re.I):
                    return "access"
                limit = "submission"
    return limit


def submission_forbidden(objective, criteria):
    return any(interaction_denied(text, "submission") for text in (objective, *criteria))


def search_forbidden(objective, criteria):
    return (form_forbidden(objective, criteria, text_entry=True) or submission_forbidden(objective, criteria)
            or any(_NO_SEARCH.search(text) or _PASSIVE_DENIAL.search(text) for text in (objective, *criteria)))


def search_control(element, approved_posts=()):
    from .search import search_interface

    return search_interface(element, approved_posts) is not None


def objective_query(objective):
    query = re.sub(r"^\s*(?:please\s+)?(?:list|find|search(?:\s+for)?|look\s+up|show(?:\s+me)?|identify|recommend)\s+(?:all\s+)?", "", objective, flags=re.I)
    text = " ".join(objective.split()).rstrip(" .?!")
    # Remove conversational framing using only literal objective words. The
    # authorization check below still rejects invented entities or constraints.
    conversational = re.fullmatch(
        r"(?:what|which)\s+(.+?)\s+(?:would|could)\s+be\s+(?:good|suitable|best)\s+for\s+(.+?)(?:\s+to\s+use)?", text, re.I,
    )
    if conversational:
        query = " ".join((conversational[1], "for", conversational[2]))
    for pattern in (
        r"(?:tell me about|what are the features of|what is|what are|who developed|who created|where can I find) (.+)",
        r"how (?:does|do) (.+?) work",
        r"how much (?:does|do) (.+?) cost",
        r"is (.+?) (?:suitable|right|good)\b.*",
    ):
        if match := re.fullmatch(r"(?:please\s+)?" + pattern, text, re.I):
            query = match[1]
            break
    normalized = " ".join(query.split()).strip(" .?!,")
    if len(normalized) > 200:
        normalized = normalized[:201].rsplit(" ", 1)[0]
    return normalized if len(normalized) <= 200 else ""


def search_query_allowed(objective, query):
    return bool(isinstance(query, str) and 0 < len(query) <= 200 and words(query)
                and set(words(query)) <= set(words(objective)))


def search_attempt_key(element, query, page_url=""):
    form = element.get("form") or {}
    action = urlsplit(form.get("action") or page_url)
    identity = "" if form else ":" + str(element.get("name") or element.get("role") or "search")[:120].casefold()
    return action._replace(query="", fragment="").geturl() + identity + "\n" + " ".join(words(query))


def search_candidate(observation, objective, policy, attempts, approved_posts=(), *, short_title=False, restrictions=()):
    query = objective_query(objective)
    if len(attempts) >= MAX_SEARCH_ATTEMPTS or not search_query_allowed(objective, query):
        return None
    queries = [query]
    if short_title:
        parts = query.split()
        queries.extend(" ".join(parts[:length]) for length in (4, 2) if len(parts) > length)
    for element in observation.get("elements", []):
        if not search_control(element, approved_posts):
            continue
        try:
            action = (element.get("form") or {}).get("action") or observation["url"]
            if canonical_url(action) in restrictions:
                continue
            policy.check(action)
            untried = [text for text in queries if search_attempt_key(element, text, observation["url"]) not in attempts]
        except ValueError:
            continue
        if untried:
            return Decision(decision="SEARCH", target={"element_id": element["element_id"]}, text=untried[0],
                            observation="An eligible observed site search field is visible",
                            reason="Search for the requested entities before exploring more pages",
                            confidence=0.85, expected_result="Relevant search results to inspect and qualify")
    return None


def opens_search(element):
    """A narrowly named affordance, not a link that merely mentions search."""
    return element.get("role") in {"link", "button"} and bool(
        _SEARCH_OPENER.fullmatch(" ".join(words(element.get("name") or "")))
    )


def search_destinations(observation, limit="access"):
    """Collect only URLs grounded by observed search controls or forms."""
    for element in observation.get("elements", ()):
        form = element.get("form") or {}
        url = element.get("href") if opens_search(element) else None
        if not url and (form.get("search") or element.get("role") == "searchbox"
                        or (element.get("search_interface") or {}).get("search_semantics")):
            url = form.get("action")
            # A bare form target can also be an ordinary collection. Keep
            # explicit openers blocked and prohibit query-bearing targets.
            if limit == "submission" and url and "?" not in url:
                continue
        if url:
            try:
                yield canonical_url(url)
            except ValueError:
                # An invalid URL cannot pass policy admission.
                continue


def search_opener(observation, policy, attempts, *, restrictions=()):
    """Return a visible search affordance and a stable key for bounded discovery."""
    for element in observation.get("elements", []):
        if (not opens_search(element) or not element.get("actionable")
                or element.get("visible") is False or element.get("form") or element.get("expanded")
                or any(element.get(key) for key in ("disabled", "blocked_by_modal", "ambiguous", "sensitive"))):
            continue
        href = element.get("href")
        try:
            if canonical_url(href or observation["url"]) in restrictions:
                continue
            if href:
                policy.check(href)
            name = " ".join(words(element.get("name") or ""))
            key = [destination_key(observation["url"]), element["role"], name, href]
        except ValueError:
            continue
        if key not in attempts:
            return Decision(decision="CLICK", target={"element_id": element["element_id"]},
                            observation="A visible site search control is available",
                            reason="Open the observed search interface for this lookup",
                            confidence=0.85, expected_result="An eligible search field or search page"), key
    return None, None


def update_frontier(frontier, observation, objective, policy, excluded, *, pagination=False):
    excluded = {canonical_url(url) for url in excluded} | {canonical_url(observation["url"])}
    candidates = {key: value for key, value in frontier.items() if canonical_url(key) not in excluded}
    for score, url in observed_links(observation, objective, policy, excluded=excluded, pagination=pagination):
        key = destination_key(url)
        if score > candidates.get(key, {}).get("score", 0):
            candidates[key] = {"url": url, "score": score, "observed_on": observation["url"]}
    return dict(sorted(candidates.items(), key=lambda item: (-item[1]["score"], item[0]))[:60])


def frontier_candidate(frontier, observation, policy, excluded, *, minimum=5):
    if any(dialog.get("visible") for dialog in observation.get("dialogs", [])):
        return None
    excluded = {canonical_url(url) for url in excluded} | {canonical_url(observation["url"])}
    for key, item in sorted(frontier.items(), key=lambda pair: (-pair[1]["score"], pair[0])):
        if canonical_url(key) in excluded or item["score"] < minimum:
            continue
        try:
            url = policy.check(item["url"])
        except ValueError:
            continue
        if destination_key(url) != key:
            continue
        return Decision(decision="NAVIGATE", url=url, observation="Previously observed authorized unexplored source",
                        reason="Recover discovery using a ranked unexplored source", confidence=0.75,
                        expected_result="Inspect fresh source for qualifying evidence")
    return None


def relevant_group_signatures(observation, objective):
    return {group_signature(group) for group in observation.get("record_groups", [])
            if relevance(objective, str(group.get("examples", [])))
            and group.get("observed_count", 0) > 0}
