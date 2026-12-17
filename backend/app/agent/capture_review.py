"""Deterministic publication checks for model-selected structured observations."""

import json
import re

from .classification import _forms, same_label
from .routing import exhaustive_request, inventory_subject, words


_FIELDS = re.compile(r"\b(?:with|including|include|showing)\s+(.+)", re.I)
_FILTER = re.compile(r"\b(except|excluding|without|in|within|near|where|whose|located in|based in)\s+(.+)", re.I)
_EXCLUDES = {"except", "excluding", "without"}
_LOCATION = {"city", "country", "location", "region", "based in", "located in", "place"}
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


def observed_subject(objective):
    """Parse the entity independently of its projection and predicates."""
    full = inventory_subject(objective)
    if full or not exhaustive_request(objective):
        return full
    base = _FILTER.split(_FIELDS.split(objective, 1)[0], 1)[0]
    subject = inventory_subject(base.rstrip(" ,"))
    # "entries for <source> with <columns>" is a structural operation.
    if subject and re.fullmatch(r"semantic:(?:entries|records|rows|items)(?: for .+)?", subject):
        return ""
    return subject


def scoped_condition(objective):
    """Only use the user's literal scope, never a model-selected narrowing."""
    if inventory_subject(objective) == "table rows" or not exhaustive_request(objective):
        return None
    condition = _FILTER.search(_FIELDS.split(objective, 1)[0])
    if not condition:
        return None
    return condition[1].casefold(), " ".join(words(condition[2]))


def check_scope(objective, restricted, *, category=False, headers=(), projection=()):
    """A model may propose a projection, but may not silently weaken the request."""
    if inventory_subject(objective) == "table rows" and restricted:
        raise ValueError("The requested rows cannot be filtered by a classification proposal")
    if not exhaustive_request(objective):
        return
    scope = scoped_condition(objective)
    if scope and not restricted:
        raise ValueError("The requested condition needs verification for every record")
    if restricted and not category and not scope:
        raise ValueError("An unfiltered inventory cannot be reduced by a classification proposal")
    # A compound request can miss simple category routing. Requested columns
    # must occur in the observed headers, not in model-supplied field aliases.
    match = _FIELDS.search(objective)
    if match:
        required = [re.sub(r"^(?:a|an|the|their)\s+", "", field.strip(), flags=re.I)
                    for field in re.split(r",|\band\b", match[1].rstrip(".?! "), flags=re.I) if field.strip()]
        if (not required or any(not any(same_label(field, h) for h in headers) for field in required)
                or len(headers) != len(projection)
                or any(not same_label(name, header) for name, header in zip(projection, headers))):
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


def scope_verdict(scope, row):
    """Check the exact condition against its own predicate or observed field.

    Absence of an exclusion is never evidence that the condition was met.
    An unsupported predicate or ambiguous geographical hierarchy is unresolved.
    """
    kind, target = scope
    if not target:
        return "unknown", ""
    assertions = {}
    fields = row.get("observed_columns", [])
    if not fields:
        fields = [("", s) for s in row.get("observed_excerpts", []) if s != row.get("identity")]
    for header, value in fields:
        label = " ".join(words(header))
        role = column_role(header)
        if value == row.get("identity") or role in {"tag", "identity"}:
            continue
        if kind in {"in", "within", "located in", "based in"}:
            if label in _LOCATION:
                assertions["match" if " ".join(words(value)) == target else "unknown"] = value
            elif role == "description":
                for loc in re.findall(r"(?:^|[.!?;]\s*)\s*(?:it is |this is |we are )?"
                                      r"(?:located|based|situated)\s+in\s+([^.!?;]+)", value, re.I):
                    assertions["match" if " ".join(words(loc)) == target else "unknown"] = value
        elif kind in _EXCLUDES:
            descriptive = role in {"description", "category"} or label in {"type", "model"}
            for verdict in _exclusion_assertions(value, target, row.get("identity"), descriptive):
                assertions[verdict] = value
    if len(assertions) != 1:
        return "unknown", ""
    return next(iter(assertions.items()))


def check_record_scope(objective, records):
    scope = scoped_condition(objective)
    if scope is None:
        return
    for row in records.values():
        if row.get("classification") != "match":
            continue
        if scope_verdict(scope, row)[0] != "match":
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
