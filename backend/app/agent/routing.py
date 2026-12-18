"""Interpret read-side objectives and select a strategy without granting permissions."""
from dataclasses import dataclass
import re

from pydantic import Field

from ..schemas import Strict


@dataclass(frozen=True)
class ExecutionRoute:
    name: str
    guidance: str
    entity: str | None = None


_EXHAUSTIVE = {"all", "every", "each", "complete", "comprehensive", "exhaustive", "entire"}
_INVENTORY = {"list", "collect", "show", "find", "give", "provide", "extract", "catalog", "catalogue", "inventory", "enumerate",
              "identify", "surface", "rundown"}
_PREFIX = {"please", "could", "would", "can", "you"}
_FRAME = _EXHAUSTIVE | _INVENTORY | _PREFIX | {"a", "an", "the", "me", "of", "for", "out"}
_COLLECTIONS = {
    "products": ("products", "product"),
    "tools": ("tools", "tool"),
    "directory entries": ("directory entries", "directory listings", "directory records"),
    "articles": ("articles", "article"),
    "prompts": ("prompts", "prompt"),
    "table rows": ("rows", "table rows", "rows in the table", "rows from the table", "rows in this table",
                   "table records", "table data", "tables", "data in the table"),
}

_KINDS = {
    "prompts": {"prompts"}, "articles": {"articles"}, "products": {"products"},
    "tools": {"tools", "products"}, "table rows": {"rows"},
    "guides": {"guides"}, "reviews": {"reviews"}, "rankings": {"rankings"}, "collections": {"collections"},
}
_NOUNS = {kind: singular for kind, singular in (
    ("prompts", "prompt"), ("articles", "article"), ("products", "product"), ("tools", "tool"),
    ("guides", "guide"), ("reviews", "review"), ("rankings", "ranking"), ("collections", "collection"),
)}
_SCOPE_MODIFIERS = {
    "and", "or", "except", "only", "without", "excluding", "not", "under", "over", "between", "before", "after",
    "then", "sort", "rank", "compare", "download", "latest", "top", "send", "submit", "delete", "extract", "list",
    "with", "from", "where", "whose", "including", "include", "by", "limit", "sorted", "order", "at", "within",
    "cheapest", "best", "first", "last", "above", "below", "more", "less", "than", "on", "in", "that", "which",
}


def words(value):
    return re.findall(r"[^\W_]+", value.casefold())


def requested_operation(objective):
    tokens = words(objective)
    prefix = {"please", "could", "would", "can", "you", "me", "a", "the"}
    leading = next((token for token in tokens if token not in prefix), "")
    if leading in {"list", "enumerate", "catalog", "catalogue", "collect", "extract", "inventory"} or re.match(
        r"\s*(?:please\s+)?(?:give|show|provide)\s+(?:me\s+)?(?:a\s+|the\s+)?list\b", objective, re.I,
    ):
        return "enumeration"
    if leading in {"rank", "recommend"} or (
        leading in {"what", "which"} and set(tokens) & {"good", "suitable", "recommended", "best"}
        and not set(tokens) & {"submit", "send", "buy", "purchase", "delete", "register"}
    ) or (
        re.match(r"\s*(?:what|which)\s+(?:are|is)\b", objective, re.I)
        and set(tokens) & {"best", "top", "recommended"}
    ):
        return "recommendation"
    if (leading == "compare" or (leading == "comparison" and set(tokens) & {"of", "between"})
            or re.search(r"\bdifferences?\s+between\b", objective, re.I)
            or (leading not in _INVENTORY and set(tokens) & {"vs", "versus"})):
        return "comparison"
    return None


def exhaustive_request(objective):
    terms = set(words(objective))
    return bool(terms & _EXHAUSTIVE and terms & _INVENTORY)


def _wording(value):
    return " ".join(value.casefold().split()).rstrip(".?!")


def task_text_only(objective, options):
    return options.get("output_format") in {None, "answer"} and all(
        _wording(criterion) == _wording(objective) for criterion in options.get("success_criteria", [])
    )


def directory_intent(objective, options, has_dataset=False):
    if has_dataset or not task_text_only(objective, options) or not exhaustive_request(objective):
        return None
    return inventory_subject(objective)


def _inventory_start(terms):
    start = next((i for i, term in enumerate(terms) if term not in _PREFIX), len(terms))
    return start if start < len(terms) and terms[start] in _INVENTORY else None


def inventory_lead(objective):
    """Recognize the request frame even when its subject is too complex."""
    return _inventory_start(words(objective)) is not None


def inventory_subject(objective, *, coordinated=False):
    """Extract a simple literal category for either kind of inventory."""
    wording = _wording(objective)
    tokens = list(re.finditer(r"[^\W_]+", wording))
    terms = [token[0] for token in tokens]
    start = _inventory_start(terms)
    if start is None:
        return None
    start += 1
    # Only consume request framing. Words such as "inventory" and "surface"
    # also occur in subjects and cannot be dropped as stop words.
    if start < len(terms) and terms[start] in {"me", "out"}:
        start += 1
    if start < len(terms) and terms[start] in {"a", "an", "the"} and not re.search(r"\ban?-", objective, re.I):
        start += 1
    if start < len(terms) and terms[start] in _EXHAUSTIVE:
        start += 1
    if start + 1 < len(terms) and terms[start] in {"list", "inventory", "catalog", "catalogue"} and terms[start + 1] == "of":
        start += 2
    elif terms[start:start + 1] == ["of"]:
        start += 1
    if start < len(terms) and terms[start] in _EXHAUSTIVE:
        start += 1
    if terms[start:start + 1] == ["the"]:
        start += 1
    # Retain punctuation in category names such as C++, C# and A-frame.
    phrase = wording[tokens[start - 1].end():].strip()
    if not phrase or len(phrase) > 160 or not re.fullmatch(r"[\w\s'+#-]+", phrase):
        return None
    for entity, aliases in _COLLECTIONS.items():
        if phrase in aliases:
            return entity
    # Keep the entire subject. Stripping internal words or replacing it with
    # a familiar synonym can silently change which records qualify.
    if _simple_subject(terms[start:]) or coordinated and shared_modifiers(phrase):
        return "semantic:" + phrase
    return None


def shared_modifiers(subject):
    """Retain both modifiers of one explicit collection head.

    'Editing and publishing tools' has one head. Separate inventories,
    disjunctions and instructions joined to an inventory remain unresolved.
    """
    terms = words((subject or "").removeprefix("semantic:"))
    if not (4 <= len(terms) <= 8 and terms.count("and") == 1):
        return ()
    split = terms.index("and")
    left, right = terms[:split], terms[split+1:-1]
    if not (_simple_subject(left) and _simple_subject(right)):
        return ()
    if terms[-1] not in _NOUNS:
        # Coordinated nominalized actions can also qualify unseen plural
        # heads. Do not infer this structure from two arbitrary nouns.
        if (not terms[-1].endswith("s") or terms[-1].endswith(("ss", "us", "is"))
                or terms[-1] in _SCOPE_MODIFIERS | _INVENTORY or not terms[-1].isalpha()
                or right[-1].endswith("s")
                or not left[-1].endswith(("ing", "ion", "ment", "ance", "ence", "ism"))):
            return ()
    if any(term in _INVENTORY or term in _NOUNS or term in _NOUNS.values()
           for term in left + right) or (left[-1].endswith("s") and not left[-1].endswith(("is", "ss"))):
        return ()
    return left, right


def _simple_subject(terms):
    return (1 <= len(terms) <= 8 and len(" ".join(terms)) <= 160
            and not set(terms) & (_SCOPE_MODIFIERS | _EXHAUSTIVE)
            and not any(term.isdigit() for term in terms))


def literal_category(entity):
    """A user can explicitly request the site's labels instead of inferred membership."""
    if not entity.startswith("semantic:"):
        entity = inventory_subject(entity) or ""
    match = re.fullmatch(r"semantic:(?:entries|items|records) labell?ed (.+)", entity)
    return match[1] if match else ""


def literal_tag(entity):
    if not entity.startswith("semantic:"):
        entity = inventory_subject(entity) or ""
    match = re.fullmatch(r"semantic:(?:entries|items|records) tagged (.+)", entity)
    return match[1] if match else ""


def collection_role(entity):
    """Requested record type, independent of the broader catalogs to inspect."""
    if not entity or literal_category(entity) or literal_tag(entity):
        return ""
    if entity in _KINDS:
        return entity
    terms = entity.removeprefix("semantic:").split()
    return next((kind for kind, singular in _NOUNS.items() if terms and terms[-1] in {kind, singular}), "")


def collection_kinds(entity):
    return _KINDS.get(collection_role(entity), set())


def collection_topic(entity):
    if not entity or entity in _COLLECTIONS:
        return ""
    if label := literal_category(entity) or literal_tag(entity):
        return label
    subject = entity.removeprefix("semantic:")
    return subject.rpartition(" ")[0] if collection_role(entity) else subject


def semantic_terms(value):
    """Normalize conservative action-word variants, without dropping scope terms."""
    aliases = {
        "create": "generate", "creates": "generate", "creating": "generate",
        "creation": "generate", "generation": "generate", "generating": "generate",
        "generates": "generate", "generator": "generate", "generators": "generate",
        "images": "image", "videos": "video", "documents": "document",
    }
    return {aliases.get(term, term) for term in words(value)}


def inventory_route(entity):
    name = "table_extraction" if entity == "table rows" else "directory_collection"
    kinds = ", ".join(sorted(collection_kinds(entity)))
    subject = entity.removeprefix("semantic:")
    discovery = (f"Find an authorized catalog of {kinds} relevant to {subject}." if kinds else
                 f"Find an authorized catalog with records potentially relevant to {subject}.")
    return ExecutionRoute(name, discovery + " Inspect candidate records using observed descriptions and capabilities; "
                          "verify record type and coverage separately. Never infer completeness from a related heading.", entity)


class RouteAssessment(Strict):
    exhaustive_inventory: bool
    entity_phrase: str = Field(max_length=160)


class InformationalAssessment(Strict):
    informational: bool
    subject: str = Field(max_length=160)


def ambiguous_subject(objective):
    """A bare subject may be a lookup or shorthand for an unspecified operation."""
    return (bool(re.fullmatch(r"[\w][\w .+-]{0,159}", objective.strip()))
            and 1 <= len(words(objective)) <= 6
            and not set(words(objective)) & (_INVENTORY | _SCOPE_MODIFIERS | _EXHAUSTIVE
                                             | {"login", "password", "buy", "pay", "register", "upload", "open"}))


def title_lookup(objective):
    """Recognize a short heading while leaving commands to their normal routes."""
    tokens = words(objective)
    # Capitalized field names in a request are not a bare page title.
    if len(tokens) >= 5 and tokens[0] in {"report", "return", "give", "show", "provide", "retrieve"}:
        if "and" in tokens and set(tokens[tokens.index("and") + 2:]) & {"for", "from", "of", "in"}:
            return False
    return (bool(re.fullmatch(r"[\w][\w .+-]{0,159}", objective.strip()))
            and 2 <= len(tokens) <= 8
            and sum(word[:1].isupper() for word in objective.split()) >= 2
            and not set(tokens) & ((_INVENTORY | _SCOPE_MODIFIERS | _EXHAUSTIVE) - {"and"} | {
                "please", "click", "clean", "edit", "update", "remove", "delete", "change", "write",
                "create", "build", "install", "send", "run", "add", "fix", "copy", "login", "buy", "pay",
            }))


def assessed_entity(objective, assessment):
    """A model may locate literal wording. Deterministic checks still own eligibility."""
    phrase = assessment.entity_phrase.strip()
    if not assessment.exhaustive_inventory or not phrase or not exhaustive_request(objective):
        return None
    before, found, after = objective.casefold().partition(phrase.casefold())
    if not found or not re.fullmatch(r"[\w +#-]+", phrase) or len(words(phrase)) > 8:
        return None
    if after.strip(" .?!") or set(words(before)) - _FRAME:
        return None
    if not _simple_subject(words(phrase)):
        return None
    literal = inventory_subject(objective)
    if literal and literal != "semantic:" + _wording(phrase):
        return None
    # Require evidence-based filtering for inferred entity types. Do not treat
    # the directory contents themselves as proof that they match this phrase.
    return "semantic:" + _wording(phrase)


def informational_question(objective):
    return bool(re.match(
        r"\s*(?:please\s+)?(?:tell me about|what (?:is|are|does)|how (?:does|do|much|many)"
        r"|who (?:developed|created|built|makes|made|is)|where (?:can|do|is|are)"
        r"|is|are)\s+\S", objective, re.I,
    ))


def factual_question(objective):
    """Recognize a read-only question, optionally preceded by a source to open."""
    from .semantic_routing import read_only_candidate

    text = " ".join(objective.split())
    if (len(text) > 600 or not read_only_candidate(text) or requested_operation(text)
            or re.search(r"\b(?:then|afterwards|compare|recommend|write|draft|create|generate|export|"
                         r"filter|sort|select|choose|press|type|navigate away|switch|should|would)\b", text, re.I)):
        return None
    return re.match(
        r"^(?:please )?(?:(?:open|visit|go to|navigate to) (?P<destination>[^.!?;]{1,160})[.;] )?"
        r"(?:(?:according to|based on|using|from|in|on) [^,?!;]{1,140}, )?"
        r"(?:who|what|when|where|which|how (?:many|much|long|often|far))\b.+\?",
        text, re.I,
    )


def prompt_lookup(objective):
    """Recognize retrieval in the website-agent context without granting permissions."""
    from .semantic_routing import read_only_candidate

    text = " ".join(objective.split())
    return bool(
        len(text) <= 300 and read_only_candidate(text)
        and not exhaustive_request(text)
        and not re.search(r"\b(?:then|afterwards|compare|write|compose|draft|generate|create)\b", text, re.I)
        and re.match(
            r"^(?:please )?(?:(?:find|show|give|recommend|suggest|look up) (?:me )?"
            r"|i (?:need|want|am looking for) |looking for )"
            r"(?:(?:a|an|the|some|one|good|suitable|best|relevant) +)*"
            r"(?:ai )?prompts?\b", text, re.I)
    )


def execution_intent(objective):
    """Advisory routing metadata. The original specification remains authoritative."""
    hints = (
        ("form_interaction", r"\b(?:fill|submit|register|sign up)\b"),
        ("document_retrieval", r"\b(?:download|retrieve|document|pdf)\b"),
        ("comparison", r"\b(?:compare|versus)\b|\bcomparison\s+(?:of|between)\b"),
        ("structured_extraction", r"\b(?:list|collect|extract)\b"),
        ("search", r"\b(?:search|find|look up)\b"),
        ("research", r"\b(?:research|summarize|explain|verify)\b"),
        ("navigation", r"\b(?:navigate|open|visit|go to)\b"),
    )
    operation = requested_operation(objective)
    strategy = ("search" if prompt_lookup(objective) else None) or {"enumeration": "structured_extraction", "comparison": "comparison",
                "recommendation": "research"}.get(operation) or ("informational" if informational_question(objective) else None) or next(
        (name for name, pattern in hints if re.search(pattern, objective, re.I)), "general",
    )
    quantifiers = re.findall(
        r"\b(?:all|every|first|latest|cheapest|highest rated|at least \d+|exactly \d+|between \d+ and \d+)\b",
        objective, re.I,
    )
    from .semantic_routing import semantic_hint

    semantic = semantic_hint(objective)
    if strategy == "general" and semantic["category"]:
        strategy = semantic["category"]
    elif strategy == "informational" and semantic["category"] == "comparison":
        strategy = "comparison"
    return {"category": strategy, "quantifiers": list(dict.fromkeys(word.casefold() for word in quantifiers))}


def select_route(objective, options, has_dataset=False):
    entity = directory_intent(objective, options, has_dataset)
    if entity:
        return inventory_route(entity)
    terms = set(words(objective))
    operation = requested_operation(objective)
    if has_dataset or options.get("output_format") in {"json", "csv"}:
        return ExecutionRoute("configured_extraction", "Use the configured dataset phases and verify the requested record scope and export.")
    if (terms & {"then", "afterwards"} or ("workflow" in terms and not operation)
            or re.search(r"\band\s+(?:submit|send|register|sign up|purchase|delete|upload)\b", objective, re.I)):
        return ExecutionRoute("workflow", "Execute the ready step and preserve its dependencies. Verify each requested outcome.")
    if (not options.get("allow_form_input") and task_text_only(objective, options)
            and prompt_lookup(objective)):
        return ExecutionRoute("informational", "Retrieve the requested prompt from authorized sources. "
                              "Capture actual prompt text before further navigation; distinguish a prompt from a prompt-writing tool.")
    if operation == "enumeration":
        if exhaustive_request(objective):
            return ExecutionRoute("general", "Discover the requested record structure and establish exhaustive source coverage before completion.")
        return ExecutionRoute("enumeration", "Inspect authorized sources and capture coherent candidate records before further navigation. "
                              "Classify each candidate using its own observed purpose or category. "
                              "A similar category name, mention or related article does not establish membership. "
                              "Prefer new information over repeated scrolling; do not infer exhaustive coverage.")
    if operation == "comparison":
        return ExecutionRoute("comparison", "Gather independent sources for each entity and requested criterion. Identify missing evidence for either side.")
    if operation == "recommendation":
        return ExecutionRoute("research", "Gather relevant options and compare their observed merits against the requested ranking or recommendation criteria.")
    intent = execution_intent(objective)["category"]
    if intent == "comparison":
        from .research import comparison_entities

        if len(comparison_entities(objective)) >= 2:
            return ExecutionRoute("comparison", "Gather independent sources for each entity and requested criterion. Identify missing evidence for either side.")
    if intent == "informational" or (
        intent in {"general", "navigation"} and not options.get("allow_form_input")
        and task_text_only(objective, options) and factual_question(objective)
    ):
        return ExecutionRoute("informational", "Find a relevant authorized source and answer with verified passages.")
    if intent == "document_retrieval":
        return ExecutionRoute(intent, "Locate the observed document link, confirm identity, and use DOWNLOAD only when requested and authorized.")
    if intent == "form_interaction":
        return ExecutionRoute(intent, "Resolve the visible input and honor form permissions and approval gates. Verify the observed outcome.")
    if intent in {"research", "search"}:
        return ExecutionRoute("research", "Find relevant evidence, distinguish direct observations from inference, and cite each supported answer.")
    if intent == "navigation":
        return ExecutionRoute(intent, "Prefer a uniquely relevant observed link and verify the destination.")
    if not has_dataset and task_text_only(objective, options) and title_lookup(objective):
        return ExecutionRoute("informational", "Look up the supplied title and verify the matching source.")
    return ExecutionRoute("general", "Follow the original requirements and available controls.")
