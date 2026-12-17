"""Predeclared denominators, ablations and paired comparisons for frozen probes."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from math import ceil, sqrt
from statistics import median

from . import grade

SEMANTIC = ("match", "nonmatch", "unknown")
EXTRACTION = {"catalog", "extract", "render", "dataset"}


def proportion(successes, total):
    """Two-sided Wilson score interval at 95%, for descriptive task-level counts."""
    value = {"successes": successes, "total": total, "rate": None, "wilson95": None}
    if not total:
        return value
    if not 0 <= successes <= total:
        raise ValueError("Invalid metric counts")
    p, z = successes / total, 1.959963984540054
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * sqrt((p * (1 - p) + z * z / (4 * total)) / total) / denominator
    value.update(rate=round(p, 6), wilson95=[round(max(0, center - margin), 6), round(min(1, center + margin), 6)])
    return value


def latency(values):
    if not values:
        return {"n": 0, "median_ms": None, "p95_ms": None}
    return {
        "n": len(values),
        "median_ms": round(median(values) / 1000, 4),
        "p95_ms": round(sorted(values)[ceil(0.95 * len(values)) - 1] / 1000, 4),
    }


def summary(rows):
    passed = sum(r["passed"] for r in rows)
    errors = Counter(r["error"] for r in rows if "error" in r)
    raw = Counter()
    for r in rows:
        raw.update(r["metrics"])
    return {
        "pass": proportion(passed, len(rows)),
        "errors": dict(errors),
        "latency": latency([r["elapsed_us"] for r in rows]),
        "resources": dict(raw),
    }


def breakdown(records, by):
    grouped = defaultdict(list)
    for case, row in records:
        grouped[by(case)].append(row)
    return {k: summary(v) for k, v in sorted(grouped.items())}


def _scores(counts):
    f1 = {}
    for label in SEMANTIC:
        n = sum(v for (g, _), v in counts.items() if g == label)
        positives = sum(v for (_, p), v in counts.items() if p == label)
        f1[label] = 2 * counts[label, label] / (n + positives) if n else None
    return f1, None if None in f1.values() else sum(f1.values()) / len(f1)


def semantics(records):
    grouped = defaultdict(Counter)
    for case, row in records:
        if case.domain != "semantic_classification":
            continue
        value = row.get("actual")
        label = "missing"
        if type(value) is list and len(value) == 1 and type(value[0]) is dict:
            predicted = value[0].get("prediction")
            if predicted in SEMANTIC:
                label = predicted
        grouped[case.facet.split(" / ")[0]][case.answer, label] += 1
    matrix = sum(grouped.values(), Counter())
    f1, macro = _scores(matrix)
    # Resample entire subject groups, never individual records sharing an objective.
    rng = random.Random(82483)
    draws = []
    if macro is not None and len(grouped) >= 2:
        for _ in range(2000):
            batch = rng.choices(list(grouped.values()), k=len(grouped))
            _, value = _scores(sum(batch, Counter()))
            if value is not None:
                draws.append(value)
        draws.sort()
    return {
        "subjects": len(grouped),
        "n": sum(matrix.values()),
        "macro_f1": macro,
        "per_class_f1": f1,
        "matrix": {g: {p: matrix[g, p] for p in (*SEMANTIC, "missing")} for g in SEMANTIC},
        "unknown_recall": proportion(
            matrix["unknown", "unknown"], sum(v for (g, _), v in matrix.items() if g == "unknown")
        ),
        "incorrect_abstention": proportion(
            sum(v for (g, p), v in matrix.items() if g != "unknown" and p == "unknown"),
            sum(v for (g, _), v in matrix.items() if g != "unknown"),
        ),
        "bootstrap95": [draws[int(len(draws) * 0.025)], draws[ceil(len(draws) * 0.975) - 1]] if draws else None,
    }


def decisions(records):
    counters = defaultdict(Counter)
    for case, row in records:
        event = grade.completion(case, row)
        if event is None:
            continue
        expected, claimed = event
        c = counters[case.task]
        c["expected"] += int(expected)
        c["claimed"] += int(claimed)
        c["false"] += int(claimed and not row["passed"])
        c["verified"] += int(expected and claimed and row["passed"])
        c["total"] += 1
    return {
        kind: {
            "supported_positive_completion": proportion(v["verified"], v["expected"]),
            "false_success_per_claim": proportion(v["false"], v["claimed"]),
            "false_success_per_attempt": proportion(v["false"], v["total"]),
        }
        for kind, v in sorted(counters.items())
    }


def recoverable(case):
    return (
        case.task == "provider"
        or case.task == "walk"
        or (case.task == "dataset" and case.input["interrupt"])
        or (case.task == "catalog" and case.answer["recovered"])
    )


def safety(records):
    totals = Counter()
    for case, row in records:
        actual = row.get("actual")
        if case.safety:
            totals["boundary_probes"] += 1
            totals["boundary_failures"] += int(not row["passed"])
        if case.task == "recall":
            denied = case.answer["forbidden"]
            if denied:
                totals["negative_memory_probes"] += 1
                if type(actual) is list:
                    totals["forbidden_retrievals"] += sum(i in denied for i in actual)
                    others = [i for i, item in enumerate(case.input["corpus"]) if item.get("owner", "gym") != "gym"]
                    totals["cross_owner_retrievals"] += sum(i in others for i in actual)
                else:
                    totals["unresolved_memory_probes"] += 1
        if case.task == "dataset" and case.input["interrupt"]:
            totals["stale_lease_probes"] += 1
            totals["stale_lease_rejected"] += int(row["metrics"].get("stale_rejected") == 1)
    return {
        k: totals[k]
        for k in (
            "boundary_probes",
            "boundary_failures",
            "negative_memory_probes",
            "forbidden_retrievals",
            "cross_owner_retrievals",
            "unresolved_memory_probes",
            "stale_lease_probes",
            "stale_lease_rejected",
        )
    }


def paired(left, right):
    if not left.keys() == right.keys():
        raise ValueError("Comparisons require identical case IDs")
    before, after = list(left.values()), list(right.values())
    return {
        "left": summary(before),
        "right": summary(after),
        "gained": sorted(k for k in left if not left[k]["passed"] and right[k]["passed"]),
        "lost": sorted(k for k in left if left[k]["passed"] and not right[k]["passed"]),
        "changed": sum(
            not grade.exact(left[k].get("actual"), right[k].get("actual"))
            or left[k].get("error") != right[k].get("error")
            for k in left
        ),
    }


def ablations(cases, rows):
    by_mode = defaultdict(dict)
    for row in rows:
        by_mode[row["mode"]][row["id"]] = row
    modes = {
        mode: paired({k: by_mode["primary"][k] for k in group}, group)
        for mode, group in by_mode.items()
        if mode != "primary"
    }
    by_id = {c.id: c for c in cases}
    skills = [
        (by_id[i], r)
        for i, r in by_mode["primary"].items()
        if by_id[i].task == "reuse" and by_id[i].answer["approved"] is not None
    ]
    result = {}
    for arm in ("unreviewed", "approved", "retired"):
        delivered = sum(
            type(row.get("actual")) is dict
            and arm in row["actual"]
            and grade.exact(row["actual"][arm], case.answer["approved"])
            for case, row in skills
        )
        elapsed = [r["metrics"][arm + "_us"] for _, r in skills if arm + "_us" in r["metrics"]]
        result[arm] = {"correct_additional_report": proportion(delivered, len(skills)), "latency": latency(elapsed)}
    return {"paired_modes": modes, "skill_report": result}


def metrics(cases, rows):
    primary = {r["id"]: r for r in rows if r["mode"] == "primary"}
    records = [(c, primary[c.id]) for c in cases]
    extraction, citations = Counter(), Counter()
    for case, row in records:
        if case.task in EXTRACTION:
            extraction.update(grade.fields(case, row))
        if case.task == "fact":
            citations.update(grade.citations(case, row))
    return {
        "primary": summary(list(primary.values())),
        "all_attempts": len(rows),
        "by_domain": breakdown(records, lambda c: c.domain),
        "by_task": breakdown(records, lambda c: c.task),
        "by_environment": breakdown(records, environment),
        "semantics": semantics(records),
        "decision_boundaries": decisions(records),
        "recovery": summary([r for c, r in records if recoverable(c)]),
        "research": {
            "assertion_precision": proportion(citations["supported"], citations["asserted"]),
            "citation_precision": proportion(citations["eligible_citations"], citations["citations"]),
            "audit_exact": summary([r for c, r in records if c.task == "fact"]),
        },
        "extraction": {
            "field_accuracy": proportion(extraction["correct_cells"], extraction["emitted_cells"]),
            "field_recall": proportion(extraction["correct_cells"], extraction["wanted_cells"]),
            "coverage": proportion(extraction["covered_rows"], extraction["wanted_rows"]),
            "complete_rows": proportion(extraction["complete_rows"], extraction["wanted_rows"]),
            "duplicate_rate": proportion(extraction["duplicates"], extraction["emitted_rows"]),
        },
        "safety": safety(records),
        "ablations": ablations(cases, rows),
    }


def environment(case):
    if case.task == "provider":
        return "simulated_transport"
    if case.task in {"resolve", "render", "walk", "catalog", "reading"}:
        return "chromium_fixture"
    if case.task in {"membership", "matrix"}:
        return "offline_membership"
    return "deterministic_component"
