"""Host-only checks. No candidate-defined answers, scores or acceptance flags."""

from __future__ import annotations

from collections import Counter, defaultdict
from math import ceil, sqrt
from pathlib import Path
from random import Random
from statistics import median

from ..frozen import parse

RULES = parse(Path(__file__).with_name("protocol.json").read_bytes())
LABELS = ("match", "nonmatch", "unknown")
ROLES = ("mandatory", "optional", "fields", "coverage")


def rate(n, d):
    return round(n / d, 6) if d else None


def ratio(n, d):
    if not 0 <= n <= d:
        raise ValueError("Invalid rate")
    if not d:
        return {"n": 0, "d": 0, "rate": None, "wilson95": None}
    p, z = n / d, 1.959964
    center, delta = p + z**2 / (2 * d), z * sqrt(p * (1 - p) / d + z**2 / (4 * d**2))
    return dict(n=n, d=d, rate=rate(n, d), wilson95=[
        round(max(0, (center - delta) / (1 + z**2 / d)), 6),
        round(min(1, (center + delta) / (1 + z**2 / d)), 6)])


def classes(matrix):
    by_class = {}
    for label in LABELS:
        right = matrix[label, label]
        actual = sum(v for (gold, _), v in matrix.items() if gold == label)
        emitted = sum(v for (_, pred), v in matrix.items() if pred == label)
        by_class[label] = dict(precision=ratio(right, emitted), recall=ratio(right, actual),
                               f1=rate(2 * right, emitted + actual) if actual else None)
    values = [c["f1"] for c in by_class.values()]
    return by_class, None if None in values else round(sum(values) / len(values), 6)


def span_indices(objective, spans):
    """Use exact character positions, then remove whitespace. No tokenization credit."""
    positions = set()
    for span in spans:
        if not isinstance(span, str) or not span.strip() or span not in objective:
            raise ValueError("Span absent")
        start = objective.index(span)
        positions.update(i for i in range(start, start + len(span)) if not objective[i].isspace())
    return positions


def roles(example, key, actual):
    results = {}
    for role in ROLES:
        target = key.get(role, [])
        proposed = actual.get("roles", {}).get(role, [])
        expected = span_indices(example["objective"], target)
        seen = span_indices(example["objective"], proposed)
        results[role] = dict(right=len(seen & expected), expected=len(expected), reported=len(seen),
                             invented=sorted(set(proposed) - set(target)),
                             missed=sorted(set(target) - set(proposed)))
    return results


def check(sample, key, response):
    """Passage IDs are indices into this *case*, never free-form model citations."""
    if sample["id"] != key["id"] or key["label"] not in LABELS:
        raise ValueError("Case order or label mismatch")
    observed = {x["id"] for x in sample["passages"]}
    wanted = set(key["evidence"])
    if (not wanted.issubset(observed) or len(observed) != len(sample["passages"])
            or (not wanted and key["label"] != "unknown")):
        raise ValueError("Bad reference attribution")
    actual = response.get("actual", {})
    if "error" in response:
        actual = {}
    label = actual.get("label", "error")
    cites = actual.get("evidence", [])
    if (label not in (*LABELS, "error") or not isinstance(cites, list)
            or any(type(i) is not int or not 0 <= i < len(sample["passages"]) for i in cites)
            or len(cites) != len(set(cites)) or type(actual.get("contradiction", False)) is not bool):
        raise ValueError("Malformed submission")
    refs = {sample["passages"][i]["id"] for i in cites}
    exact = label == key["label"]
    supported = exact and refs == wanted
    return dict(
        id=sample["id"], domain=key["domain"], flags=key["flags"], gold=key["label"],
        label=label, exact=exact, supported=supported, evidence=len(refs), required=len(wanted),
        correct_refs=len(refs & wanted) if exact else 0,
        contradiction=actual.get("contradiction", False), adverse=key["contradiction"],
        paraphrase=key["paraphrase"], counterfactual=key["counterfactual"],
        spans=roles(sample, key, actual) if any(key.get(k) for k in ROLES) else {},
        elapsed_us=response["elapsed_us"], method=actual.get("method", "error"))


def confusion(rows):
    return Counter((r["gold"], r["label"]) for r in rows)


def group_score(rows, name):
    groups = defaultdict(list)
    for r in rows:
        if r[name]:
            groups[r[name]].append(r)
    consistent = correct = both = 0
    for group in groups.values():
        if len(group) < 2 or (name == "counterfactual" and len(group) != 2):
            raise ValueError("Broken family")
        same = len({r["gold"] for r in group}) == 1
        if same != (name == "paraphrase"):
            raise ValueError("Broken direction")
        consistent += int(all(r["label"] != "error" for r in group) and
                          (len({r["label"] for r in group}) == 1) == same)
        correct += int(all(r["exact"] for r in group))
        both += int(all(r["supported"] for r in group))
    return {k: ratio(n, len(groups)) for k, n in dict(direction=consistent, labels=correct, evidenced=both).items()}


def interval(values):
    if not values:
        return None
    ordered = sorted(values)
    return [ordered[int(frac * (len(ordered) - 1))] for frac in (.025, .975)]


def bootstrap(domains, draws=None):
    """Resample whole domains with replacement. Never split related contrasts."""
    matrices = [confusion(domains[d]) for d in sorted(domains)]
    if len(matrices) < 2:
        return None
    rng, scores = Random(RULES["seed"]), []
    for _ in range(draws or RULES["bootstrap"]):
        table = Counter()
        for _ in matrices:
            table.update(rng.choice(matrices))
        f = [rate(2 * table[k, k], sum(v * ((x == k) + (y == k)) for (x, y), v in table.items()))
             if any(x == k and v for (x, _), v in table.items()) else None for k in LABELS]
        if None not in f:
            scores.append(round(sum(f) / 3, 6))
    return dict(used=len(scores), interval95=interval(scores))


def summary(rows):
    if not rows:
        raise ValueError("No measurements")
    table = confusion(rows)
    by_class, macro = classes(table)
    def metric(predicate, eligible=lambda r: True):
        part = [r for r in rows if eligible(r)]
        return ratio(sum(int(bool(predicate(r))) for r in part), len(part))

    def tagged(flag):
        return metric(lambda r: r["supported"], lambda r: flag in r["flags"])

    times = sorted(r["elapsed_us"] for r in rows)
    tp = sum(r["adverse"] and r["contradiction"] for r in rows)
    expected = sum(r["adverse"] for r in rows)
    predicted = sum(r["contradiction"] for r in rows)
    annotations = [r for r in rows if r["spans"]]
    spans = {}
    for role in ROLES if annotations else ():
        counts = Counter()
        for r in annotations:
            m = r["spans"][role]
            counts.update({k: m[k] for k in ("right", "reported", "expected")})
            counts["missing_spans"] += len(m["missed"])
            counts["extra_spans"] += len(m["invented"])
            counts["exact"] += int(not m["invented"] and not m["missed"] and r["label"] != "error")
        spans[role] = dict(counts, exact_cases=ratio(counts["exact"], len(annotations)),
                           precision=ratio(counts["right"], counts["reported"]),
                           recall=ratio(counts["right"], counts["expected"]))
    return dict(
        n=len(rows), confusion={k: {p: table[k, p] for p in (*LABELS, "error")} for k in LABELS},
        methods=Counter(r["method"] for r in rows), correct=metric(lambda r: r["exact"]),
        correct_with_evidence=metric(lambda r: r["supported"]),
        per_class=by_class, macro_f1=macro,
        contradiction=dict(tp=tp, expected=expected, reported=predicted, f1=rate(2*tp, expected+predicted) if expected else None),
        wrong_abstention=metric(lambda r: r["label"] == "unknown", lambda r: r["gold"] != "unknown"),
        appropriate_abstention=metric(lambda r: r["label"] == "unknown", lambda r: r["gold"] == "unknown"),
        unsupported_acceptance=metric(lambda r: not r["supported"], lambda r: r["label"] == "match"),
        coverage=metric(lambda r: r["label"] in LABELS[:2]),
        selective_risk=metric(lambda r: not r["supported"], lambda r: r["label"] in LABELS[:2]),
        evidence_precision=ratio(sum(r["correct_refs"] for r in rows), sum(r["evidence"] for r in rows)),
        evidence_recall=ratio(sum(r["correct_refs"] for r in rows), sum(r["required"] for r in rows)),
        attribution=tagged("attribution"), multi=tagged("multi"), hard_negative=tagged("hard_negative"),
        p50_us=median(times), p95_us=times[ceil(len(times) * .95) - 1], roles=spans)


def grade(samples, keys, rows, *, draws=None):
    judged = [check(*entry) for entry in zip(samples, keys, rows, strict=True)]
    domains = defaultdict(list)
    for item in judged:
        domains[item["domain"]].append(item)
    return {
        **summary(judged),
        "counterfactual": group_score(judged, "counterfactual"),
        "paraphrase": group_score(judged, "paraphrase"),
        "macro_f1_domain_bootstrap": bootstrap(domains, draws),
        "by_domain": {domain: summary(group) for domain, group in sorted(domains.items())},
    }, judged
