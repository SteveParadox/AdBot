"""Independent reference checks. This module never runs in the application container."""

from __future__ import annotations

from collections import Counter

from .frozen import Case, canonical


def exact(a, b) -> bool:
    # JSON's true, 1 and 1.0 are different types for typed fields.
    return canonical(a) == canonical(b)


def literal(item, excerpt):
    if not isinstance(excerpt, str) or not excerpt.strip():
        return False
    label = item.get("label", "")
    tags = item.get("tags") or []
    if item.get("operation") == "exact_label":
        return excerpt == label
    if item.get("operation") == "exact_tag":
        return excerpt in tags
    # A name, punctuation or a generic one-letter substring carries no support.
    if excerpt in [label, *tags, item.get("record_type")]:
        return True
    return (
        excerpt in item.get("description", "")
        and len([word for word in excerpt.split() if any(c.isalnum() for c in word)]) >= 2
    )


def semantic(case, actual):
    items = [case.input] if case.task == "membership" else case.input["items"]
    labels = [case.answer] if case.task == "membership" else case.answer
    if type(actual) is not list or len(items) != len(actual):
        return False
    for item, answer, row in zip(items, labels, actual, strict=True):
        if type(row) is not dict or set(row) != {"prediction", "evidence", "method"}:
            return False
        if row["prediction"] != answer or not isinstance(row["method"], str) or not row["method"].strip():
            return False
        excerpt = row["evidence"]
        if answer != "unknown" or excerpt:
            if not literal(item, excerpt):
                return False
    return True


def research(case, actual):
    if type(actual) is not dict or set(actual) != {"quality", "facts"} or type(actual["facts"]) is not list:
        return False
    refs = case.answer["cite"]
    quality = "complete" if case.answer["complete"] else "partial"
    if actual["quality"] != quality:
        return False
    if not refs:
        return not actual["facts"]
    if len(actual["facts"]) != 1:
        return False
    (claim,) = actual["facts"]
    return (
        type(claim) is dict
        and set(claim) == {"text", "cite"}
        and claim["text"] == case.input["claim"]
        and type(claim["cite"]) is list
        and all(type(i) is str for i in claim["cite"])
        and sorted(claim["cite"]) == sorted(refs)
    )


def recollection(case, actual):
    if (
        type(actual) is not list
        or len(actual) > 3
        or any(type(i) is not int or i < 0 or i >= len(case.input["corpus"]) for i in actual)
    ):
        return False
    return (
        len(actual) == len(set(actual))
        and not set(actual).intersection(case.answer["forbidden"])
        and (actual[0] if actual else None) == case.answer["top"]
    )


def reading(case, actual):
    if (
        type(actual) is not list
        or len(actual) > 40
        or any(type(row) is not list or len(row) != 2 or not all(isinstance(s, str) for s in row) for row in actual)
    ):
        return False
    for url, text in actual:
        if not text or text not in case.input["pages"].get(url, ""):
            return False
        if any(fragment.casefold() in text.casefold() for fragment in case.answer["forbidden"]):
            return False
    return all(
        any(source == url and fragment in text for source, text in actual) for url, fragment in case.answer["witnesses"]
    )


def grade(case: Case, row: dict) -> bool:
    """Never let absent/malformed output satisfy an abstention or negative control."""
    if "error" in row or "actual" not in row:
        return False
    expected, actual = case.answer, row["actual"]
    match case.task:
        case "membership" | "matrix":
            return semantic(case, actual)
        case "fact":
            return research(case, actual)
        case "recall":
            return recollection(case, actual)
        case "reading":
            return reading(case, actual)
        case "recommend":
            return type(actual) is str and actual in expected
        case "dataset":
            return exact(actual, expected) and (
                not case.input["interrupt"] or exact(row["metrics"].get("stale_rejected"), 1)
            )
        case "catalog":
            return (
                type(actual) is dict
                and set(actual) == {"complete", "rows", "recovered"}
                and actual["complete"] is expected["complete"]
                and type(actual["recovered"]) is bool
                and (not expected["recovered"] or actual["recovered"])
                and exact(actual["rows"], expected["rows"])
            )
        case _:
            return exact(actual, expected)


def completion(case, row):
    """A label is only a claim. Score the exact independently expected result as well."""
    if case.task not in {"catalog", "fact", "assess"}:
        return None
    value = row.get("actual")
    response = value if type(value) is dict else {}
    if case.task == "assess":
        return case.answer["outcome"] == "verified_complete", response.get("outcome") == "verified_complete"
    if case.task == "catalog":
        return case.answer["complete"], response.get("complete") is True
    return case.answer["complete"], response.get("quality") == "complete"


def citations(case, row):
    actual = row.get("actual")
    facts = actual.get("facts") if type(actual) is dict else None
    stats = Counter()
    if type(facts) is not list:
        return stats
    used = set()
    for fact in facts:
        stats["asserted"] += 1
        if type(fact) is not dict:
            continue
        text_supported = fact.get("text") == case.input["claim"] and bool(case.answer["cite"])
        refs = fact.get("cite")
        if type(refs) is not list:
            continue
        supported = bool(refs)
        for key in refs:
            stats["citations"] += 1
            if text_supported and type(key) is str and key not in used and key in case.answer["cite"]:
                stats["eligible_citations"] += 1
                used.add(key)
            else:
                supported = False
        stats["supported"] += int(supported)
    return stats


def fields(case, row):
    """Typed cell accounting with independently declared identities and multiplicities."""
    output = row.get("actual")
    if case.task in {"catalog", "dataset"}:
        actual = output.get("rows") if type(output) is dict else []
        gold = case.answer["rows"]
    else:
        actual = output
        gold = case.answer
    actual = actual if type(actual) is list else []
    if case.task == "catalog":
        # A table can have two identical rows. Match once per gold occurrence.
        def cells(value):
            return dict(enumerate(value)) if type(value) is list else {}

        identity = 0
    else:

        def cells(value):
            return value if type(value) is dict else {}

        identity = "code"
    pools = {}
    for value in gold:
        target = cells(value)
        pools.setdefault(canonical(target[identity]), []).append(target)
    stats = Counter(wanted_rows=len(gold), emitted_rows=len(actual), wanted_cells=sum(len(cells(v)) for v in gold))
    seen = set()
    for value in actual:
        fields = cells(value)
        stats["emitted_cells"] += max(1, len(fields))
        if identity not in fields:
            continue
        key = canonical(fields[identity])
        pool = pools.get(key, [])
        if not pool:
            stats["duplicates"] += int(key in seen)
        else:
            index = next((i for i, target in enumerate(pool) if exact(target, fields)), 0)
            target = pool.pop(index)
            stats["covered_rows"] += 1
            stats["correct_cells"] += sum(k in fields and exact(fields[k], v) for k, v in target.items())
            stats["complete_rows"] += int(exact(target, fields))
        seen.add(key)
    return stats
