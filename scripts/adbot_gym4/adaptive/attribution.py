"""Development-only error localization under two disclosure levels, same budget.

The public controls always carry the same full reference set in the host. No
identifier or reference judgment crosses the projection boundary. This
diagnostic supplements pinned, clean worker runs. Never pass a final split.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import resource
from time import perf_counter_ns

from ..frozen import canonical
from .grade import RULES, grade
from .scope import prepare
from .trial import project


def decision(case):
    from app.agent.adaptive.evidence import Passage, assess, verify
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.requirements import compile_request

    try:
        definition = compile_request(case["objective"])
    except ValueError:
        return {"error": "request"}, {"stage": "interpretation", "selected": []}
    entity = case["entity"]
    passages = [Passage(**p) for p in case["passages"]]
    ids = [p.reference for p in passages]
    selected = [i for i, item in enumerate(passages) if not item.obstacle(entity, 0)]
    result = assess(definition, entity, passages, now=0)
    mapped = {Status.SUPPORTED: "match", Status.CONTRADICTED: "nonmatch"}.get(
        result.status, "unknown"
    )
    actual = dict(
        label=mapped,
        evidence=[ids.index(ref) for ref in result.citations],
        contradiction=result.status in (Status.CONTRADICTED, Status.CONFLICT),
        roles=definition.roles(),
        method=result.method,
    )
    diagnostics = dict(
        stage="scope" if definition.clarification else "inference",
        selected=selected,
        reasons=result.reasons,
        states=[n.status.value for n in result.findings],
    )
    if not verify(definition, entity, passages, result, now=0):
        return {"error": "rejected"}, dict(diagnostics, stage="validation")
    return {"actual": actual}, diagnostics


def failure(sample, key, details, visible, scored):
    if scored["supported"]:
        return "right_with_evidence"
    if details["stage"] in {"interpretation", "scope"}:
        return details["stage"]
    required = {
        i for i, p in enumerate(sample["passages"]) if p["id"] in key["evidence"]
    }
    if not required.issubset(range(visible)):
        return "before_disclosure"
    if not required.issubset(details["selected"]):
        return "attribution_filter"
    if details["stage"] == "validation":
        return "validation"
    return "reference_selection" if scored["exact"] else "inference"


def measure(split):
    (cases, keys), manifest = prepare(split)
    rows = {"first": [], "full": []}
    logs = {"first": [], "full": []}
    budget = RULES["limits"]["semantic"]
    for idx, sample in enumerate(cases):
        data = project(sample)
        # Alternate order, never share an entity cache.
        for arm in tuple(rows) if idx % 2 else reversed(tuple(rows)):
            visible = data["passages"][:1] if arm == "first" else data["passages"]
            start = perf_counter_ns()
            answer, info = decision({**data, "passages": visible})
            duration = (perf_counter_ns() - start) // 1000
            rows[arm].append(dict(answer, elapsed_us=duration))
            logs[arm].append(
                dict(
                    info,
                    visible=len(visible),
                    characters=sum(len(x["text"]) for x in visible),
                )
            )
    scores = {}
    for arm, predictions in rows.items():
        result, checks = grade(cases, keys, predictions)
        reasons = Counter()
        for sample, key, info, check in zip(
            cases, keys, logs[arm], checks, strict=True
        ):
            where = failure(sample, key, info, info["visible"], check)
            reasons[where] += 1
            info.update(
                failure=where,
                id=sample["id"],
                label=check["label"],
                correct=check["exact"],
                supported=check["supported"],
            )
        scores[arm] = dict(
            report=result,
            stage_counts=reasons,
            reads=sum(before_case["visible"] for before_case in logs[arm]),
            characters=sum(before_case["characters"] for before_case in logs[arm]),
            cases=logs[arm],
        )
    deltas = {}
    for name in ("correct", "supported"):
        before, after = logs["first"], logs["full"]
        deltas[name] = dict(
            corrected=sum(
                not before_case[name] and after_case[name]
                for before_case, after_case in zip(before, after, strict=True)
            ),
            regressed=sum(
                before_case[name] and not after_case[name]
                for before_case, after_case in zip(before, after, strict=True)
            ),
        )
    return dict(
        dataset=manifest,
        budget=budget,
        model_calls=0,
        tokens=0,
        cost=0,
        scores=scores,
        deltas=deltas,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    from app.agent import adaptive

    files = sorted(Path(adaptive.__file__).parent.glob("*"))
    version = {
        f.name: sha256(f.read_bytes()).hexdigest()
        for f in files
        if f.suffix in (".json", ".py")
    }
    report = {name: measure(name) for name in ("phase2", "language")}
    use = resource.getrusage(resource.RUSAGE_SELF)
    output = dict(
        revisions=version,
        panels=report,
        max_rss_kib=use.ru_maxrss,
        user=use.ru_utime,
        system=use.ru_stime,
    )
    args.out.write_bytes(canonical(output) + b"\n")
    for name, entry in report.items():
        for arm, x in entry["scores"].items():
            print(
                name,
                arm,
                x["report"]["correct"]["n"],
                x["report"]["macro_f1"],
                dict(x["stage_counts"]),
            )
        print(name, entry["deltas"])


if __name__ == "__main__":
    main()
