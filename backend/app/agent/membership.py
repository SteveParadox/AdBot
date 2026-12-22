"""Typed, evidence-bound catalog membership, independent of any generative provider."""

from dataclasses import dataclass
import math
import os
import re

from .catalog_context import content_span, requested_phrase
from .classification import (
    _denied, _forms, _label, direct_assessment, identity_signals, literal_label_equal, membership_topic, opposite_label,
    safe_excerpt, same_label,
)
from .discourse import disputed_support, independent_statement
from .evidence_roles import has_denial, label_needs_review, secondary_role, status_only
from .membership_calibration import UNCERTAIN, distribution, log_odds, verdict
from .membership_rerank import Probes, corroborates
from .membership_signals import (
    Reading, dependent_offer, principal_offer, read, recipient_missing, separate_activity, supporting_claims,
)
from .offline_nli import COUNTER, LocalInference, Unavailable, installed
from .qualifiers import qualified_text
from .routing import literal_category, literal_tag, words


POLICY_VERSION = "membership-v17"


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
        "collection_kind": row.get("collection_kind"),
        "description": description if description and description in row["quote"] else "",
        "tags": [s for s in row.get("topics", []) if safe_excerpt(s, row["quote"])],
        "operation": "exact_label" if label else "exact_tag" if tag else "semantic",
        "requested_label": label or tag,
    }


def _article(phrase):
    return "an" if phrase[:1].casefold() in "aeiou" else "a"


def _kind(subject):
    # Only inflect a nominal head. A final word can also be the object
    # of a relative clause or a preposition.
    terms = subject.split()
    if (re.match(r"^(?:a|an|the) ", subject) or re.search(r" (?:i|we|you|that|which|who|whose) ", subject)
            or any(next_word.endswith(("ing", "ed")) and len(_forms(word)) > 1
                   for word, next_word in zip(terms, terms[1:]))):
        return subject
    head = re.split(r" (?:for|with|without|of|near|on|to|in|by|at|from) ", subject, maxsplit=1)[0]
    singular = min(_forms(head), key=lambda word: (len(word), word))
    return f"{_article(singular)} {singular}{subject[len(head):]}"


def role_claim(subject):
    """Use exactly the same question for scheduling and final assessment."""
    return f"This listing is for {_kind(subject)} itself."


def _support(model, premise, subject):
    # The scores are uncalibrated entailment signals, not correctness probabilities.
    example = model.score(premise, f"This is an example of {subject}.")
    offering = model.score(premise, f"This offering is {_kind(subject)}.")
    return example, offering


@dataclass(frozen=True)
class Review:
    subject: str
    evidence: str
    reading: Reading
    label_only: bool
    aligned_category: str = ""
    supporting: str = ""
    dependent: str = ""
    exclusion_only: bool = False
    confirmation_only: bool = False


def _label_only(description):
    """Set aside an empty placeholder, never a competing named class."""
    terms = words(description)
    return not terms or (len(terms) < 4 and terms[-1] in {"item", "product", "offering", "entry", "listing"})


def prepare(item):
    """Keep literal, explicit, contextual and insufficient evidence separate."""
    if any(not isinstance(item.get(k) or "", str)
           for k in ("label", "name", "subject", "description", "objective", "target_type", "record_type")):
        return _result(item)
    subject = " ".join((item.get("subject") or "").casefold().split())
    label, description, name = (item.get(field) or "" for field in ("label", "description", "name"))
    observed = "\n".join((name, label, description))
    if (not subject or len(subject) > 160 or not (label.strip() or description.strip()) or item.get("truncated")
            or len(label) > 160 or len(description) > 1400 or not safe_excerpt(label or description, observed)):
        return _result(item)
    if target := item.get("target_type"):
        actual = item.get("record_type")
        if not actual or not safe_excerpt(actual, actual):
            return _result(item)
        if not same_label(actual, target):
            return _result(item, "nonmatch", actual, "record_type")

    prose = qualified_text(description, subject, name=name)
    if prose is None or (description and not prose):
        return _result(item, method="conflict")
    if prose:
        prose = content_span(prose, subject, name, objective=item.get("objective") or "")
    if prose != description:
        description = prose
        item = dict(item, description=description)
        observed = "\n".join((name, label, description))
    row = {"name": name, "category": label, "quote": observed, "description": description,
           "collection_kind": item.get("collection_kind")}
    positive, negative, other, ambiguous = (
        identity_signals(row, subject) if description else (None, None, False, False)
    )
    reading = read(item, subject)
    denied = has_denial(description)
    if item.get("conflict") or ambiguous or (negative and (positive or other)):
        return _result(item, method="conflict")
    if opposite_label(label, subject):
        return _result(item, method="conflict")
    unresolved = reading.conflict or (reading.needs_detail and not reading.secondary)
    if ((unresolved or reading.secondary or reading.pending) and not (positive or negative or reading.excluded_audience)
            and len(description) <= 480 and not same_label(label, subject)):
        if unresolved and (current := separate_activity(description, subject, reading)):
            return Review(subject, description, reading, False, supporting=current, exclusion_only=True)
        if scoped := independent_statement(item, subject, reading):
            scoped_reading, statement, exclusions = scoped
            return Review(subject, description, scoped_reading, False, supporting=statement,
                          exclusion_only=exclusions, confirmation_only=not exclusions)
    if reading.conflict:
        return _result(item, method="conflict")
    if reading.excluded_audience:
        return _result(item, "nonmatch", description, "scope")
    if positive and (other or reading.secondary or reading.excluded or (denied and _denied(description, subject))):
        return _result(item, method="conflict")
    if reading.secondary:
        return _result(item, "nonmatch", description, "related_only")
    if reading.needs_detail or max(len(reading.audience), len(reading.requirement)) > 160:
        return _result(item)
    if negative or reading.excluded:
        return _result(item, "nonmatch", negative or description, "counterevidence")
    if not reading.features["scope_gap"]:
        if reading.explicit_offer:
            return _result(item, "match", description, "direct")
        explicit, quote = direct_assessment("semantic:" + subject, row)
        if explicit == "match" and quote and (
                positive or (not denied and quote == label and not label_needs_review(description, subject))):
            return _result(item, "match", quote, "direct")
    remaining = subject
    for relation, value in reading.conditions:
        if relation == "without":
            remaining = remaining.replace(f" without {value}", " ", 1)
    if has_denial(remaining) and not reading.features["assertion"]:
        return _result(item)
    if label and _label_only(description) and not denied:
        if reading.features["scope_gap"] or set(words(label)) < set(words(subject)):
            return _result(item)
        if has_denial(label) or status_only(label) or "?" in label:
            return _result(item)
        if secondary_role(label, subject):
            return _result(item, "nonmatch", label, "related_only")
        return Review(subject, label, reading, True)
    # The reverse frame must see the whole description. Never score a
    # prefix that could conceal a qualifier or exclusion.
    if not description.strip() or len(description) > 480:
        return _result(item)
    topic = membership_topic("semantic:" + subject, row)
    category = label if label and (same_label(label, subject) or same_label(label, topic)) else ""
    if category and other and not reading.features["assertion"]:
        return _result(item, method="conflict")
    separate = ""
    dependent = ""
    if not category and not any(reading.features[k] for k in ("scope_gap", "assertion", "denial", "limited_claim")):
        separate = supporting_claims(description, subject, other) or principal_offer(description, subject)
        if not separate:
            dependent = dependent_offer(description, subject)
    return Review(subject, description, reading, False, category, separate, dependent)


def _label_verdict(model, review):
    """A typed category without functional detail has a separate policy."""
    label = review.evidence
    premise = f"This is {_article(label)} {label}."
    example, offering = _support(model, premise, review.subject)
    if min(example, offering) >= .38 and math.sqrt(example * offering) >= .65:
        return "match"
    if max(example, offering) <= .10:
        return "nonmatch"
    return "unknown"


def _scope(model, review):
    description, reading = review.evidence, review.reading
    if reading.pending or reading.unbounded_distance:
        return "unknown"
    checks = [("This can be used without " if word == "without" else "It is near ") + value + "."
              for word, value in reading.conditions]
    if reading.requirement:
        if re.match(r"^(?:i|we|you|they|one) ", reading.requirement):
            checks.append(f"{reading.requirement.capitalize()} {review.subject}.")
        else:
            checks.append(f"They {reading.requirement}.")
    # In a request to carry out work for the speaker, verify who does
    # the work. A direct recipient inquiry tests eligibility instead.
    commissioned = reading.audience in {"me", "us"} and bool(re.search(r"\bto [\w'-]+ ", review.subject))
    if commissioned:
        checks.append("They perform the work for a customer.")
    elif reading.audience:
        checks.append(f"This offering is intended for {reading.audience}.")
    if not checks or len(checks) > 2:
        return "unknown"
    claim = checks[0]
    contradiction, support, _ = model.score(description, claim, COUNTER)
    if contradiction >= .95:
        return "nonmatch"
    if len(checks) == 2:
        # Two independent constraints consume the two available probes.
        # A strong claim about one must never make the other optional.
        against, applicable, _ = model.score(description, checks[1], COUNTER)
        if against >= .95:
            return "nonmatch"
        supported = min(support, applicable) >= .20 and support > contradiction and applicable > against
        return "match" if supported else "unknown"
    if support >= .20 and support > contradiction:
        return "match"
    # A description can establish applicability without explicitly naming
    # a beneficiary. Check it from a second angle when there is some
    # evidence of intent. Keep unrelated and contradictory claims out.
    if reading.audience and not commissioned and support >= .015:
        against, applicable, _ = model.score(description, f"This can serve {reading.audience}.", COUNTER)
        return "match" if applicable >= .50 and applicable > contradiction and against < .20 else "unknown"
    if reading.conditions and reading.conditions[0][0] == "near":
        claim = f"This takes place near {reading.conditions[0][1]}."
    if contradiction < .20 and model.score(description, claim) >= .80:
        return "match"
    return "unknown"


def _perspectives(subject):
    """Contrast the full request with a less modified noun and its focus.

    An initial attribute can be shared across different offerings. Retain
    the unmodified request for identity and use, and never infer membership
    from either of the shorter phrases alone.
    """
    phrase = re.split(r"\s+(?:of|for|by|from|in|with|without|near|on|to|and|or|at|that|which|who)\s+", subject, maxsplit=1)[0]
    noun = phrase.split()
    if len(noun) < 2:
        return subject, subject
    if len(noun) == 2:
        return subject, phrase
    return " ".join(subject.split()[1:]), " ".join(noun[1:-1])


def signals(model, review):
    """Six bounded probes plus at most two checks for one unresolved condition."""
    premise, subject = review.evidence, review.subject
    kind = _kind(subject)
    suffix, focus = _perspectives(subject)
    raw = {
        "offering": model.score(premise, f"This offering is {kind}."),
        "function": model.score(premise, f"You can use this as {kind}."),
    }
    for name, evidence, claim in (
        ("role", premise, role_claim(subject)),
        ("reverse", f"This is {kind}.", premise),
        ("suffix", premise, f"This listing is for {suffix}."),
        ("focus", premise, f"They provide {focus}."),
    ):
        scores = model.score(evidence, claim, COUNTER)
        for relation, score in zip(("contradiction", "entailment", "neutral"), scores, strict=True):
            raw[f"{name}_{relation}"] = score
    features = {**review.reading.features, **{k: log_odds(v) for k, v in raw.items()}}
    audience = "match"
    if review.exclusion_only:
        # The unresolved clause remains a veto for membership. Spend the
        # two optional probes on the independent activity instead of
        # asking a model to resolve the conflicting qualifier.
        audience = "unknown"
    elif features["scope_gap"]:
        audience = _scope(model, review)
        if audience == "unknown" and recipient_missing(premise, subject, review.reading.audience):
            features["missing_recipient"] = 1.
    supporting = review.supporting
    if review.dependent and (features["function"] < log_odds(.10) or max(features["function"], features["offering"]) < 0):
        supporting = review.dependent
    if supporting and (review.exclusion_only or not features["scope_gap"]):
        # Inspect either a separate functional claim or a primary offer
        # without an incidental reference. Neither can create a positive.
        features["detail_offering"] = log_odds(model.score(supporting, f"This offering is {kind}."))
        features["detail_function"] = log_odds(model.score(supporting, f"You can use this as {kind}."))
    category_support = False
    if (review.aligned_category and not features["scope_gap"] and not features["denial"]
            and not features["limited_claim"] and not features["promotional"]
            and features["offering"] >= 0 and features["role_contradiction"] < 0):
        # The full subject already has positive support. Check the observed
        # category independently against the unaugmented description. Never
        # put a tag or label in the premise to make it entail itself.
        label = review.aligned_category.casefold()
        category_support = model.score(premise, f"The category is {label}.") >= .5
    return features, audience, category_support


def _context_check(probes, review, features, scores, decision, objective):
    """Spend spare probes on the actual request in a multi-sentence record.

    The two readings of one description are correlated. Only a strong
    contradiction in both supports exclusion. A functional paraphrase
    requires support for the *entire* subject before either extra probe.
    """
    text = review.evidence
    if (not probes.remaining or review.exclusion_only or features["scope_gap"]
            or sum(len(words(part)) >= 4 for part in re.split(r"(?<=[.!?;])\s+", text)) < 2):
        return decision
    if decision != "match" and (
        probes.remaining < 2 or scores[1] >= UNCERTAIN or features["denial"] or features["limited_claim"]
        or review.reading.audience or review.reading.conditions or review.reading.requirement
        or _perspectives(review.subject)[1] != review.subject or features["focus_entailment"] < 0
    ):
        return decision
    phrase = requested_phrase(review.subject, objective)
    standalone = not re.search(r"[.!?;]", objective.rstrip(".!?; "))
    if not phrase or (decision == "match" and phrase == review.subject and standalone):
        # With no new requirement, a paraphrase of an answered question
        # adds no information about whether the scope was satisfied.
        return decision
    against, supports, _ = probes.score(text, f"They offer {phrase}.", COUNTER)
    if decision == "match" and against < .80:
        return decision
    if decision != "match" and (supports < .60 or against > .10):
        return decision
    if not probes.remaining:
        return "unknown"
    context = f"Customer request: {objective}\nListing: {text}"
    contrary, fulfills, _ = probes.score(context, "The customer can obtain what they are asking for here.", COUNTER)
    if decision == "match":
        return "nonmatch" if contrary >= .80 else "unknown"
    if fulfills >= .80 and contrary <= .10:
        return "match"
    return decision


def _semantic(item, model):
    review = prepare(item)
    if not isinstance(review, Review):
        return review
    if not model:
        return _result(item)
    if review.label_only:
        decision = _label_verdict(model, review)
        method = "category_entailment"
    else:
        probes = Probes(model)
        features, audience, category_support = signals(probes, review)
        if audience == "nonmatch":
            if review.confirmation_only:
                return _result(item)
            return _result(item, "nonmatch", review.evidence, "scope")
        scores = distribution(features)
        decision = verdict(features, scores, audience, category_support)
        if decision == "match" and disputed_support(item.get("name"), review, features, audience, category_support):
            return _result(item)
        method = "entailment" if decision == "match" else "different_offering"
        if decision != "match" and corroborates(probes, review, features, scores, audience, category_support,
                                                name=item.get("name")):
            decision, method = "match", "reranked_entailment"
        checked = _context_check(probes, review, features, scores, decision, item.get("objective") or "")
        if checked != decision:
            decision, method = checked, "request_entailment"
    # A failed attempt to verify a possible current offer beside another
    # proposal does not disprove it. Preserve the original uncertainty.
    if decision == "unknown" or (decision == "nonmatch" and review.confirmation_only):
        return _result(item)
    return _result(item, decision, review.evidence, method)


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
