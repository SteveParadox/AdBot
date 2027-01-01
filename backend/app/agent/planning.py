"""Validated task specification and bounded, evidence-driven plan state.

Model plans describe work; only the runner may advance statuses or authorize tools.
The literal user contract is immutable across planning, compaction and recovery.
"""

import hashlib
import json
import re
from graphlib import TopologicalSorter
from typing import Literal

from pydantic import Field, model_validator

from ..schemas import Strict
from .discovery import download_forbidden
from .routing import execution_intent, select_route


class Ambiguity(Strict):
    detail: str = Field(min_length=1, max_length=500)
    category: Literal["safe_default", "discoverable", "disclose", "clarify"]
    quote: str = Field("", max_length=500)


class Intent(Strict):
    primary_objective: str = Field(min_length=1, max_length=4000)
    secondary_objectives: list[str] = Field(default_factory=list, max_length=10)
    entities: list[str] = Field(default_factory=list, max_length=20)
    constraints: list[str] = Field(default_factory=list, max_length=32)
    optional_outcomes: list[str] = Field(default_factory=list, max_length=10)
    ambiguities: list[Ambiguity] = Field(default_factory=list, max_length=10)


class Subtask(Strict):
    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,31}$")
    description: str = Field(min_length=1, max_length=500)
    parent_id: str | None = None
    dependencies: list[str] = Field(default_factory=list, max_length=20)
    kind: Literal["research", "collect", "dataset", "export", "verify"]
    expected_result: str = Field(min_length=1, max_length=500)
    criteria: list[str] = Field(default_factory=list, max_length=20)
    max_attempts: int = Field(3, ge=1, le=5)
    step_budget: int = Field(20, ge=1, le=500)
    status: Literal["pending", "active", "completed", "blocked", "failed"] = "pending"
    attempts: int = Field(0, ge=0, le=500)
    actions: int = Field(0, ge=0, le=500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=40)
    outcome: str = Field("", max_length=500)


class TaskPlan(Strict):
    intent: Intent
    subtasks: list[Subtask] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def graph(self):
        ids = [node.id for node in self.subtasks]
        if len(ids) != len(set(ids)):
            raise ValueError("Subtask IDs must be unique")
        # Hierarchy organizes tasks; execution dependencies independently order them.
        for graph in (
            {node.id: node.dependencies for node in self.subtasks},
            {node.id: [node.parent_id] if node.parent_id else [] for node in self.subtasks},
        ):
            visiting, done = set(), set()

            def visit(key):
                if key not in graph:
                    raise ValueError("Unknown task dependency or parent")
                if key in visiting:
                    raise ValueError("Circular task dependencies or hierarchy")
                if key in done:
                    return
                visiting.add(key)
                for parent in graph[key]:
                    visit(parent)
                visiting.remove(key)
                done.add(key)

            for key in graph:
                visit(key)
        return self


def _inventory_capability(objective, options):
    """Recognize a single export capability among unambiguous feature predicates."""
    from .membership import interpret
    from .routing import directory_intent

    # Check the text independently of a user-selected file format. The
    # selection still controls the actual task and its required file.
    entity = directory_intent(objective, {**options, "output_format": "answer"})
    if not entity or not entity.startswith("semantic:"):
        return False
    goal = interpret(objective, entity.removeprefix("semantic:"))
    if not goal.parsed or len(re.findall(r"\b(?:export|save|download|output)\b", objective, re.I)) != 1:
        return False
    found = False
    for condition in goal.conditions:
        if condition.optional or condition.negative or len(condition.alternatives) != 1:
            return False
        phrase, = condition.alternatives
        if re.fullmatch(r"(?:support|offer|provide|include)(?: [a-z]+){0,3} export", phrase):
            found = True
        elif not re.fullmatch(r"(?:support|offer|include)(?: [a-z]+){1,4}", phrase) or re.search(
            r"\b(?:json|csv|file|format|as|return|give|generate|write|create)\b", phrase
        ):
            return False
    return found


def specification(objective, criteria, options, domains):
    from .outcomes import quantity_request
    # Keep exact fragments: these are user requirements, not inferred facts.
    clauses = [part.strip() for part in re.split(r"(?<=[.;\n])\s+|\s+(?:and then|then)\s+", objective) if part.strip()]
    constraints = [
        match.group(0).strip()
        for match in re.finditer(
            r"\b(?:exclude|except|without|never|do not|must not|don['’]t|mustn['’]t|only|unless|if)\b[^.;\n]*",
            objective,
            re.I,
        )
    ]
    if len(clauses) > 32 or len(constraints) > 32:
        raise ValueError("Split objectives exceeding 32 instruction/constraint clauses into separate tasks")
    capability = re.search(r"\bexport\b", objective, re.I) and _inventory_capability(objective, options)
    formats = [] if capability else re.findall(r"\b(csv|json)\b", objective, re.I)
    requested = options.get("output_format") or (
        formats[-1].lower()
        if formats and re.search(r"\b(export|save|download|output)\b", objective, re.I)
        else "answer"
    )
    ambiguities = []
    selected = options.get("output_format")
    mentioned = {s.lower() for s in formats}
    if (
        selected
        and mentioned
        and selected not in mentioned
        and re.search(r"\b(export|save|download|output)\b", objective, re.I)
    ):
        ambiguities.append(
            {
                "detail": "Selected output format conflicts with the literal artifact request; align the objective and format before completion.",
                "category": "clarify",
                "quote": objective[:500],
            }
        )
    if not selected and not formats and not capability and re.search(r"\bexport\b", objective, re.I):
        requested = "json"
        ambiguities.append(
            {
                "detail": "No export format specified; JSON is the disclosed default. An owned dataset is required.",
                "category": "disclose",
                "quote": objective[:500],
            }
        )
    if len({s.lower() for s in formats}) > 1 and not options.get("output_format"):
        ambiguities.append(
            {
                "detail": "Multiple output formats requested; select one artifact format explicitly.",
                "category": "clarify",
                "quote": objective[:500],
            }
        )
    from .discovery import form_forbidden, read_search_permission

    intent = execution_intent(objective)
    return {
        "objective": objective,
        "execution_intent": intent,
        "instruction_clauses": clauses[:32],
        "constraints": constraints[:32],
        "success_criteria": list(criteria),
        "allowed_domains": list(domains),
        "quantity": quantity_request(objective, criteria),
        "permissions": {
            "form_input": options.get("allow_form_input") is True and not form_forbidden(objective, criteria),
            **({"read_search": read_search_permission(objective, options, intent["category"], criteria)}
               if "allow_search_input" in options else {}),
            "downloads": options.get("allow_downloads") is True and not download_forbidden(objective, criteria),
            **({"approved_post_search": options["approved_post_search"]} if options.get("approved_post_search") else {}),
        },
        "output_format": requested,
        "ambiguities": ambiguities,
        "dataset_query": options.get("dataset_query"),
        "source_hash": hashlib.sha256(
            json.dumps(
                [
                    objective,
                    criteria,
                    domains,
                    options.get("allow_form_input"),
                    options.get("allow_downloads"),
                    requested,
                ] + ([options["dataset_query"]] if options.get("dataset_query") is not None else [])
                + ([options["allow_search_input"], options.get("mode")] if "allow_search_input" in options else [])
                + ([options["approved_post_search"]] if options.get("approved_post_search") else []),
                sort_keys=True,
            ).encode()
        ).hexdigest(),
    }


def needs_model_plan(spec):
    return len(spec["success_criteria"]) > 1 or bool(
        re.search(r"\b(export|exclude|compare|sort|unless|if|then|latest|first|top)\b"
                  r"|\b(?:multiple|independent|several|different|\d+) sources\b",
                  spec["objective"], re.I)
    )


def can_reconcile_read_denial(state, node):
    spec = state["specification"]
    return (node["kind"] in {"research", "collect"}
            and node["outcome"] == "Task does not authorize form input"
            and state.get("research_evidence_required")
            and not re.search(
                r"(?:^\s*(?:please\s+)?|\b(?:and|then)\s+)"
                r"(?:fill|submit|send|register|sign up|purchase|buy|delete|log in|upload)\b",
                spec["objective"], re.I,
            ))


def initial_plan(spec, max_steps=500, dataset=False):
    nodes = [
        Subtask(
            id="research",
            description="Inspect authorized pages and discover relevant routes",
            kind="research",
            expected_result="A current authorized browser observation",
            step_budget=max_steps,
        ),
        Subtask(
            id="collect",
            description="Collect evidence for every supplied outcome and constraint",
            kind="collect",
            dependencies=["research"],
            expected_result="Exact observed source evidence",
            criteria=spec["success_criteria"],
            step_budget=max_steps,
        ),
    ]
    prior = "collect"
    if spec["output_format"] in {"csv", "json"}:
        nodes.append(
            Subtask(
                id="dataset",
                description="Extract and validate structured records",
                kind="dataset",
                dependencies=[prior],
                expected_result="Valid records in the selected dataset",
                step_budget=max_steps,
            )
        )
        nodes.append(
            Subtask(
                id="export",
                description="Create the requested dataset artifact",
                kind="export",
                dependencies=["dataset"],
                expected_result="An existing export file with verified records",
                step_budget=max_steps,
            )
        )
        prior = "export"
    nodes.append(
        Subtask(
            id="verify",
            description="Verify all required outcomes and constraints against evidence",
            kind="verify",
            dependencies=[prior],
            expected_result="Every required criterion is supported",
            criteria=spec["success_criteria"],
            step_budget=max_steps,
        )
    )
    intent = Intent(
        primary_objective=spec["objective"], constraints=spec["constraints"], ambiguities=spec["ambiguities"]
    )
    state = {
        "specification": spec,
        "plan": TaskPlan(intent=intent, subtasks=nodes).model_dump(),
        "generation": 1,
        "replans": [],
        "active_subtask": None,
        "warnings": [],
        "action_counts": {},
        "stagnant": 0,
        "previous_progress": None,
    }
    route = select_route(spec["objective"], spec, dataset)
    state["route"] = route.name
    if route.entity:
        state["plan"]["intent"]["entities"] = [route.entity.removeprefix("semantic:")]
    if route.name != "general":
        state["plan"]["subtasks"][0]["description"] = route.guidance
    if spec["output_format"] in {"csv", "json"} and not dataset:
        state["warnings"].append(
            "Export requires a configured, owned extraction dataset. Read-only research may continue."
        )
    return state


def restore_contract(state, expected, maximum):
    """A saved hash identifies the job. Only the current task supplies its grants."""
    if state["specification"].get("source_hash") != expected["source_hash"]:
        raise ValueError("Durable task constraints no longer match the authorized task")
    for node in state["plan"]["subtasks"]:
        node.setdefault("actions", node.get("attempts", 0))
    saved = TaskPlan.model_validate(state["plan"])
    by_id = {node.id: node for node in saved.subtasks}
    for node in saved.subtasks:
        if node.kind == "export" and len(node.dependencies) == 1:
            # Older recovery checkpoints replaced the direct dataset edge
            # with a chain of runtime-generated inspection nodes.
            parent = by_id[node.dependencies[0]]
            while parent.kind == "research" and parent.id.startswith("recover_"):
                datasets = [key for key in parent.dependencies if by_id[key].kind == "dataset"]
                if datasets:
                    node.dependencies.extend(datasets)
                    break
                if len(parent.dependencies) != 1:
                    break
                parent = by_id[parent.dependencies[0]]
        # Queued plans precede adaptive routing. Never restore a larger ceiling.
        node.step_budget = min(node.step_budget, maximum)
    if saved.intent.primary_objective != expected["objective"]:
        raise ValueError("Checkpoint objective mismatch")
    # Validate topology again without accepting model-supplied statuses as proof.
    draft = saved.model_copy(deep=True)
    for node in draft.subtasks:
        node.status, node.actions, node.attempts, node.outcome, node.evidence_ids = "pending", 0, 0, "", []
    validated = {"specification": expected}
    accept_model_plan(validated, draft, maximum, restoring=True)
    restored_criteria = {item["id"]: item["criteria"] for item in validated["plan"]["subtasks"]}
    for node in saved.subtasks:
        node.criteria = restored_criteria[node.id]
        if node.kind == "verify" and node.status == "completed":
            node.status, node.evidence_ids, node.outcome = "pending", [], ""
    state["plan"] = saved.model_dump()
    state["specification"] = expected


def _source_digest(row):
    from .review_protocol import observed_context

    # An assessment may change. The underlying observation cannot.
    values = [row.get(k) for k in ("id", "url", "source_url", "step_id", "quote", "record_id")]
    context = observed_context(row)
    if any(context):
        values.extend(context)
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _checked_sources(state, evidence):
    """Reject duplicate IDs and substitution before replacing any live or restored receipts."""
    proofs = state.get("observation_receipts") or {}
    sources = {}
    for row in evidence:
        key = row["id"]
        if key in sources:
            raise ValueError("Duplicate observation identifiers in checkpoint")
        # Large collections can have many uncited rows. Only hash an
        # observation when checking a prior receipt or binding a new one.
        if key in proofs and proofs[key] != _source_digest(row):
            raise ValueError("Checkpoint contains a substituted observation")
        sources[key] = proofs.get(key)
    return sources


def reconcile_observations(state, evidence, *, dataset_count=0, artifact=False):
    """Revalidate a restored branch against current inputs, preserving consumed budgets.

    A recorded ID is not a receipt for a different passage under the same
    ID. A legacy plan without bindings can re-derive research progress from
    surviving observations. This routine never schedules a browser action.
    """
    sources = _checked_sources(state, evidence)
    nodes = {node["id"]: node for node in state["plan"]["subtasks"]}
    completed, reopened = set(), []
    scope, requirements, _ = _collection_scope(state)
    if requirements is not None:
        from .answer_scope import observed_coverage
        current = observed_coverage(scope, evidence, **requirements)
    for key in TopologicalSorter({k: n["dependencies"] for k, n in nodes.items()}).static_order():
        node = nodes[key]
        if node["status"] != "completed":
            continue
        kind, required = node["kind"], node["evidence_ids"]
        if (kind == "research" and not node["dependencies"] and requirements is not None
                and not requirements["entities"] and any(not sources.get(k) for k in required)):
            # A missing sibling must not discard a surviving, independently
            # bound observation. Only a root read can use this narrower proof.
            retained = [k for k in required if sources.get(k)]
            if any(set(retained).intersection(ids) for ids in current["criteria"].values()):
                node["evidence_ids"] = required = retained
        supported = (
            kind in {"research", "collect"} and bool(required)
            and all(sources.get(k) for k in required)
            or kind == "dataset" and dataset_count > 0
            or kind == "export" and artifact and dataset_count > 0
        )
        if supported and kind == "collect" and requirements is not None:
            # A different observation may now fill a gap, but the restored
            # checkpoint is bound only to its own prior citations.
            retained = set(required)
            proof = current if retained == sources.keys() else observed_coverage(
                scope, [row for row in evidence if row["id"] in retained], **requirements,
            )
            supported = all(proof["criteria"].get(c) for c in node["criteria"])
        if supported and set(node["dependencies"]) <= completed:
            completed.add(key)
        else:
            reopened.append(key)
            node.update(status="pending", evidence_ids=[], outcome="")
    if reopened:
        state["restored_dependencies"] = reopened
    _select_ready(state)
    return reopened


def _question_units(spec):
    """Only split standalone questions with explicit subjects, never an inferred workflow."""
    objective = spec["objective"]
    if spec["success_criteria"] != [objective] or not 2 <= objective.count("?") <= 8:
        return []
    from ..research.requirements import facets

    units = re.split(r"(?<=\?)\s+", objective.strip())
    if len(set(units)) != len(units) or len(units) != objective.count("?"):
        return []
    for unit in units:
        if not re.fullmatch(r"(?:what|who|when|where|how|which) [^?;]+\?", unit, re.I):
            return []
        topics = facets(unit)
        if not topics or any(not f.subject or not f.predicate for f in topics):
            return []
    return units


def _collection_scope(state):
    """Recover the subquestions from the task and require the original final check."""
    spec = state["specification"]
    requirements = state.get("research_requirements")
    if requirements is not None and not requirements["entities"]:
        units = _question_units(spec)
        if units and {c for n in state["plan"]["subtasks"] if n["kind"] == "collect"
                      for c in n["criteria"]} == set(units):
            return ({**spec, "success_criteria": units}, {**requirements, "criteria": units}, True)
    return spec, requirements, False


def decompose_collection(state):
    """Split independent criteria without generating or multiplying tool grants."""
    nodes = state["plan"]["subtasks"]
    spec = state["specification"]
    criteria = list(dict.fromkeys(spec["success_criteria"]))
    if not state.get("research_requirements", {}).get("entities"):
        criteria = _question_units(spec) or criteria
    if (not 2 <= len(criteria) <= 20 or [n["id"] for n in nodes] != ["research", "collect", "verify"]
            or [n["kind"] for n in nodes] != ["research", "collect", "verify"]
            or any(n["status"] != "pending" or n["actions"] or n["attempts"] for n in nodes)):
        return
    root, collect, barrier = nodes
    # Reserve space for recovery nodes within the existing graph limit.
    width = (len(criteria) + 7) // 8
    groups = [criteria[i:i + width] for i in range(0, len(criteria), width)]
    branches = [{**collect, "id": f"collect_{index}", "criteria": group,
                 "description": ("Collect observed support for " + " / ".join(group))[:500],
                 "parent_id": root["id"], "evidence_ids": []} for index, group in enumerate(groups)]
    barrier["dependencies"] = [node["id"] for node in branches]
    state["plan"]["subtasks"] = [root, *branches, barrier]


def accept_model_plan(state, draft, max_steps, *, restoring=False):
    if not isinstance(draft, TaskPlan):
        raise ValueError("Planner returned the wrong structured contract")
    spec = state["specification"]
    if draft.intent.primary_objective != spec["objective"]:
        raise ValueError("Planner changed the original objective")
    if set(draft.intent.constraints) != set(spec["constraints"]):
        raise ValueError("Planner changed explicit task constraints")
    kinds = {node.kind for node in draft.subtasks}
    needed = {"research", "collect", "verify"} | (
        {"dataset", "export"} if spec["output_format"] in {"csv", "json"} else set()
    )
    if kinds != needed:
        raise ValueError("Plan omits required or adds unrequested execution phases")
    # One confirmation barrier must be downstream of every mandatory branch.
    # In a finite DAG a unique sink implies every node reaches that sink.
    parents = {key for node in draft.subtasks for key in node.dependencies}
    sinks = [node for node in draft.subtasks if node.id not in parents]
    if (len(sinks) != 1 or sinks[0].kind != "verify"
            or sum(node.kind == "verify" for node in draft.subtasks) != 1):
        raise ValueError("Verification dependencies must cover every required branch")
    if sum(node.kind == "export" for node in draft.subtasks) > 1:
        raise ValueError("Plan duplicates an external artifact")
    required_criteria = set(spec["success_criteria"])
    selected = {key for node in draft.subtasks if node.kind == "collect" for key in node.criteria}
    barrier = set(sinks[0].criteria)
    # Criteria were optional on older plan drafts. Apply the complete task
    # contract to an unspecified phase. Never accept an explicit subset.
    # Only a persisted deterministic decomposition can carry derived
    # questions. A model must still return the original literal criteria.
    if selected and selected != required_criteria and not (restoring and selected == set(_question_units(spec))):
        raise ValueError("Collection criteria must cover exactly the original task")
    if barrier and barrier != required_criteria:
        raise ValueError("Verification criteria must cover exactly the original task")
    for node in draft.subtasks:
        if len(set(node.dependencies)) != len(node.dependencies):
            raise ValueError("Duplicate dependencies")
    for node in draft.subtasks:
        if node.status != "pending" or node.attempts or node.actions or node.evidence_ids or node.outcome:
            raise ValueError("A model cannot invent completed work or evidence")
        if node.step_budget > max_steps:
            raise ValueError("Subtask budget exceeds task ceiling")
        if node.kind == "export" and not any(n.id in node.dependencies and n.kind == "dataset" for n in draft.subtasks):
            raise ValueError("Exports depend on extracted data")
    nodes = {node.id: node for node in draft.subtasks}

    # Each prerequisite may feed many descendants. Propagate the five phase
    # kinds once per edge instead of traversing every path through a dense DAG.
    phases = {}
    for key in TopologicalSorter({n.id: n.dependencies for n in draft.subtasks}).static_order():
        node = nodes[key]
        prior = set().union(*(phases[parent] for parent in node.dependencies))
        phases[key] = prior | {node.kind}
        required = (
            {"research"}
            if node.kind == "collect"
            else {"collect"}
            if node.kind == "dataset"
            else needed - {"verify"}
            if node.kind == "verify"
            else set()
        )
        if not required <= prior:
            raise ValueError("Plan phases must follow their required dependencies")
    plan = draft.model_dump()
    for node in plan["subtasks"]:
        if node["kind"] == "verify" or node["kind"] == "collect" and not selected:
            node["criteria"] = list(dict.fromkeys(spec["success_criteria"]))
    state["plan"] = plan


def ready(state):
    nodes = state["plan"]["subtasks"]
    done = {n["id"] for n in nodes if n["status"] == "completed"}
    available = [n for n in nodes if n["status"] in {"pending", "active"} and set(n["dependencies"]) <= done]
    # Fair progress across independent ready branches. No second browser executor.
    return sorted(available, key=lambda n: (
        n.get("actions", n["attempts"]) >= n["step_budget"],
        n.get("actions", n["attempts"]), -len(n["criteria"]),
    ))


def _research_content(evidence):
    """Page reloads, new step IDs and mirrored excerpts do not change an answer."""
    return {hashlib.sha256(" ".join(row.get("quote", "").casefold().split()).encode()).hexdigest()
            for row in evidence}


def reopen_research(state, evidence):
    """Retract tentative discovery progress after no part of the answer survives.

    Keep observations and action counts for audit and retries. Never rewind a
    workflow that could have staged a dataset, a write or an artifact.
    """
    nodes = state["plan"]["subtasks"]
    if any(node["kind"] not in {"research", "collect", "verify"} for node in nodes):
        return
    state["rejected_content"] = sorted(_research_content(evidence))
    for node in nodes:
        if node["status"] in {"completed", "active"}:
            node.update(status="pending", evidence_ids=[], outcome="Additional research required")
    _select_ready(state)


def evaluate(state, observation, evidence, dataset_count=0, artifact=False, verified=False,
             *, collection_complete=None, source_verified=None, verified_criteria=None):
    sources = _checked_sources(state, evidence)
    research_ids = collect_ids = None
    research_ready = collect_ready = True
    scope, requirements, split = _collection_scope(state)
    if requirements is not None:
        from .answer_scope import observed_coverage

        entities, criteria = requirements["entities"], requirements["criteria"]
        hints = observed_coverage(scope, evidence, entities, criteria)
        if split and verified:
            # Subtasks cannot borrow unrelated observations or an aggregate
            # vote. Recompute coverage on the parent's approved citations.
            approved = set((verified_criteria or {}).get(scope["objective"], ()))
            narrowed = observed_coverage(scope, [r for r in evidence if r["id"] in approved], entities, criteria)
            verified_criteria = {**(verified_criteria or {}), **narrowed["criteria"]}
        by_entity = hints["entities"]
        by_criterion = hints["criteria"]
        research_ready = bool(evidence) and all(by_entity.values()) and (
            bool(entities) or not criteria or any(by_criterion.values())
        )
        research_ids = set().union(*(map(set, by_entity.values()))) if entities else {row["id"] for row in evidence}
        collect_ready = research_ready and all(
            ids and all(set(ids).intersection(subject_ids) for subject_ids in by_entity.values())
            for ids in by_criterion.values()
        )
        collect_ids = research_ids & set().union(*map(set, by_criterion.values())) if criteria else research_ids
    if previous := state.get("rejected_content"):
        if verified or _research_content(evidence).difference(previous):
            state.pop("rejected_content")
        else:
            _select_ready(state)
            return
    nodes = {node["id"]: node for node in state["plan"]["subtasks"]}
    # Derive the dependency closure anew on every observation. Losing a
    # citation, dataset or source can invalidate downstream work before
    # verification. Keep all budgets, denials and failures intact.
    completed = set()
    for identifier in TopologicalSorter({key: node["dependencies"] for key, node in nodes.items()}).static_order():
        node = nodes[identifier]
        if node["status"] == "completed":
            node.update(status="pending", evidence_ids=[], outcome="")
        action_denial = (
            node["status"] == "blocked" and verified and bool(evidence) and can_reconcile_read_denial(state, node)
        )
        if node["status"] in {"failed", "blocked"} and not action_denial:
            continue
        if not set(node["dependencies"]) <= completed:
            continue
        node_ready, selected = collect_ready, collect_ids
        if requirements is not None and node["kind"] == "collect" and node["criteria"]:
            relevant = [by_criterion.get(key, []) for key in node["criteria"]]
            node_ready = research_ready and all(
                ids and all(set(ids).intersection(subject_ids) for subject_ids in by_entity.values())
                for ids in relevant
            )
            selected = research_ids & set().union(*map(set, relevant))
        if verified and verified_criteria is not None and node["kind"] in {"collect", "verify"}:
            # A positive summary verdict cannot manufacture observations.
            # Check each branch independently even if another has evidence.
            if any(not verified_criteria.get(key) or not set(verified_criteria[key]) <= sources.keys()
                   for key in node["criteria"]):
                continue
        satisfied = (
            node["kind"] == "research"
            and observation.get("url", "").startswith(("http://", "https://"))
            and source_verified is not False
            and (not state.get("research_evidence_required") or bool(evidence) or verified)
            and (research_ready or verified)
            or node["kind"] == "collect"
            and (bool(evidence) if collection_complete is None else collection_complete)
            and (node_ready or verified)
            or node["kind"] == "dataset"
            and dataset_count > 0
            or node["kind"] == "export"
            and artifact
            or node["kind"] == "verify"
            and verified
        )
        if satisfied:
            node["status"] = "completed"
            completed.add(identifier)
            selected = research_ids if node["kind"] == "research" else selected if node["kind"] == "collect" else None
            if verified:
                selected = None
                if node["kind"] == "collect" and node["criteria"] and verified_criteria is not None:
                    selected = {key for criterion in node["criteria"] for key in verified_criteria.get(criterion, ())}
            node["evidence_ids"] = [e["id"] for e in evidence if selected is None or e["id"] in selected][:40]
            node["outcome"] = (
                "Verified completion"
                if node["kind"] == "verify"
                else "Observed checkpoint; final semantic verification is still required"
            )
    retained = {key for node in nodes.values() if node["status"] == "completed" for key in node["evidence_ids"]}
    state["observation_receipts"] = {
        row["id"]: sources[row["id"]] or _source_digest(row) for row in evidence if row["id"] in retained
    }
    _select_ready(state)


def _select_ready(state, preferred=None):
    available = ready(state)
    state["ready_subtasks"] = [node["id"] for node in available]
    selected = next((n for n in available if n["id"] == preferred), available[0] if available else None)
    state["active_subtask"] = selected["id"] if selected else None
    for node in state["plan"]["subtasks"]:
        if node["status"] == "active" and node["id"] != state["active_subtask"]:
            node["status"] = "pending"
    if selected:
        selected["status"] = "active"


def interaction_options(spec, options):
    """Narrow execution options without mutating the submitted task or checkpoint."""
    from .discovery import form_forbidden, search_forbidden, search_navigation_limit, submission_forbidden

    objective, criteria = spec["objective"], spec["success_criteria"]
    forms_blocked = form_forbidden(objective, criteria)
    return {
        **options,
        "allow_form_input": (options.get("allow_form_input") is True and spec["permissions"]["form_input"] is True
                             and not forms_blocked),
        "allow_downloads": (options.get("allow_downloads") is True and spec["permissions"]["downloads"] is True
                            and not download_forbidden(objective, criteria)),
        "block_forms": forms_blocked,
        "block_submission": submission_forbidden(objective, criteria),
        "block_text": form_forbidden(objective, criteria, text_entry=True),
        "block_search": search_forbidden(objective, criteria),
        "block_search_navigation": search_navigation_limit(objective, criteria),
    }


def check_input_restrictions(decision, target, options):
    """Apply literal exclusions to both planned and live controls, including keyboard edits."""
    from .discovery import opens_search

    action, role = decision.decision, target.get("role")
    key_edit = action == "PRESS_KEY" and decision.key not in {"Tab", "Shift+Tab", "Escape"}
    value_edit = action in {"TYPE", "SEARCH", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}
    if not (key_edit or value_edit or action == "CLICK"):
        return
    form = target.get("form") or {}
    text_role = role in {"textbox", "combobox", "searchbox", "spinbutton"}
    search = (role == "searchbox" or target.get("type") == "search" or form.get("search")
              or (target.get("search_interface") or {}).get("search_semantics"))
    if ((options.get("block_search") and (action == "SEARCH" or search))
            or (options.get("block_search_navigation", options.get("block_search")) and opens_search(target))):
        raise PermissionError("Explicit task prohibition blocks site search")
    if (options.get("block_submission") and (action == "CLICK" or key_edit and decision.key in {"Enter", "Space"})
            and (form or target.get("type") == "submit" or role == "button" or not target.get("href"))):
        raise PermissionError("Explicit task prohibition blocks submission")
    if options.get("block_forms") and (form or value_edit or text_role or role in {
        "checkbox", "radio", "switch", "option", "slider", "listbox",
    }):
        raise PermissionError("Explicit task prohibition blocks form input")
    if options.get("block_text") and (action in {"TYPE", "SEARCH"} or (key_edit and text_role)):
        raise PermissionError("Explicit task prohibition blocks form input")


def guard(state, decision, observation):
    from .discovery import search_control, search_query_allowed

    nodes = ready(state)
    if decision.subtask_id and decision.subtask_id not in {n["id"] for n in nodes}:
        raise ValueError("Requested subtask has unfinished dependencies or is no longer active")
    active = next((n for n in nodes if n["id"] == decision.subtask_id), nodes[0] if nodes else None)
    # Exactly one export phase owns the artifact and its action budget.
    # A parallel branch cannot pay for an omitted or misdirected phase ID.
    if decision.decision == "EXPORT_DATASET" and not decision.subtask_id:
        active = next((n for n in nodes if n["kind"] == "export"), active)
    if not active and decision.decision not in {"ASK_USER", "FAIL"}:
        raise ValueError("No executable subtask remains with satisfied dependencies")
    if active and active.get("actions", active["attempts"]) >= active["step_budget"]:
        raise ValueError("Active subtask step budget exhausted")
    restrictions = " ".join(state["specification"]["constraints"]).lower()
    target = next(
        (
            e
            for e in observation.get("elements", [])
            if decision.target and e["element_id"] == decision.target.element_id
        ),
        {},
    )
    activation = decision.decision == "CLICK" or (
        decision.decision == "PRESS_KEY" and decision.key in {"Enter", "Space"}
    )
    prohibition = r"\b(?:do not|never|must not|don['’]t|mustn['’]t)\s+"
    restrictions = " ".join([restrictions, state["specification"]["objective"],
                             *state["specification"]["success_criteria"]]).lower()
    if re.search(prohibition + r"(?:submit|send|buy|purchase|apply|delete)\b", restrictions):
        if activation and not target.get("href"):
            raise PermissionError("Explicit task prohibition blocks this interaction")
    if decision.decision == "DOWNLOAD" and download_forbidden(
        state["specification"]["objective"], state["specification"]["success_criteria"]
    ):
        raise PermissionError("Explicit task prohibition blocks downloads")
    spec = state["specification"]
    post_search = spec["permissions"].get("approved_post_search", [])
    if decision.decision == "PRESS_KEY" and not decision.target:
        target = next((e for e in observation.get("elements", []) if e.get("focused")), {})
    effective = interaction_options(spec, {})
    check_input_restrictions(decision, target, effective)
    destination = target.get("href") if activation else decision.url
    if effective["block_search_navigation"] and destination:
        from .discovery import search_destinations
        from .policy_memory import query_restricted
        from .progress import canonical_url

        if (query_restricted(observation, destination)
                or canonical_url(destination) in search_destinations(observation, effective["block_search_navigation"])):
            raise PermissionError("Explicit task prohibition blocks site search")
    ambiguities = state["specification"]["ambiguities"] + state["plan"]["intent"]["ambiguities"]
    if any(a["category"] == "clarify" for a in ambiguities):
        if (activation and not target.get("href") or decision.decision in {"EXPORT_DATASET", "COMPLETE", "SEARCH"}):
            raise PermissionError("Critical task ambiguity requires clarification before this action")
    if decision.decision == "EXPORT_DATASET" and active["kind"] != "export":
        raise ValueError("Requested export subtask has unfinished dependencies or an incorrect subtask ID")
    if (
        decision.decision in {"TYPE", "SEARCH", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"}
        and state["specification"]["permissions"]["form_input"] is not True
    ):
        if not (decision.decision == "SEARCH" and state["specification"]["permissions"].get("read_search") is True
                and search_control(target, post_search)
                and search_query_allowed(state["specification"]["objective"], decision.text)):
            raise PermissionError("Task does not authorize form input")
    if decision.decision == "DOWNLOAD" and state["specification"]["permissions"]["downloads"] is not True:
        raise PermissionError("Task does not authorize downloads")
    if active:
        # Migrate legacy checkpoints whose attempts counted individual actions.
        active["actions"] = active.get("actions", active["attempts"]) + 1
        active["attempts"] = min(active["max_attempts"], 1 + state.get("retry_counts", {}).get(active["id"], 0))
    _select_ready(state, active["id"] if active else None)
    return active


def classify_failure(exc):
    from .policy_memory import category
    if restricted := category(exc):
        return restricted
    from .model import ModelError, ModelQuotaExceeded

    message = str(exc).lower()
    if "robots.txt unavailable" in message:
        return "transient"
    if isinstance(exc, ModelQuotaExceeded):
        return "temporarily_unavailable"
    if isinstance(exc, ModelError) and any(term in message for term in ("json schema", "response contract", "invalid json")):
        return "contract_failure"
    if "no available authorized sources" in message:
        return "task_blocker"
    if isinstance(exc, PermissionError) or any(
        s in message for s in ("authorization", "permission", "enable form", "policy", "denied", "captcha")
    ):
        return "requires_authorization"
    if any(s in message for s in ("deadline", "budget exhausted", "lease lost", "session expired")):
        return "terminal"
    if isinstance(exc, ModelError):
        return "model_failure"
    if any(s in message for s in ("source text was not found", "verification incomplete", "missing or unobserved evidence")):
        return "evidence_deficiency"
    if any(s in message for s in ("subtasks have not completed", "unfinished dependencies", "completion already failed")):
        return "requires_replanning"
    if any(s in message for s in ("timeout", "network", "connection")):
        return "transient"
    if any(s in message for s in ("detached", "changed", "stale", "not visible", "disabled")):
        return "requires_replanning"
    return "recoverable"


def replan(state, reason, observation, *, action_only=False):
    if len(state["replans"]) >= 20:
        raise RuntimeError("Plan recovery limit reached")
    active = next((n for n in state["plan"]["subtasks"] if n["id"] == state["active_subtask"]), None)
    category = classify_failure(reason)
    if active and not action_only:
        retries = state.setdefault("retry_counts", {})
        retries[active["id"]] = retries.get(active["id"], 0) + 1
        active["attempts"] = min(active["max_attempts"], 1 + retries[active["id"]])
        active["status"] = (
            "blocked"
            if category == "requires_authorization"
            else "failed"
            if category == "terminal" or retries[active["id"]] >= active["max_attempts"]
            else "pending"
        )
        active["outcome"] = str(reason)[:500]
        if active["status"] == "pending" and not active["id"].startswith("recover_"):
            nodes = state["plan"]["subtasks"]
            if len(nodes) >= 20:
                raise RuntimeError("Plan recovery node limit reached")
            identifier = f"recover_{state['generation']}"
            while identifier in {node["id"] for node in nodes}:
                identifier += "_r"
            recovery = Subtask(
                id=identifier,
                description="Reinspect current authorized page and select an alternative observed route",
                kind="research",
                dependencies=list(active["dependencies"]),
                expected_result="Fresh observation after failure; original objective and constraints retained",
                step_budget=1,
            ).model_dump()
            nodes.insert(nodes.index(active), recovery)
            active["dependencies"] = [recovery["id"]] + [
                parent for parent in recovery["dependencies"]
                if active["kind"] == "export" and any(n["id"] == parent and n["kind"] == "dataset" for n in nodes)
            ]
            state["active_subtask"] = recovery["id"]
        _select_ready(state, state["active_subtask"])
    state["generation"] += 1
    state["replans"].append(
        {
            "generation": state["generation"],
            "reason": str(reason)[:300],
            "classification": category,
            "subtask_id": active["id"] if active else None,
            "url": observation.get("url"),
        }
    )
    return category


def track_progress(state, decision, observation, evidence_count):
    progress = [observation["fingerprint"], evidence_count]
    previous = state.get("previous_progress")
    if previous and evidence_count > previous[1]:
        # A fresh observation may yield several distinct evidence records.
        # Only count repeated attempts since the last measurable gain.
        state["action_counts"].clear()
    state["stagnant"] = state["stagnant"] + 1 if state["previous_progress"] == progress else 0
    state["previous_progress"] = progress
    key = hashlib.sha256(
        json.dumps(
            [
                decision.decision,
                decision.target.model_dump() if decision.target else None,
                decision.url,
                decision.text,
                observation["fingerprint"],
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    counts = state["action_counts"]
    counts[key] = counts.get(key, 0) + 1
    if len(counts) > 100:
        del counts[next(iter(counts))]
    if counts[key] >= 3 or state["stagnant"] >= 4:
        raise ValueError("Stagnation: repeated action without new evidence; choose a different observed route")


def context(state):
    return {
        **({"adaptive_choice": {key: state["adaptation"][key] for key in ("strategy", "reason", "steps_left")}}
           if state.get("adaptation") else {}),
        "complex_plan": bool(state.get("complex_plan")),
        "specification": state["specification"],
        "active_subtask": state["active_subtask"],
        "subtasks": [
            {k: n[k] for k in ("id", "description", "kind", "dependencies", "status", "outcome")}
            for n in state["plan"]["subtasks"]
        ],
        "replanning": state["replans"][-3:],
        **({"strategy": {key: state["strategy"][key] for key in ("method", "uncovered", "evidence_state")}}
           if state.get("strategy", {}).get("method") in {"compare", "alternative_source", "finalize"} else {}),
    }
