"""Bind a versioned evaluator to an existing plan without acquiring capabilities."""

from .logic import Parent, fingerprint
from .requirements import check_proposal, compile_request
from .read_scope import restriction, listing_request


def bound(job, task):
    """Any marker requires stricter checks. Individual markers cannot authorize work."""

    def mapping(data):
        return data if isinstance(data, dict) else {}

    memory = mapping(getattr(task, "memory", None))
    plan = mapping(memory.get("planning"))
    spec = mapping(plan.get("specification"))
    options = mapping(getattr(task, "options", None))
    receipt = mapping(mapping(getattr(job, "execution_state", None)).get("objective_outcome"))
    return (
        "adaptive" in options
        or "adaptive" in spec
        or "evaluator" in spec
        or "evaluator_digest" in mapping(memory.get("directory"))
        or plan.get("route") == "adaptive"
        or mapping(memory.get("execution_route")).get("name") == "adaptive"
        or "evaluator_digest" in mapping(getattr(job, "snapshot", None))
        or "evaluator_digest" in receipt
        or "evaluator_digest" in mapping(getattr(task, "result", None))
    )


def revision(job, task):
    """Reference a previous immutable request. Evidence and grants never follow this link."""
    if not task.options.get("adaptive"):
        raise ValueError("Select a task with a versioned evaluator")
    prior = validate_scope(task.memory, job, task)
    return Parent(job=job.id, digest=prior.identity, revision=prior.revision).model_dump()


def specification(objective, criteria, options, domains):
    definition = compile_request(objective, criteria, parent=options.get("prior_evaluation"))
    return projection(definition, options, domains)


def projection(definition, options, domains):
    objective, criteria = definition.instruction, definition.criteria
    if (
        options.get("dataset_id")
        or options.get("dataset_query")
        or options.get("output_format") not in (None, "answer")
    ):
        raise ValueError("The adaptive inventory currently supports cited answers without dataset writes")
    evaluated = definition.serialize()
    limits = restriction((objective, *criteria)) or listing_request(definition)
    source = [definition.identity, list(domains), options.get("mode"), options.get("revision_of")]
    if options.get("adaptive_experience"):
        source.append({"prior_strategy": options.get("experience_scope")})
    if options.get("adaptive_learning"):
        source.append({"task_priority": options.get("learning_revision")})
    if options.get("adaptive_advice"):
        source.append({"local_ranking": options.get("advice_identity")})
    return {
        "objective": objective,
        "adaptive": True,
        "evaluator": evaluated,
        "source_hash": fingerprint(source),
        "instruction_clauses": list(dict.fromkeys([objective, *criteria])),
        "execution_intent": {
            "category": "adaptive",
            "quantifiers": evaluated["roles"]["coverage"],
            "target": definition.target,
        },
        "constraints": evaluated["roles"]["mandatory"],
        "success_criteria": list(criteria),
        "allowed_domains": list(domains),
        "quantity": (
            {"minimum": definition.minimum, "maximum": definition.maximum, "unit": "records"}
            if definition.minimum or definition.maximum
            else None
        ),
        "permissions": {"form_input": False, "read_search": False, "downloads": False},
        "output_format": "answer",
        "dataset_query": None,
        "ambiguities": (
            ([limits] if limits else [])
            + [
                {
                    "detail": problem.ask,
                    "category": "clarify",
                    "quote": (definition.nodes[problem.node].text[:500] if problem.node is not None else ""),
                }
                for problem in definition.issues
                if problem.ask
            ]
        )[:10],
    }


def _same_experience(options, snapshot):
    if "adaptive_experience" not in options:
        return "experience_scope" not in options and "experience_scope" not in snapshot
    scope = snapshot.get("experience_scope")
    return (
        options.get("adaptive_learning") is True and isinstance(scope, list) and len(scope) == 3
        and scope[0] in ("record", "consult") and scope[0] == options["adaptive_experience"]
        and isinstance(scope[1], str) and type(scope[2]) is int and scope[2] >= 1
        and fingerprint(scope) == fingerprint(options.get("experience_scope"))
    )


def validate_scope(memory, job, task):
    from dataclasses import asdict
    from ..routing import select_route

    options = task.options
    if (
        task.job_id != job.id
        or options.get("adaptive") is not True
        or (options.get("adaptive_advice") is True) != ("advice_identity" in job.snapshot)
        or options.get("advice_identity") != job.snapshot.get("advice_identity")
        or not _same_experience(options, job.snapshot)
        or (options.get("adaptive_learning") is True) != ("learning_revision" in job.snapshot)
        or options.get("learning_revision") != job.snapshot.get("learning_revision")
        or options.get("mode") != task.mode
        or task.objective != options.get("objective")
        or options.get("website_id") != job.website_id
        or job.snapshot.get("extraction")
        or options.get("approved_post_search")
        or any(
            options.get(flag) is not False
            for flag in (
                "memory_enabled",
                "session_persistence",
                "visual_reasoning",
                "allow_form_input",
                "allow_search_input",
                "allow_downloads",
            )
        )
    ):
        raise ValueError("The saved read-only scope differs from the task")
    definition = compile_request(task.objective, options["success_criteria"], parent=options.get("prior_evaluation"))
    expected = projection(definition, options, job.snapshot["allowed_domains"])
    if (
        expected["ambiguities"]
        or job.snapshot.get("evaluator_digest") != definition.identity
        or not definition.target
        or (definition.parent.job if definition.parent else None) != options.get("revision_of")
    ):
        raise ValueError("Resolve the objective and its revision before execution")
    check_plan(memory["planning"], expected)
    if "execution_route" in memory and memory["execution_route"] != asdict(select_route(task.objective, options)):
        raise ValueError("Invalid route for the saved evaluator")
    return definition


def require_enabled(options):
    from ...config import settings

    if options.get("adaptive") and not settings().adaptive_intelligence:
        raise PermissionError("Adaptive task intelligence is disabled")


def check_plan(state, expected):
    saved = state["specification"]
    if not (saved.get("adaptive") or expected.get("adaptive")):
        return
    from ..planning import initial_plan

    changes = check_proposal(expected["evaluator"], saved.get("evaluator")) if expected.get("adaptive") else ()
    if changes:
        raise ValueError("Saved evaluator rejected: " + ", ".join(changes))

    if (
        not expected.get("adaptive")
        or state.get("route") != "adaptive"
        or fingerprint(saved) != fingerprint(expected)
        or state["plan"]["intent"] != initial_plan(expected)["plan"]["intent"]
    ):
        raise ValueError("The saved evaluator changed. Start a new objective revision.")
