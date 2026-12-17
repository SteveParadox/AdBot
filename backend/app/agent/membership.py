"""Typed, evidence-bound catalog membership, independent of any generative provider."""

import math
import os
import re

from .classification import _forms, _identity, _label, direct_assessment, literal_label_equal, safe_excerpt, same_label
from .evidence_roles import has_denial, incompatible_head, relationship, status_only
from .offline_nli import COUNTER, LocalInference, Unavailable, installed
from .routing import literal_category, literal_tag, words


def _result(item, verdict="unknown", evidence="", method="insufficient"):
    return {"id": item.get("id"), "prediction": verdict, "evidence": evidence, "method": method}


def _metadata(item, operation):
    target = item.get("requested_label")
    observed = [item.get("label")] if operation == "exact_label" else item.get("tags")
    if (not isinstance(target, str) or not target.strip() or not isinstance(observed, list)
            or not observed or not all(isinstance(s, str) and s.strip() for s in observed)):
        return _result(item)
    match = next((s for s in observed if literal_label_equal(s, target)), None)
    return _result(item, "match" if match else "nonmatch", match or observed[0], operation)


def observed_item(entity, objective, row):
    """Only send observed, separately typed fields to the local assessor."""
    description = row.get("description", "")
    tag = literal_tag(entity)
    label = literal_category(entity)
    return {
        "id": row["id"], "objective": objective, "subject": entity.removeprefix("semantic:"),
        "name": row["name"], "label": _label(row),
        "description": description if description and description in row["quote"] else "",
        "tags": [s for s in row.get("topics", []) if safe_excerpt(s, row["quote"])],
        "operation": "exact_label" if label else "exact_tag" if tag else "semantic",
        "requested_label": label or tag,
    }


def _article(phrase):
    return "an" if phrase[:1].casefold() in "aeiou" else "a"


def _support(model, premise, subject):
    # The scores are uncalibrated entailment signals, not correctness probabilities.
    singular = min(_forms(subject), key=lambda word: (len(word), word))
    example = model.score(premise, f"This is an example of {subject}.")
    offering = model.score(premise, f"This offering is {_article(singular)} {singular}.")
    return example, offering


def _contains_phrase(description, subject):
    return any(re.search(rf"(?<![\w+#-]){re.escape(form)}(?![\w+#-])", description, re.I)
               for form in _forms(subject))


def _other_object(text, subject):
    """A named object of a preposition need not be what the listing offers."""
    for form in _forms(subject):
        if re.search(rf"\b(?:for|from|alongside|next to|used with|about|into)\s+"
                     rf"(?:(?:a|an|any|your|the|our|other|existing|third-party)\s+)*"
                     rf"{re.escape(form)}(?![\w+#-])", text, re.I):
            return True
    return False


def _uncertainty(model, premise, subject):
    singular = min(_forms(subject), key=lambda word: (len(word), word))
    contradiction, _, neutral = model.score(
        premise, f"This listing is for {_article(singular)} {singular} itself.", COUNTER,
    )
    _, _, broad_neutral = model.score(premise, f"This is related to {subject}.", COUNTER)
    return contradiction, neutral, broad_neutral


def _unclear(text):
    return bool("?" in text or status_only(text) or re.search(
        r"\b(?:pending|unspecified|unknown|may be|might be|soon|future|coming|"
        r"plans? to|expected to|aims? to|aspir(?:e|es|ing)|details? on request)\b", text, re.I))


def _semantic(item, model):
    subject = " ".join(item.get("subject", "").casefold().split())
    label, description, name = (item.get(field) or "" for field in ("label", "description", "name"))
    observed = "\n".join((name, label, description))
    if (not subject or len(subject) > 160 or not (label or description) or item.get("truncated")
            or len(label) > 160 or len(description) > 1400 or not safe_excerpt(label or description, observed)):
        return _result(item)
    if target := item.get("target_type"):
        actual = item.get("record_type")
        if not actual:
            return _result(item)
        if not same_label(actual, target):
            return _result(item, "nonmatch", actual, "record_type")
    row = {"name": name, "category": label, "quote": observed, "description": description}
    positive, negative, other = _identity(row, subject)
    denied = has_denial(description)
    if (positive and (negative or denied or other)) or item.get("conflict"):
        return _result(item, method="conflict")
    role = relationship(description, subject)
    if not role and _other_object(description, subject):
        role = "incidental_object"
    if role and not positive:
        return _result(item, "nonmatch", description, role)
    if label and relationship(label, subject) and not description:
        return _result(item, "nonmatch", label, "related_only")
    explicit, quote = direct_assessment("semantic:" + subject, row)
    if explicit != "unknown" and quote and not _unclear(description) and not (explicit == "match" and denied):
        return _result(item, "match" if explicit == "match" else "nonmatch", quote, "direct")
    if incompatible_head(description, subject) and same_label(label, subject):
        return _result(item, method="conflict")
    if not model or _unclear(description):
        return _result(item)

    # A label cannot override the more specific account of what the offering does.
    # In the absence of such an account, use a visible category as a typed premise.
    generic = len(words(description)) < 4
    if label and generic and not denied:
        if set(words(label)) < set(words(subject)):
            return _result(item)
        if role := relationship(label, subject):
            return _result(item, "nonmatch", label, role)
        premise, evidence = f"This is {_article(label)} {label}.", label
    elif description:
        premise = evidence = description
    else:
        return _result(item)
    example, offering = _support(model, premise, subject)
    if denied and not (min(example, offering) > 0.90 and not negative and
                       not re.search(r"\b(?:not|no|cannot|never|unsupported)\b", description, re.I)):
        # A positive and a negative in different clauses warrant independent
        # inspection. One assertion cannot resolve its own contradiction.
        for part in re.split(r"(?<=[.!?])\s+|\s+(?:but|although|however)\s+", description)[:3]:
            if not has_denial(part) and len(words(part)) >= 3:
                if _contains_phrase(part, subject) or max(_support(model, part, subject)) >= 0.38:
                    return _result(item, method="conflict")
        if negative or same_label(label, subject):
            return _result(item, method="conflict")
        if min(example, offering) > 0.85:
            return _result(item)
        if _uncertainty(model, description, subject)[1] > 0.8:
            return _result(item)
        return _result(item, "nonmatch", description, "counterevidence")
    if has_denial(subject) and not _contains_phrase(description, subject):
        return _result(item)
    # Require agreement between two framings. Ambiguous pair scores receive
    # an independent three-way check instead of treating low entailment as denial.
    joint = math.sqrt(example * offering)
    if joint >= 0.65 and min(example, offering) >= 0.38:
        return _result(item, "match", evidence, "entailment")
    if evidence == label and max(example, offering) <= 0.10:
        return _result(item, "nonmatch", evidence, "different_category")
    contradicts, neutral, broad_neutral = _uncertainty(model, premise, subject)
    if broad_neutral >= 0.75 and (neutral >= 0.50 or joint < 0.20):
        return _result(item)
    if joint >= 0.35 and min(example, offering) >= 0.20 and contradicts < 0.8:
        return _result(item, "match", evidence, "entailment")
    if re.search(r"\b(?:and|plus|also)\b", description, re.I) and broad_neutral <= 0.5:
        # A co-offered service need not be the first item in a list.
        co_offered = model.score(f"What is for sale? {description}", f"They offer {subject}.")
        if co_offered >= 0.90 and (_contains_phrase(description, subject) or
                                  (contradicts < 0.5 and max(example, offering) >= 0.20)):
            return _result(item, "match", description, "co_offering")
    if same_label(label, subject) or _contains_phrase(description, subject):
        return _result(item)
    if max(example, offering) <= 0.25 and contradicts >= 0.65 and broad_neutral < 0.75:
        return _result(item, "nonmatch", evidence, "different_offering")
    return _result(item)


def evaluate(items, *, model=None, use_installed=True):
    """Bounded batch interface. Never return a verdict without source-local support."""
    if len(items) > 64:
        raise ValueError("At most 64 observed records per classification batch")
    if model is None and use_installed and os.getenv("ADBOT_OFFLINE_SEMANTICS") != "disabled" and installed():
        model = LocalInference(512, 180)
    results = []
    for item in items:
        operation = item.get("operation", "semantic")
        try:
            if operation in {"exact_label", "exact_tag"}:
                result = _metadata(item, operation)
            elif operation == "semantic":
                result = _semantic(item, model)
            else:
                result = _result(item)
        except Unavailable:
            model.usage["unavailable"] += 1
            result = _result(item, method="unavailable")
        results.append(result)
    return results
