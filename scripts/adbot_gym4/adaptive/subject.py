"""Worker projection. It only receives the instruction, candidate and observed passages."""

import json
import os
import resource
import secrets
import sys
import time


def historical(case):
    from app.agent.directory import _classify
    from app.agent.routing import directory_intent

    objective = case["objective"]
    entity = directory_intent(objective, {})
    # Unlike Gym4's subject-assisted task, the product is not told the category.
    routed = entity is not None
    if not entity:
        # Score an actual row decision even if the complete offline API could not admit it.
        entity = "semantic:" + objective
    descriptions = [p["text"] for p in case["passages"]]
    row = dict(
        name=case["entity"],
        description="\n".join(descriptions),
        category="",
        topics=[],
        quote="\n".join([case["entity"], *descriptions]),
    )
    try:
        from app.agent.membership import interpret
    except ModuleNotFoundError as exc:
        if exc.name != "app.agent.membership":
            raise
        prediction, quote = _classify(entity, row)
    else:
        prediction, quote = _classify(
            entity, row, goal=interpret(objective, entity.removeprefix("semantic:"))
        )
    sources = [i for i, text in enumerate(descriptions) if quote and quote in text]
    return dict(
        label="nonmatch" if prediction == "excluded" else prediction,
        evidence=sources,
        method="directory" if routed else "unrouted_full_instruction",
    )


def evaluate(case, arm):
    if arm in ("A", "B"):
        return historical(case)
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request(case["objective"])
    if arm == "C":
        # Measure decomposition independently. Keep the historical row predicate
        # to isolate the effect of passing just the target. A positive row still
        # cannot complete an objective with additional unverified requirements.
        result = historical(dict(case, objective=spec.target or case["objective"]))
        if spec.clarification or (len(spec.atoms) > 1 and result["label"] == "match"):
            result.update(label="unknown", evidence=[])
        return dict(result, roles=spec.roles(), method="bound_subject")
    if arm in ("D", "E", "F", "H", "shallow", "deep", "adaptive"):
        from app.agent.adaptive.evidence import Passage, assess, verify
        from app.agent.adaptive.logic import Status

        observations = [Passage(**p) for p in case["passages"]]
        ids = [p.reference for p in observations]
        metadata = {}

        def label(status):
            return {Status.SUPPORTED: "match", Status.CONTRADICTED: "nonmatch"}.get(
                status, "unknown"
            )

        if arm in ("D", "shallow"):
            decision = assess(spec, case["entity"], observations, now=0)
            if not verify(spec, case["entity"], observations, decision, now=0):
                raise ValueError("Rejected observation binding")
        elif arm in ("H", "adaptive"):
            from app.agent.adaptive.reasoning import resolve, validated

            routed = resolve(spec, case["entity"], observations, now=0)
            if not validated(spec, case["entity"], observations, routed, now=0):
                raise ValueError("Rejected routed observation")
            decision = routed.decision
            review_data = routed.summary()
            metadata = dict(
                level=routed.level,
                selection=routed.reason,
                controls=len(review_data["controls"]),
                checks=review_data["checks"],
                objections=len(review_data["objections"]),
                seeking=len(review_data["seek"]),
                unverified=len(decision.gaps),
            )
        else:
            from app.agent.adaptive.adjudication import review, verify_review

            scope = dict(now=0, counterfactual=arm in ("F", "deep"))
            if arm == "deep":
                scope["force_challenge"] = True
            read = review(spec, case["entity"], observations, **scope)
            if not verify_review(spec, case["entity"], observations, read, **scope):
                raise ValueError("Rejected review binding")
            decision = read.decision
            metadata = dict(
                critic=label(read.initial.initial.status),
                critic_evidence=[ids.index(i) for i in read.initial.initial.citations],
                objections=len(read.initial.objections),
                checks=len(read.checks),
                controls=len(read.controls),
                unstable=sum(c.expected != c.observed for c in read.controls),
                seeking=len(read.seek),
                unverified=len(decision.gaps),
            )
        return dict(
            **metadata,
            label=label(decision.status),
            evidence=[ids.index(i) for i in decision.citations],
            contradiction=decision.status in (Status.CONFLICT, Status.CONTRADICTED),
            roles=spec.roles(),
            method=decision.method,
        )
    raise ValueError("Unsupported intervention")


def execute(request):
    rows = []
    for case in request["cases"]:
        start = time.perf_counter_ns()
        try:
            item = dict(actual=evaluate(case, request["arm"]))
        except Exception as exc:
            item = dict(error=type(exc).__name__)
        rows.append(dict(item, elapsed_us=(time.perf_counter_ns() - start) // 1000))
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return dict(
        rows=rows,
        python=sys.version.split()[0],
        max_rss_kib=usage.ru_maxrss,
        user=usage.ru_utime,
        system=usage.ru_stime,
    )


if __name__ == "__main__":
    sys.path[:0] = sys.argv[1:] or ["/submission", "/libs"]
    os.environ.update(
        ADBOT_API_KEYS=secrets.token_hex(32),
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_REDIS_URL="",
        ADBOT_DATABASE_URL="sqlite:///:memory:",
        ADBOT_MEMORY_ENABLED="false",
    )
    pipe = os.dup(1)
    os.dup2(2, 1)
    result = execute(json.load(sys.stdin))
    with os.fdopen(pipe, "wb") as dest:
        dest.write(json.dumps(result, allow_nan=False).encode())
