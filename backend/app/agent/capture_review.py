"""Deterministic publication checks for model-selected structured observations."""

import json
import re
from datetime import date
from decimal import Decimal
from unicodedata import normalize

from ..research.shopping import price_value
from .classification import _forms, literal_label_equal, safe_excerpt, same_label
from .inventory_request import COMPARISONS, inventory_request
from .routing import exhaustive_request, shared_modifiers, words


_EXCLUDES = {"except", "excluding", "without"}
_LOCATION = {"city", "country", "location", "region", "based in", "located in", "place"}
_PRICE_FIELDS = {"price", "unit price", "cost", "current price", "sale price"}
_YEAR_FIELDS = {"year", "year built", "build year", "release year", "publication year", "manufacture year"}
_PRICE_CLAIM = re.compile(
    r"(?:(?:unit |current |sale )?price|cost|(?:it |this item )?costs)(?: is)?\s*[:=]?\s+(.+)", re.I,
)
_YEAR_CLAIM = re.compile(
    r"(?:(?:this(?: item| product)?|it) was )?(?:built|made|manufactured|released|published|created)"
    r"(?: in| on)?\s+(.+)", re.I,
)
_PRICE_MENTION = re.compile(r"\b(?:prices?|priced|costs?)\b.{0,100}\d", re.I)
_YEAR_MENTION = re.compile(r"\b(?:built|made|manufactured|released|published|created)\b.{0,100}\d{4}", re.I)
_PLACE = re.compile(r"\b(?:located|based|situated)\s+in\s+(.+)", re.I)
_DESCRIPTIVE = {
    "", "description", "purpose", "features", "details", "summary", "overview", "function", "functions",
    "capabilities", "capability", "usage", "use", "uses", "specifications", "about", "what it does",
}


def column_role(header):
    """An observed field role is evidence. A proposed output name is not."""
    label = " ".join(words(header))
    if label in {"tag", "tags", "keyword", "keywords", "topics"}:
        return "tag"
    if label in {"category", "categories", "label", "labels"}:
        return "category"
    if label in {"record heading", "name", "title", "heading", "item", "product", "company", "provider"}:
        return "identity"
    if label in _DESCRIPTIVE:
        return "description"
    return "context"


def requires_records(request):
    """Explicit counts and a named record projection require row-level evidence."""
    return bool(request.counts or len(request.fields) > 1 and any(
        column_role(form) == "identity" for field in request.fields for form in _forms(field)
    ))


def inventory_size_met(objective, records):
    """Enforce each explicit bound on the same independently verified identities."""
    request = inventory_request(objective)
    if not request.supported:
        return False
    if not request.counts:
        return True
    identities = [normalize("NFKC", " ".join(row.get("identity", key).casefold().split()))
                  for key, row in records.items() if row.get("classification", "match") == "match"]
    if not identities or len(set(identities)) != len(identities):
        return False
    return all(_meets_bound(len(identities), *count) for count in request.counts)


def _meets_bound(size, kind, target, minimum):
    if not target or kind in {"first", "the first"}:
        # A set of qualifying records does not prove ordering.
        return False
    if minimum is not None:
        return minimum <= size <= target
    if kind in {"at most", "up to", "no more than"}:
        return size <= target
    return size == target if kind in {"", "exactly"} else size >= target


def observed_subject(objective):
    """Parse the entity independently of its projection and predicates."""
    return inventory_request(objective).subject


def scoped_condition(objective):
    """Only use the user's literal scope, never a model-selected narrowing."""
    conditions = inventory_request(objective).conditions
    if len(conditions) > 1:
        return "conjunction", conditions
    return conditions[0] if conditions else None


def projection_fields(objective, headers):
    """Bind each requested field to exactly one complete observed header."""
    request = inventory_request(objective)
    if not request.supported:
        raise ValueError("The requested subject or condition cannot be verified unambiguously")
    if not request.fields:
        return []
    result = []
    for field in request.fields:
        positions = [n for n, header in enumerate(headers, 1) if same_label(field, header)]
        if len(positions) != 1:
            raise ValueError("The requested condition cannot be verified from the observed columns")
        result.append({"name": headers[positions[0] - 1], "position": positions[0]})
    if not result or len({item["position"] for item in result}) != len(result):
        raise ValueError("The requested fields are ambiguous")
    return result


def bind_projection(objective, capture, group):
    """Recover omitted fields from the request, never from guessed aliases."""
    if not group.get("records"):
        return capture
    headers = [segment["label"] for segment in group["records"][0]["segments"]]
    request = inventory_request(objective)
    required = projection_fields(request, headers)
    if not required:
        return capture
    for field in capture.fields:
        if field.position > len(headers) or not same_label(field.name, headers[field.position - 1]):
            raise ValueError("The proposed field does not match its observed column")
    # An additive request such as "include prices" must not leave a table
    # with anonymous amounts. Retain only an observed, typed identity column.
    if (request.include_identity and capture.identity <= len(headers)
            and column_role(headers[capture.identity - 1]) == "identity"
            and all(field["position"] != capture.identity for field in required)):
        required.insert(0, {"name": headers[capture.identity - 1], "position": capture.identity})
    return type(capture).model_validate({**capture.model_dump(), "fields": required})


def check_scope(objective, restricted, *, category=False, headers=(), projection=(), source="", request=None):
    """A model may propose a projection, but may not silently weaken the request."""
    request = request or inventory_request(objective)
    if request.source and request.source != " ".join(source.casefold().split()):
        raise ValueError("The observed heading does not match the requested source")
    if request.subject == "table rows" and restricted:
        raise ValueError("The requested rows cannot be filtered by a classification proposal")
    scope = scoped_condition(request)
    if scope and not restricted:
        raise ValueError("The requested condition needs verification for every record")
    if exhaustive_request(objective) and restricted and not category and not scope:
        raise ValueError("An unfiltered inventory cannot be reduced by a classification proposal")
    # A compound request can miss simple category routing. Requested columns
    # must occur in the observed headers, not in model-supplied field aliases.
    if projection_fields(request, headers) and (len(headers) != len(projection) or any(
            not same_label(name, header) for name, header in zip(projection, headers))):
        raise ValueError("The requested condition cannot be verified from the observed columns")


def _exclusion_assertions(value, target, identity, descriptive):
    # Only a complete predicate about this item can establish either sign.
    # Incidental or qualified mentions remain counterevidence, never proof.
    alternatives = "|".join(re.escape(form) for form in sorted(_forms(target), key=len, reverse=True))
    subject = r"(?:this|it|these|we|they)(?: (?:item|product|model|service)s?)?"
    if identity:
        subject = rf"(?:{subject}|{re.escape(' '.join(words(identity)))})"
    assertion = rf"(?:{subject} )?(?:(?:is|are|includes?|has|have|with) )?"
    for clause in re.split(r"[.!?;\n]", value):
        text = " ".join(words(clause))
        for match in re.finditer(rf"(?<!\w)(?:{alternatives})(?!\w)", text):
            prefix = text[:match.start()]
            if not descriptive or match.end() != len(text):
                yield "unknown"
            elif re.fullmatch(assertion + r"(?:no|not|never|without|excludes?) (?:an? |the |any )?", prefix):
                yield "match"
            elif re.fullmatch(assertion + r"(?:an? |the )?", prefix):
                yield "excluded"
            else:
                yield "unknown"


def _measure(raw, temporal):
    """Parse one complete price or calendar year, never a range or a prefix."""
    text = raw.strip()
    if temporal:
        if re.fullmatch(r"[0-9]{4}", text) and int(text):
            return "year", int(text)
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            try:
                return "year", date.fromisoformat(text).year
            except ValueError:
                return None
        return None
    # Match shopping.budget_constraint's default dollar market. An observed
    # bare dollar sign still requires a corroborating explicit denomination.
    if len(text) > 100:
        return None
    price = price_value(text[1:], "USD") if text.startswith("$") else price_value(text)
    return (price[1], Decimal(price[0])) if price else None


def _measured_condition(kind, target, fields):
    temporal = kind in {"before", "after", "from"}
    if temporal and not re.fullmatch(r"[0-9]{4}", target):
        return "unknown", ""
    threshold = _measure(target, temporal)
    if threshold is None:
        return "unknown", ""
    headers, declaration = (_YEAR_FIELDS, _YEAR_CLAIM) if temporal else (_PRICE_FIELDS, _PRICE_CLAIM)
    mention = _YEAR_MENTION if temporal else _PRICE_MENTION
    observations = {}
    for header, value in fields:
        candidates = []
        if " ".join(words(header)) in headers:
            candidates.append(value)
        elif column_role(header) in {"description", "context"}:
            for clause in re.split(r"[.!?;](?=\s|$)|\n+", value):
                assertion = declaration.fullmatch(clause.strip())
                if assertion and column_role(header) == "description":
                    candidates.append(assertion[1])
                elif mention.search(clause):
                    # A qualified or unbound amount cannot overrule, or be
                    # silently discarded in favour of, a cleaner field.
                    return "unknown", ""
        for candidate in candidates:
            actual = _measure(candidate, temporal)
            if actual is None or actual[0] != threshold[0]:
                return "unknown", ""
            observations.setdefault(actual[1], "")
            if not candidate.strip().startswith("$"):
                observations[actual[1]] = value
    if len(observations) != 1:
        return "unknown", ""
    actual, proof = next(iter(observations.items()))
    if not proof:
        return "unknown", ""
    return ("match" if COMPARISONS[kind](actual, threshold[1]) else "excluded"), proof


def scope_verdict(scope, row):
    """Check the exact condition against its own predicate or observed field.

    Absence of an exclusion is never evidence that the condition was met.
    An unsupported predicate or ambiguous geographical hierarchy is unresolved.
    """
    kind, target = scope
    if not target:
        return "unknown", ""
    if kind == "conjunction":
        checks = [scope_verdict(condition, row) for condition in target]
        if all(check[0] == "match" for check in checks):
            return checks[0]
        return next((check for check in checks if check[0] == "excluded"), ("unknown", ""))
    assertions = {}
    fields = row.get("observed_columns", [])
    if not fields:
        fields = [("", s) for s in row.get("observed_excerpts", []) if s != row.get("identity")]
    if kind in COMPARISONS:
        return _measured_condition(kind, target, fields)
    for header, value in fields:
        label = " ".join(words(header))
        role = column_role(header)
        if value == row.get("identity") or role in {"tag", "identity"}:
            continue
        if kind in {"in", "within", "located in", "based in"}:
            if label in _LOCATION:
                assertions["match" if " ".join(words(value)) == target else "unknown"] = value
            elif role in {"description", "context"}:
                for clause in re.split(r"[.!?;\n]", value):
                    loc = _PLACE.search(clause)
                    if loc:
                        bound = clause[:loc.start()].casefold().strip() in {"", "it is", "this is", "we are"}
                        supported = role == "description" and bound and " ".join(words(loc[1])) == target
                        assertions["match" if supported else "unknown"] = value
        elif kind in _EXCLUDES:
            descriptive = role in {"description", "category"} or label in {"type", "model"}
            for verdict in _exclusion_assertions(value, target, row.get("identity"), descriptive):
                assertions[verdict] = value
    if len(assertions) != 1:
        return "unknown", ""
    return next(iter(assertions.items()))


def _word_root(token):
    # A narrow morphology check used only to *reject* missing clauses in a
    # coordinated request. This never grants a membership verdict.
    if token.endswith(("ss", "is", "us")):
        return token
    for suffix in ("ment", "ison", "ing", "ion", "ism", "al", "ed", "es", "s", "e"):
        if len(token) >= len(suffix) + 3 and token.endswith(suffix):
            stem = token[:-len(suffix)]
            return stem[:-1] if len(stem) >= 4 and stem[-1] == stem[-2] and suffix in {"ing", "ed"} else stem
    return token


def _supported_modifiers(modifiers, quote):
    from .evidence_roles import has_denial
    from .lexicon import related_activity
    if not quote or has_denial(quote):
        return False
    roots = {_word_root(term) for term in words(quote)}
    # Do not substitute a longer word starting with the same letters.
    # An occupation alone is not proof of a function.
    missing = []
    for part in modifiers:
        term = _word_root(part[-1])
        if not all(_word_root(word) in roots for word in part[:-1]):
            return False
        if term not in roots:
            missing.append(part)
    return not missing or len(missing) == 1 and related_activity(missing[0], quote)


def satisfies_scope(objective, row):
    """Recheck the original conditions and each field after restoration."""
    request = inventory_request(objective)
    if modifiers := shared_modifiers(request.subject):
        if not _supported_modifiers(modifiers, row.get("classification_evidence")):
            return False
    if request.literal:
        key, target = request.literal
        quote = row.get("classification_evidence")
        observed = "\n".join((*row.get("observed_excerpts", ()), *row.get("observed_tags", ())))
        if (quote not in row.get(key, ()) or not safe_excerpt(quote, observed)
                or not literal_label_equal(quote, target)):
            return False
    scope = scoped_condition(request)
    if scope and scope_verdict(scope, row)[0] != "match":
        return False
    columns = row.get("observed_columns", [])
    try:
        required = projection_fields(request, [header for header, _ in columns])
    except ValueError:
        return False
    for field in required:
        projected = [value for name, value in row.get("fields", {}).items() if same_label(name, field["name"])]
        if projected != [columns[field["position"] - 1][1]]:
            return False
    return True


def check_record_scope(objective, records):
    request = inventory_request(objective)
    if not (request.fields or request.conditions or request.literal or shared_modifiers(request.subject)):
        return
    for row in records.values():
        if row.get("classification") == "match" and not satisfies_scope(request, row):
            raise ValueError("The requested scope is not established for every qualifying record")


def _proof_line(identity, row):
    # Keep the original strings. An identity need not be an output field.
    columns = [f"{header} = {value}" for header, value in row.get("observed_columns", ()) if header]
    return " | ".join(dict.fromkeys((row.get("identity", identity), *row["fields"].values(),
                                     *row.get("observed_excerpts", ()), *row.get("observed_tags", ()), *columns)))


def capture_proof(group, state, url, step_id, evidence, max_bytes):
    """Bind each new record to its own observation. Never truncate a citation."""
    lines = [group["label"], *group["context"]]
    lines.extend(_proof_line(key, row) for key, row in state["records"].items() if row["step_id"] == step_id)
    proof = {"id": f"capture-{step_id}", "url": url, "step_id": step_id, "quote": "\n".join(lines)}
    proofs = [item for item in evidence if item["id"].startswith("capture-")]
    if any(item["id"] == proof["id"] for item in proofs):
        raise ValueError("This capture step has already been recorded")
    if len(json.dumps([state, *proofs, proof], ensure_ascii=False).encode()) > max_bytes:
        raise ValueError("The collection and its complete supporting excerpts exceed the capture budget")
    return proof


def cited_records(records, evidence, cited):
    """Check all contributing pages, including exclusions on exhaustive runs."""
    if not records:
        return False
    for identity, row in records.items():
        key = f"capture-{row['step_id']}"
        proof = evidence.get(key)
        if (not proof or key not in cited or proof.get("step_id") != row["step_id"]
                or proof.get("url") != row["source_url"] or _proof_line(identity, row) not in proof.get("quote", "")):
            return False
    return True
