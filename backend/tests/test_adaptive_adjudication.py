"""Separate hypotheses, permitted investigation, decisions and publication."""

from copy import deepcopy

from test_adaptive_inventory import observed_site, fixture_server  # noqa: F401

import pytest

from app.agent.adaptive.evidence import Passage, assess
from app.agent.adaptive.logic import Status
from app.agent.adaptive.requirements import compile_request


def test_counterfactual_is_not_an_observation():
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find fans with a cord and a battery.")
    materials = [
        Passage(subject="Arc", text="This fan has a cord.", source="one"),
        Passage(subject="Arc", text="It has a battery.", source="two"),
    ]
    original = deepcopy(materials)
    judgment = review(spec, "Arc", materials, now=10, counterfactual=True)
    assert judgment.decision.status == Status.SUPPORTED
    assert judgment.initial.objections == ()
    assert judgment.initial.observations == tuple(p.reference for p in materials)
    assert judgment.decision.observations == judgment.initial.observations
    assert set(judgment.decision.citations) == set(judgment.initial.observations)
    assert materials == original
    assert {c.node for c in judgment.checks if c.pivotal} == set(spec.atoms)
    for test in judgment.checks:
        if test.pivotal:
            assert test.absent != Status.SUPPORTED and test.reversed != Status.SUPPORTED
    assert review(spec, "Arc", materials[:1], now=10).decision.status == Status.UNKNOWN


def test_critical_context_gets_sources_before_a_verdict(monkeypatch):
    from app.agent.adaptive import adjudication

    spec = compile_request("Find fans with a cord.")
    material = [Passage(subject="Arc", text="This fan has a cord.", source="x")]
    observed = []

    def dissent(original, entity, passages, *, now):
        assert original == spec and entity == "Arc"
        assert tuple(passages) == tuple(material)
        observed.append("critical")
        return critic(original, entity, passages, now=now)

    def initial(*args, **kwargs):
        observed.append("supporting")
        return assess(*args, **kwargs)

    critic = adjudication.critique
    monkeypatch.setattr(adjudication, "critique", dissent)
    monkeypatch.setattr(adjudication, "assess", initial)
    result = adjudication.review(spec, "Arc", material, now=15)
    assert observed[:2] == ["critical", "supporting"]
    assert result.initial.observations == result.decision.observations


@pytest.mark.browser
async def test_verified_rows_can_reach_operator(client, target, observed_site):  # noqa: F811
    from test_adaptive_inventory import run
    from app.db import Job, AgentTask, transaction

    outcome = await run(client, target)
    assert outcome["status"] == "completed", outcome.get("error")
    result = outcome["result"]
    assert result["verification"]["complete"] is True
    assert result["partial"] is False
    [excluded] = [v for v in result["directory"]["reviews"] if v["status"] == "excluded"]
    [proof] = excluded["sources"]
    assert proof["step_id"] in excluded["steps"]
    assert proof["record_subject"] == excluded["name"] == "Left" and "no handle" in proof["quote"]
    assert proof["url"].endswith("/copper")
    assert all(c["status"] in {"supported", "contradicted", "insufficient", "conflict"} for c in excluded["findings"])
    assert any(c["status"] == "contradicted" for c in excluded["findings"])
    assert {r["name"]: r["fields"] for r in result["directory"]["records"]} == {
        "Square": {"Rig code": "R7"},
        "Angle": {"Rig code": "F9"},
    }
    with transaction() as db:
        task = db.get(AgentTask, outcome["id"])
        assert task.result == result
        assert db.get(Job, outcome["id"]).execution_state["objective_outcome"]["outcome"] == "verified_complete"


@pytest.mark.browser
async def test_missing_cell_retains_independent_verification(client, target, observed_site):  # noqa: F811
    from test_adaptive_inventory import run

    pages, _ = observed_site
    pages["/fiber"] = pages["/fiber"].replace("<dt>Rig code</dt><dd>F9</dd>", "")
    outcome = await run(client, target)
    assert outcome["status"] == "failed"
    result = outcome["result"]
    assert result["verification"]["complete"] is False and result["partial"] is True
    assert [r["name"] for r in result["directory"]["records"]] == ["Square"]


@pytest.mark.browser
async def test_proposals_and_damaged_publications_do_not_verify_themselves(client, target, observed_site):  # noqa: F811
    from sqlalchemy import select
    from app.agent.api import task_output
    from app.agent.adaptive.logic import fingerprint
    from app.agent.claim_review import completion_digest
    from app.agent.outcomes import receipt_for
    from app.db import AgentStep, AgentTask, PageVisit, Job, transaction
    from test_adaptive_inventory import run
    from conftest import OTHER_AUTH

    response = await run(client, target)
    identifier = response["id"]
    assert response["execution"]["coverage_verified"]
    assert client.get("/api/agent/tasks/" + identifier, headers=OTHER_AUTH).status_code == 404
    with transaction() as db:
        task = db.get(AgentTask, identifier)
        job = db.get(Job, identifier)
        steps = list(db.scalars(select(AgentStep).where(AgentStep.job_id == identifier).order_by(AgentStep.number)))
        visit = db.get(PageVisit, steps[1].observation["visit_id"])
        result = task.result
        initial = job.execution_state["objective_outcome"]
        assert task_output(job, task)["result"] == result

        def withheld():
            view = task_output(job, task)
            assert not view["execution"]["coverage_verified"]
            assert not view["result"]
            assert view["execution_state"]["objective_outcome"]["outcome"] != "verified_complete"

        def damage(obj, field, change):
            saved = getattr(obj, field)
            setattr(obj, field, change(deepcopy(saved)))
            try:
                withheld()
            finally:
                setattr(obj, field, saved)

        damage(job, "execution_state", lambda v: dict(v, objective_outcome=dict(initial, verified_count=400)))
        damage(job, "execution_state", lambda v: dict(v, uncertain_effect=True))
        damage(job, "execution_state", lambda v: dict(v, effect_ledger={"foreign": {}}))
        damage(steps[-1], "observation", lambda v: dict(v, inventory=dict(v["inventory"], rows=[])))
        damage(steps[1], "decision", lambda v: dict(v, url=steps[0].observation["url"]))
        damage(steps[0], "status", lambda _: "executing")
        damage(visit, "content_hash", lambda h: h + "z")
        damage(visit, "http_status", lambda _: 500)
        damage(visit, "requested_url", lambda _: "https://foreign.invalid")
        damage(task, "objective", lambda goal: goal + " Show an extra field.")
        damage(task, "options", lambda opts: dict(opts, allow_form_input=True))

        def cut_branch(memory):
            memory["planning"]["plan"]["subtasks"].pop()
            return memory

        damage(task, "memory", cut_branch)

        def alter_reason(memory):
            memory["directory"]["records"]["Left"]["classification"] = "unknown"
            return memory

        damage(task, "memory", alter_reason)

        # Even resealing the proposal and regenerating the result digest cannot bypass replay.
        for transform in ("missing_row", "forged_cell", "wrong_subject", "missing_proof", "coverage", "incorrect_url"):
            previous, last = task.memory, steps[-1].outcome
            draft = deepcopy(result)
            rows = draft["directory"]["records"]
            match transform:
                case "missing_row":
                    rows.pop()
                case "forged_cell":
                    rows[0]["fields"]["Rig code"] = "zz"
                case "wrong_subject":
                    draft["evidence"][0]["record_subject"] = "Left"
                case "missing_proof":
                    draft["evidence"].pop()
                case "coverage":
                    draft["directory"]["unique_records"] = 2
                case "incorrect_url":
                    draft["evidence"][0]["source_url"] = "https://other.invalid"
            steps[-1].outcome = {"proposal_digest": fingerprint(draft)}
            task.memory = {**previous, "completion_digest": completion_digest(draft)}
            task.result = draft
            assert receipt_for(task, job, draft, publishable=True)["outcome"] != "verified_complete"
            withheld()
            task.memory, steps[-1].outcome, task.result = previous, last, result
        assert task_output(job, task)["result"] == result
    assert client.get("/api/agent/tasks/" + identifier).json()["result"] == result


@pytest.mark.browser
async def test_dispute_retained_on_anotherwise_supported_branch(client, target, observed_site):  # noqa: F811
    from test_adaptive_inventory import run

    pages, _ = observed_site
    pages["/fiber"] = pages["/fiber"].replace("It has a handle.", "It has a handle. It has no handle.")
    result = await run(client, target)
    assert result["status"] == "failed"
    assert result["execution_state"]["objective_outcome"]["outcome"] == "unresolved_conflict"
    assert [r["name"] for r in result["result"]["directory"]["records"]] == ["Square"]
    assert result["result"]["partial"]


@pytest.mark.browser
async def test_explicit_minimum_and_delivery_cap_are_independent_of_actions(client, target, observed_site):  # noqa: F811
    from test_adaptive_inventory import run

    goal = "Find three rigs that lift cargo and have a handle. Show each Rig code."
    failed = await run(client, target, goal)
    receipt = failed["execution_state"]["objective_outcome"]
    assert failed["status"] == "failed"
    assert (receipt["outcome"], receipt["required_count"], receipt["verified_count"]) == ("verified_partial", 3, 2)
    succeeded = await run(client, target, goal.replace("three", "one"))
    assert succeeded["status"] == "completed"
    assert len(succeeded["result"]["directory"]["records"]) == 1


@pytest.mark.parametrize(
    "request_text,text,verdict",
    [
        ("Find panels that are washable.", "Arc is a washable panel.", "supported"),
        ("Find panels that are washable.", "Arc is a washable panel mount.", "insufficient"),
        ("Find panels that are washable.", "If Arc is a washable panel, tell me.", "insufficient"),
        ("Find panels that are washable.", "Arc might be a washable panel.", "insufficient"),
        ("Find panels that are washable.", "Arc is a panel. Only Omen is washable.", "insufficient"),
        ("Find wards that admit children.", "Arc is a ward. Children are admitted.", "supported"),
        ("Find wards that admit children.", "Arc is a ward. No children are admitted.", "contradicted"),
        ("Find wards that admit children.", "Arc is a ward. Children are admitted only in June.", "insufficient"),
        ("Find wards that admit children.", "Arc is a ward. Children are admitted by B.", "insufficient"),
        ("Find wards that admit children.", "Arc is a ward. Children were admitted.", "insufficient"),
        ("Find wards that admit children.", "Arc is a ward. Children are not admitted by B.", "insufficient"),
        ("Find sleeves with at most 3 narrow ribs.", "This sleeve has 4 narrow ribs.", "contradicted"),
        ("Find sleeves with at most 3 narrow ribs.", "This sleeve has three narrow ribs.", "supported"),
        ("Find sleeves with at most 3 narrow ribs.", "This sleeve lacks three narrow ribs.", "insufficient"),
        ("Find sleeves with at most 3 narrow ribs.", "This sleeve has three narrow rib inserts.", "insufficient"),
        (
            "Find sleeves with at most 3 narrow ribs.",
            "Each of our sleeves has 4 rings. We sell sets of three narrow ribs.",
            "insufficient",
        ),
        ("Identify skates that slide and fold.", "This skate slides but it does not fold.", "contradicted"),
        ("Find devices that print charts.", "This device prints charts. Charts are not printed.", "conflict"),
        (
            "Find devices that print charts.",
            "This device prints charts. Charts are not printed by the other device.",
            "supported",
        ),
        ("Find filters that remove dust.", "Arc is a filter. The dust removes it.", "insufficient"),
        ("Find fabrics with a stripe.", "This fabric has a stripe. It can never have a stripe.", "conflict"),
        ("Find fabrics with a stripe.", "This fabric has a stripe. It may not have one by next year.", "supported"),
    ],
)
def test_critical_alternations(request_text, text, verdict):
    from app.agent.adaptive.adjudication import review, verify_review

    spec = compile_request(request_text)
    facts = [Passage(subject="Arc", text=text, source="current")]
    judgment = review(spec, "Arc", facts, now=5)
    assert judgment.decision.status == verdict
    assert verify_review(spec, "Arc", facts, judgment, now=5)


def test_least_expensive_real_disclosure_can_resolve_an_alternative():
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find filters with a cap or (a ring and a shell).")
    facts = [Passage(subject="Arc", text="This filter has a mesh.", source="current")]
    observed = review(spec, "Arc", facts, now=30, counterfactual=True)
    assert observed.decision.status == Status.UNKNOWN
    assert [spec.nodes[n].text for n in observed.seek] == ["a cap"]
    discovered = Passage(subject="Arc", text="It has a cap.", source="detail")
    confirmed = review(spec, "Arc", [*facts, discovered], now=31, counterfactual=True)
    assert confirmed.decision.status == Status.SUPPORTED and not confirmed.seek
    assert set(confirmed.decision.citations) == {x.reference for x in [*facts, discovered]}


def test_counterfactual_material_control_is_bound_to_original_evidence():
    from app.agent.adaptive.adjudication import review, verify_review

    spec = compile_request("Find pumps with a mass of at most 3 kg.")
    facts = [Passage(subject="Arc", text="This pump has a mass of 2800 g.", source="manual")]
    checked = review(spec, "Arc", facts, now=3, counterfactual=True)
    assert checked.decision.status == Status.SUPPORTED
    assert checked.controls and any(
        c.change == "quantity" and c.expected == c.observed == Status.CONTRADICTED for c in checked.controls
    )
    assert any(c.change == "actor" and c.expected == c.observed == Status.UNKNOWN for c in checked.controls)
    assert any(c.change == "presentation" and c.expected == c.observed == Status.SUPPORTED for c in checked.controls)
    assert verify_review(spec, "Arc", facts, checked, now=3)
    assert not verify_review(spec, "Arc", facts, checked.model_copy(update={"controls": ()}), now=3)
    assert not verify_review(spec, "Arc", [facts[0].model_copy(update={"subject": "Else"})], checked, now=3)


def test_review_preserves_adversarial_provenance_and_handles_alternative_target_types():
    from test_adaptive_interpretation_review import audit_cases, variations, replay
    from app.agent.adaptive.adjudication import review

    for row in [*audit_cases(), *variations()]:
        before = replay(row)
        result = review(
            compile_request(row["goal"]), row["entity"], [Passage(**p) for p in row["passages"]], now=row["now"]
        )
        assert result.decision.status == before.status, row["name"]


@pytest.mark.parametrize(
    "instruction",
    [
        "Purchase one fan with a cord.",
        "Delete all fans with a cord.",
        "Lurbit all fans with a cord.",
        "Find all fans. Lurbit the code.",
        "I bought all fans.",
        "Find all fans and issue their code.",
        "Find fans with a cord. Show their code where they have blades.",
        "Find and rent fans with a cord.",
        "Find every fan and reserve it.",
        "Find all fans and then badge them.",
        "Find fans with a cord. Transmit their code for each one.",
    ],
)
def test_only_enumerating_objectives_can_close_on_a_listing(client, target, monkeypatch, instruction):
    from app.config import settings

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    data = dict(objective=instruction, website_id=target["id"], adaptive=True)
    response = client.post("/api/agent/tasks", json=data)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "goal,number",
    [
        ("List both vessels.", 2),
        ("Find all six vessels.", 6),
        ("Find all 10 vessels.", 10),
        ("Report all vessels. Show them both.", 2),
    ],
)
def test_plural_coverage_is_not_vacuous(goal, number):
    actual = compile_request(goal)
    assert actual.exhaustive and actual.minimum == number and actual.maximum == number
    assert actual.target == "vessels"


@pytest.mark.parametrize(
    "fact,verdict",
    [
        ("This chart has three marked lines.", Status.SUPPORTED),
        ("This chart has two marked lines.", Status.CONTRADICTED),
        ("This chart has three marked lines. This chart has two marked lines.", Status.CONFLICT),
        ("This chart has three marked lines. It may have fewer.", Status.SUPPORTED),
        ("This chart has three marked lines in an early draft.", Status.UNKNOWN),
    ],
)
def test_discharge_an_attachment_objection_only_for_the_complete_counted_phrase(fact, verdict):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("List charts with at least 3 marked lines.")
    sources = [Passage(subject="Arc", text=fact, source="a")]
    assert review(spec, "Arc", sources, now=1).decision.status == verdict


@pytest.mark.parametrize(
    "body,expected",
    [
        ("This motor activates the alarm if pressure falls.", "supported"),
        ("If pressure falls, this motor activates the alarm.", "supported"),
        ("This motor activates the alarm unless pressure falls.", "insufficient"),
        ("This motor activates the alarm only if pressure falls.", "insufficient"),
        ("This motor activates the alarm if voltage falls.", "insufficient"),
        ("This motor activates the alarm if pressure falls below zero.", "insufficient"),
        ("A different motor activates the alarm if pressure falls.", "insufficient"),
        ("This motor might activate the alarm if pressure falls.", "insufficient"),
        ("This motor activated the alarm if pressure falls.", "insufficient"),
        ("This motor activates the alarm if pressure does not fall.", "insufficient"),
        (
            "This motor activates the alarm if pressure falls. It does not activate the alarm if pressure falls.",
            "conflict",
        ),
        ("This motor activates the alarm if pressure falls. Voltage falls.", "supported"),
    ],
)
def test_conditional_support_is_about_a_rule_not_an_occurrence(body, expected):
    from app.agent.adaptive.adjudication import review, verify_review

    task = compile_request("Find motors that activate the alarm if pressure falls.")
    readings = [Passage(subject="Arc", source="manual", text=body)]
    verdict = review(task, "Arc", readings, now=5)
    assert verdict.decision.status == expected
    assert verify_review(task, "Arc", readings, verdict, now=5)
    if verdict.decision.status == Status.SUPPORTED:
        by_fact = {f.node: f for f in verdict.decision.findings}
        clause = next(i for i, n in enumerate(task.nodes) if n.op == "if")
        assert by_fact[clause].status == Status.SUPPORTED
        assert by_fact[clause].ids("support") == tuple(p.reference for p in readings)
        assert all(by_fact[k].status == Status.UNKNOWN for k in task.nodes[clause].children)
        assert clause in {c.node for c in verdict.checks if c.pivotal}


@pytest.mark.parametrize(
    "purpose,statement,expected",
    [
        ("unless", "unless", "supported"),
        ("if", "unless", "insufficient"),
        ("only if", "if", "insufficient"),
        ("only if", "only if", "supported"),
        ("when", "if", "supported"),
        ("if", "when", "supported"),
    ],
)
def test_rules_preserve_direction_under_different_operators(purpose, statement, expected):
    from app.agent.adaptive.adjudication import review

    task = compile_request(f"Find birds that dive {purpose} rain falls.")
    item = Passage(text=f"This bird dives {statement} rain falls.", source="x", subject="Arc")
    assert review(task, "Arc", [item], now=8).decision.status == expected


def test_negated_facts_do_not_license_a_rule_even_when_quoted_in_full():
    from app.agent.adaptive.adjudication import review

    task = compile_request("Find lights that glow if mist rises.")
    for text in (
        "This light does not glow if mist rises.",
        "This light never glows if mist rises.",
        "If mist rises, another light glows.",
        "This light will glow if mist rises.",
    ):
        item = Passage(text=text, source="x", subject="Arc")
        assert review(task, "Arc", [item], now=8).decision.status != Status.SUPPORTED


def test_unconditional_property_and_conditional_assurance_need_separate_proof():
    from app.agent.adaptive.adjudication import review

    task = compile_request("Find lights that fold and glow if mist rises.")
    for text, expected in [
        ("This light folds and glows if mist rises.", "insufficient"),
        ("This light folds. It glows if mist rises.", "supported"),
        ("This light glows if mist rises.", "insufficient"),
    ]:
        item = Passage(text=text, subject="Arc", source="x")
        assert review(task, "Arc", [item], now=2).decision.status == expected


@pytest.mark.browser
@pytest.mark.parametrize("answer", ["", "Limit the scope to this page."])
async def test_review_is_still_required_on_replay_and_cannot_change_scope(
    client,
    target,
    observed_site,  # noqa: F811
    answer,
):
    import asyncio
    from sqlalchemy import select
    from app.agent.api import task_output
    from app.db import AgentStep, AgentTask, Job, transaction
    from app.jobs import claim
    from app.worker import execute
    from test_adaptive_inventory import OBJECTIVE

    pages, visits = observed_site
    response = client.post(
        "/api/agent/tasks",
        json=dict(
            website_id=target["id"],
            objective=OBJECTIVE,
            adaptive=True,
            mode="assisted",
            max_steps=5,
        ),
    )
    identifier = response.json()["id"]
    job = asyncio.create_task(execute(*claim()))
    reviewed = []
    async with asyncio.timeout(30):
        while not job.done():
            await asyncio.sleep(0.08)
            sid = client.get("/api/agent/tasks/" + identifier).json().get("pending_step_id")
            if sid and sid not in reviewed:
                reviewed.append(sid)
                assert (
                    client.post(
                        f"/api/agent/tasks/{identifier}/review",
                        json=dict(step_id=sid, approved=True, answer=answer),
                    ).status_code
                    == 200
                )
        await job
    assert reviewed
    with transaction() as db:
        current = db.get(Job, identifier)
        task = db.get(AgentTask, identifier)
        if answer:
            assert visits == [("GET", "/copper")]
            assert not task_output(current, task)["execution"]["coverage_verified"]
        else:
            assert task_output(current, task)["execution"]["coverage_verified"]
            first = db.scalar(select(AgentStep).where(AgentStep.id == reviewed[0]))
            first.approved = None
            assert not task_output(current, task)["execution"]["coverage_verified"]


@pytest.mark.browser
async def test_live_target_change_vetoes_the_proposed_read(client, target, observed_site, monkeypatch):  # noqa: F811
    from app.agent.controller import Controller
    from app.db import Website, transaction
    from test_adaptive_inventory import run

    calls = 0
    inspect = Controller.observe

    async def narrow(controller, **options):
        nonlocal calls
        calls += 1
        if calls == 2:
            with transaction() as db:
                website = db.get(Website, target["id"])
                website.configuration = {**website.configuration, "excluded_patterns": ["*"]}
        return await inspect(controller, **options)

    monkeypatch.setattr(Controller, "observe", narrow)
    response = await run(client, target)
    assert observed_site[1] == [("GET", "/copper")]
    assert not response["execution"]["coverage_verified"]


@pytest.mark.parametrize("adverb", ["", "either "])
@pytest.mark.parametrize("negative", ["do not have", "don't have", "must not have"])
def test_negated_shared_possession(negative, adverb):
    from app.agent.adaptive.adjudication import review

    definition = compile_request(f"Find all fans that {negative} {adverb}a cord or a battery.")
    assert not definition.clarification
    for first, second, state in [
        ("a", "a", Status.CONTRADICTED),
        ("no", "a", Status.CONTRADICTED),
        ("a", "no", Status.CONTRADICTED),
        ("no", "no", Status.SUPPORTED),
    ]:
        data = Passage(source="a", subject="Arc", text=f"This fan has {first} cord. It has {second} battery.")
        assert review(definition, "Arc", [data], now=1).decision.status == state


@pytest.mark.parametrize("tail", ["The previous sentence is false.", "That claim was retracted."])
def test_unresolved_correction_prevents_relying_on_a_quote(tail):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find all lockers with a latch.")
    material = Passage(subject="K", source="one", text=f"This locker has a latch. {tail}")
    result = review(spec, "K", [material], now=1)
    assert result.decision.status == Status.UNKNOWN
    # An attribution of uncertainty must itself be traceable. A retracted
    # claim cannot be used on either side of the factual decision.
    assert result.decision.citations == (material.reference,)
    assert all(not f.ids("support") and not f.ids("opposition") for f in result.decision.findings)
    assert all(f.ids("qualification") == (material.reference,) for f in result.decision.findings)


@pytest.mark.parametrize(
    "requirement,observation,wanted",
    [
        ("preserve all seals", "preserves seals", "insufficient"),
        ("preserve all seals", "preserves rare seals", "insufficient"),
        ("preserve all seals", "preserves all rare seals", "insufficient"),
        ("preserve all seals", "preserves every seal", "supported"),
        ("preserve each seal", "preserves all seals", "supported"),
        ("preserve all seals", "preserves some but not all seals", "contradicted"),
        ("preserve all seals", "preserves all seals except wax seals", "contradicted"),
        ("do not preserve seals", "does not preserve all seals", "insufficient"),
        ("do not preserve seals", "does not preserve each seal", "insufficient"),
        ("do not preserve seals", "preserves no seals", "supported"),
        ("do not preserve seals", "preserves only wax seals", "contradicted"),
        ("lend maps to Nora", "lends Nora maps", "supported"),
        ("lend maps to Nora", "lends Milo maps", "insufficient"),
        ("lend maps to Nora", "lends Nora map covers", "insufficient"),
    ],
)
def test_quantified_objects_remain_bound_to_the_right_actor(requirement, observation, wanted):
    from app.agent.adaptive.adjudication import review

    spec = compile_request(f"Find archives that {requirement}.")
    passage = Passage(subject="Arc", source="one", text=f"Arc is an archive. Arc {observation}.")
    assert review(spec, "Arc", [passage], now=1).decision.status == wanted


@pytest.mark.parametrize("owner,expected", [("Arc’s", "supported"), ("Someone's", "insufficient")])
def test_possessive_speaker_must_match_the_relative_role(owner, expected):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find archives whose curators preserve seals.")
    item = Passage(subject="Arc", source="one", text=f"Arc is an archive. {owner} curators preserve seals.")
    assert review(spec, "Arc", [item], now=2).decision.status == expected


def test_direct_conflicting_rules_seek_that_dispute_before_a_trigger():
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find engines that stop if pressure drops.")
    text = "This engine stops if pressure drops. It does not stop if pressure drops."
    judged = review(spec, "Arc", [Passage(subject="Arc", source="x", text=text)], now=2)
    assert judged.decision.status == Status.CONFLICT
    assert all(spec.nodes[i].op == "if" for i in judged.seek)
    assert judged.seek


@pytest.mark.parametrize(
    "link",
    [
        "and preferably have maps and must have guards",
        "and preferably have maps, and must have guards",
        "and optionally have maps, with guards required",
        ". Prefer maps and they must have guards",
    ],
)
def test_a_preference_cannot_absorb_a_later_requirement(link):
    from app.agent.adaptive.adjudication import review

    goal = f"Find archives that preserve seals {link}."
    spec = compile_request(goal)
    assert not any("guards" in a for a in spec.roles()["optional"])
    assert any("guards" in a for a in spec.roles()["mandatory"])
    record = Passage(subject="Arc", source="one", text="Arc is an archive. Arc preserves seals. Arc has no guards.")
    assert review(spec, "Arc", [record], now=5).decision.status != Status.SUPPORTED


@pytest.mark.parametrize(
    "goal,text",
    [
        ("Find engines with mass under 2 kg.", "This engine has a mass of 1 kg, which excludes a 2 kg part."),
        ("Find engines with mass under 2 kg.", "This engine has a mass of 1 kg, at minimum."),
        ("Find engines with mass under 2 kg.", "This engine has a mass of 1 kg, plus another 2 kg."),
        ("Find archives with exactly 5 seals.", "This archive has 5 seals and 2 additional seals."),
        ("Find archives that preserve seals.", "This archive preserves seals, subject to approval."),
        ("Find archives that preserve seals.", "This archive preserves seals; only if funded."),
        ("Find archives that preserve seals.", "This archive preserves seals; if funded."),
        ("Find archives that preserve seals.", "This archive preserves seals; pending approval."),
        ("Find archives that preserve seals.", "This archive preserves seals; or does not."),
        ("Find archives that preserve seals.", "This archive has preserved seals."),
        ("Find archives that currently preserve seals.", "This archive can preserve seals."),
        (
            "Find archives that preserve seals.",
            "This archive preserves seals. It does not preserve seals. This claim about Nora is false.",
        ),
    ],
)
def test_a_dependent_qualifier_cannot_be_deleted_by_splitting(goal, text):
    from app.agent.adaptive.adjudication import review

    spec = compile_request(goal)
    row = Passage(subject="Arc", source="x", text=text)
    assert review(spec, "Arc", [row], now=2).decision.status != Status.SUPPORTED


@pytest.mark.parametrize(
    "request_text,accepted",
    [
        ("List pigments. Give each one's Width.", True),
        ("List pigments. Give an assistant access.", False),
        ("List pigments and give Tom some shares.", False),
    ],
)
def test_secondary_listing_obligations_are_read_only(request_text, accepted):
    from app.agent.adaptive.contract import specification

    assert (not specification(request_text, (), {}, [])["ambiguities"]) == accepted


@pytest.mark.parametrize("where", ["heading", "label", "text", "context", "unrelated"])
def test_implicit_reporting_day_follows_the_entire_record(where):
    from app.agent.adaptive.inventory import Sheet, passages

    now = 1767441600
    note = "Open today"
    source = Sheet(
        url="https://local.invalid",
        step=1,
        at=now,
        usable=True,
        read=dict(heading=note if where == "heading" else "Archives", context=[note] if where == "context" else []),
    )
    label = note if where == "label" else "About"
    text = "This archive is open" + (" today" if where == "text" else "")
    row = dict(
        role="row",
        name="Arc",
        offsets={label: 0},
        text="",
        quote=text,
        fields={label: text},
        binding="k",
        truncated=False,
    )
    facts = passages([(source, row)])
    assert len(facts) == 1 and facts[0].obstacle("Arc", now) is None
    assert facts[0].obstacle("Arc", now + 86400) == (None if where == "unrelated" else "expired")


@pytest.mark.parametrize("edge", ["on", "after"])
def test_exclusive_lower_dates_must_not_prove_a_future_occurrence(edge):
    from app.agent.adaptive.adjudication import review

    now = 1767441600
    question = compile_request("Find archives that Nora funded after 2026-01-02.")
    text = f"Arc is an archive. Nora funded Arc {edge} 2026-01-03."
    material = Passage(subject="Arc", source="one", text=text, observed_at=now)
    assert review(question, "Arc", [material], now=now).decision.status == (
        "supported" if edge == "on" else "insufficient"
    )


@pytest.mark.parametrize(
    "request_text,fact,expected",
    [
        ("with curators who preserve seals", "Arc has curators. Arc preserves seals.", "insufficient"),
        ("with curators who preserve seals", "Arc has curators. Its curators preserve seals.", "supported"),
        (
            "with curators who preserve seals",
            "Arc has curators. Arc preserves seals. Its curators do not preserve seals.",
            "contradicted",
        ),
        ("with curators who do not preserve seals", "Arc has curators. Its curators preserve seals.", "contradicted"),
        ("that employ curators who preserve seals", "Arc employs curators. Arc preserves seals.", "insufficient"),
        ("that own rooms with guards", "Arc owns rooms. Arc has guards.", "insufficient"),
        ("that share records with museums", "Arc shares records with schools. Arc has museums.", "insufficient"),
        ("that share records with museums", "Arc shares records with museums.", "supported"),
        (
            "that share records with museums or libraries",
            "Arc shares records with schools. Arc has libraries.",
            "insufficient",
        ),
        ("that share records with museums or libraries", "Arc shares records with libraries.", "supported"),
        ("that lend maps to museums or libraries", "Arc has museums. Arc has libraries.", "insufficient"),
        ("that lend maps to museums or libraries", "Arc lends maps to libraries.", "supported"),
        ("that do not preserve any seals or maps", "Arc preserves no seals. Arc preserves maps.", "contradicted"),
        ("that do not preserve any seals or maps", "Arc preserves no seals. Arc preserves no maps.", "supported"),
        ("that do not preserve seals or 2 maps", "Arc preserves no seals. Arc preserves 2 maps.", "unresolved"),
    ],
)
def test_subjects_and_destinations_do_not_float(request_text, fact, expected):
    from app.agent.adaptive.adjudication import review

    spec = compile_request(f"Find archives {request_text}.")
    data = Passage(subject="Arc", source="a", text=f"Arc is an archive. {fact}")
    if any(i.ask for i in spec.issues):
        assert expected in {"unresolved", "insufficient"}
    elif expected == "unresolved":
        assert review(spec, "Arc", [data], now=1).decision.status != Status.SUPPORTED
    else:
        assert review(spec, "Arc", [data], now=1).decision.status == expected


@pytest.mark.browser
@pytest.mark.parametrize(
    "change", ["stop", "cancel", "disabled", "approval", "restriction", "budget", "receipt", "site"]
)
async def test_recheck_prior_authority_at_the_actual_fetch(client, target, observed_site, monkeypatch, change):  # noqa: F811
    import asyncio
    import time
    from test_adaptive_inventory import OBJECTIVE
    from app.agent.adaptive import read_scope
    from app.agent.progress import canonical_url
    from app.db import AgentStep, AgentTask, AutomationControl, Job, PageVisit, transaction
    from app.jobs import claim
    from app.worker import execute

    witness = []
    check = read_scope.check_fetch

    def revoke(runner, url):
        _, sid, _ = runner.read_ticket
        if sid and not witness:
            with transaction() as db:
                j = db.get(Job, runner.id)
                t = db.get(AgentTask, runner.id)
                s = db.get(AgentStep, sid)
                assert j.status == "running" and s.status == "executing" and s.approved is True
                witness.append(url)
                if change == "cancel":
                    j.cancel_requested = True
                elif change == "approval":
                    s.approved = None
                elif change == "restriction":
                    t.memory = {**t.memory, "policy_restrictions": {canonical_url(url): "authorization_restriction"}}
                elif change == "budget":
                    t.memory = {
                        **t.memory,
                        "adaptive_budget": {**t.memory["adaptive_budget"], "deadline": time.time() - 1},
                    }
                elif change == "receipt":
                    db.get(PageVisit, s.observation["visit_id"]).content_hash = "0" * 64
                else:
                    policy = {
                        "stop": {"emergency_stop": True},
                        "disabled": {"disabled": ["agent"]},
                        "site": {"disabled_websites": [j.website_id]},
                    }[change]
                    db.merge(AutomationControl(id=1, policy=policy, revision=1))
        return check(runner, url)

    monkeypatch.setattr(read_scope, "check_fetch", revoke)
    path = "/api/agent/tasks"
    created = client.post(
        path, json=dict(website_id=target["id"], objective=OBJECTIVE, adaptive=True, mode="assisted", max_steps=5)
    )
    assert created.status_code == 201
    path += "/" + created.json()["id"]
    task = asyncio.create_task(execute(*claim()))
    async with asyncio.timeout(40):
        approvals = set()
        while not task.done():
            await asyncio.sleep(0.08)
            sid = client.get(path).json().get("pending_step_id")
            if sid and sid not in approvals:
                approvals.add(sid)
                approved = client.post(path + "/review", json=dict(step_id=sid, approved=True, answer=""))
                assert approved.status_code == 200
        await task
    assert len(witness) == 1
    assert observed_site[1] == [("GET", "/copper")]
    assert not client.get(path).json()["execution"]["coverage_verified"]


@pytest.mark.parametrize(
    "facts,status",
    [
        ("Arc preserves 4 maps and 2 seals.", "supported"),
        ("Arc preserves 4 maps. Arc preserves 2 seals.", "supported"),
        ("Arc preserves 4 maps. Arc has 2 seals.", "insufficient"),
        ("Arc preserves 4 maps. Nora preserves 2 seals.", "insufficient"),
        ("Arc preserves exactly 2 maps and exactly 4 seals.", "contradicted"),
        ("Arc preserves 4 maps and 1 seal.", "contradicted"),
        ("Arc preserves 4 maps and 2 seal covers.", "insufficient"),
        ("Arc has 4 maps and 2 seals.", "insufficient"),
    ],
)
def test_bound_coordinate_counts_preserve_the_predicate(facts, status):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find archives that preserve at least 4 maps and 2 seals.")
    assert not spec.clarification
    item = Passage(source="one", subject="Arc", text=f"Arc is an archive. {facts}")
    assert review(spec, "Arc", [item], now=1).decision.status == status


@pytest.mark.parametrize(
    "facts,expected",
    [
        ("Arc lends maps only to Nora.", "supported"),
        ("Arc lends maps to Nora.", "insufficient"),
        ("Arc lends maps to Nora. Arc also lends maps to Otto.", "contradicted"),
        ("Arc lends maps only to Nora. Arc lends maps to Otto.", "conflict"),
        ("Arc lends maps to Nora. Arc lends other maps to Otto.", "insufficient"),
        ("Arc lends maps to Nora. Arc lends maps to them.", "insufficient"),
        ("Arc lends maps to Nora. Arc lends maps to Nora with Otto.", "insufficient"),
        ("Arc lends maps to Nora. Nora lends maps to Otto.", "insufficient"),
        ("Arc lends maps to Nora. Arc may lend maps to Otto.", "insufficient"),
        ("Arc lends maps to Nora. Arc lends maps to Otto if required.", "insufficient"),
    ],
)
def test_exclusivity_needs_the_same_actor_action_object_and_recipient_role(facts, expected):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find archives that lend maps only to Nora.")
    item = Passage(source="one", subject="Arc", text=f"Arc is an archive. {facts}")
    assert review(spec, "Arc", [item], now=1).decision.status == expected


@pytest.mark.parametrize(
    "subject,assertion,expected",
    [
        ("A permit", "is not required.", "supported"),
        ("A permit", "is required.", "contradicted"),
        ("A permit", "was not required.", "insufficient"),
        ("A permit", "is not required by Arc.", "supported"),
        ("A permit", "is not required by Nora.", "insufficient"),
        ("A permit", "is not required unless it is midnight.", "insufficient"),
        ("A different permit", "is not required.", "insufficient"),
        ("No permit", "is required.", "supported"),
        ("No permit", "is required for members.", "insufficient"),
    ],
)
def test_passive_objection_and_its_subject_stay_bound(subject, assertion, expected):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find every archive that preserves seals and does not require a permit.")
    item = Passage(source="one", subject="Arc", text=f"This archive preserves seals. {subject} {assertion}")
    assert review(spec, "Arc", [item], now=1).decision.status == expected


@pytest.mark.parametrize(
    "statement,status",
    [
        ("This lock has 3-point fastening.", "supported"),
        ("This lock has no fastening.", "contradicted"),
        ("This lock has no extra fastening.", "insufficient"),
        ("This lock has no 2-point fastening.", "insufficient"),
        ("This lock has neither an alarm nor any fastening.", "contradicted"),
        ("This lock has no guard. Its competitor has 3-point fastening.", "insufficient"),
        ("This lock has 3-point fastening for an additional fee.", "insufficient"),
        ("This lock has 3-point fastening and no latch.", "supported"),
        ("This lock will have 3-point fastening.", "insufficient"),
        ("This lock has 3-point fastening only if reinforced.", "insufficient"),
    ],
)
def test_hyphenated_quantity_describes_the_whole_nominal(statement, status):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("List every lock with 3-point fastening.")
    row = Passage(source="one", subject="Arc", text=statement)
    assert review(spec, "Arc", [row], now=3).decision.status == status


@pytest.mark.parametrize(
    "text,status",
    [
        ("This office closes on Tuesdays.", "supported"),
        ("This office closes on Tuesdays only.", "supported"),
        ("This office closes on Mondays.", "insufficient"),
        ("This office closes on Mondays only.", "contradicted"),
        ("This office closes only on Mondays.", "contradicted"),
        ("This office closes on Mondays and opens on Tuesdays.", "insufficient"),
        ("This office closes on Mondays only if unstaffed.", "insufficient"),
        ("This office closes on Mondays only in winter.", "insufficient"),
        ("This office closes on Tuesdays only when unstaffed.", "insufficient"),
        ("Arc closes on Mondays only. Another office closes on Tuesdays.", "contradicted"),
    ],
)
def test_recurring_day_binds_to_the_specified_event(text, status):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Find offices that close on Tuesdays.")
    row = Passage(source="one", subject="Arc", text=text)
    assert review(spec, "Arc", [row], now=3).decision.status == status


@pytest.mark.parametrize(
    "head,rest",
    [
        ("active today", "with no fee"),
        ("available today", "with no minimum duration"),
        ("active", "with guards"),
    ],
)
def test_predicative_adjective_does_not_own_a_separate_attribute(head, rest):
    spec = compile_request(f"I want valves {head} {rest}.")
    assert spec.roles()["mandatory"] == ["valves", head, rest]


@pytest.mark.parametrize(
    "header,expected",
    [
        ("Public offices", "contradicted"),
        ("Other houses", "insufficient"),
        ("Public offices in 1992", "insufficient"),
        ("", "insufficient"),
    ],
)
def test_a_matching_heading_can_disambiguate_a_short_subject(header, expected):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Which public offices close on Tuesdays and issue passes?")
    material = Passage(
        subject="Arc", source="one", heading=header, text="This office issues passes but closes on Fridays only."
    )
    assert review(spec, "Arc", [material], now=1).decision.status == expected


@pytest.mark.parametrize(
    "statement",
    [
        "This manager locks access and preserves seals.",
        "These couriers bring mail and preserve seals.",
        "This separate agency makes molds and preserves seals.",
        "This other archive opens now and preserves seals.",
    ],
)
def test_a_demonstrative_may_point_to_another_noun(statement):
    from app.agent.adaptive.adjudication import review

    goal = compile_request("Find archives that preserve seals.")
    p = Passage(subject="Arc", source="x", text="Arc is an archive. " + statement)
    assert review(goal, "Arc", [p], now=1).decision.status == Status.UNKNOWN


@pytest.mark.parametrize(
    "statement",
    [
        "This other archive opens now. It preserves seals.",
        "Another archive opens now. It preserves seals.",
        "Arc group stores documents and preserves seals.",
        "Arc group stores documents. It preserves seals.",
        "This archive contractor works and preserves seals.",
        "This archive contractor works. It preserves seals.",
        "This archive contractor works. They preserve seals.",
        "This archive contractor works. They are reliable. It preserves seals.",
    ],
)
def test_subject_identity_never_follows_a_prefix_alone(statement):
    from app.agent.adaptive.adjudication import review

    goal = compile_request("Find archives that preserve seals.")
    p = Passage(subject="Arc", source="x", text="Arc is an archive. " + statement)
    assert review(goal, "Arc", [p], now=1).decision.status == Status.UNKNOWN


@pytest.mark.parametrize(
    "goal,text,expected",
    [
        ("Find fans with a cord and a case.", "This fan has a cord. It has a case.", "polarity"),
        ("Find fans without drums.", "This fan has no drums.", "polarity"),
        ("Find pumps with mass under 8 kg.", "This pump has a mass of 5200 g.", "measured_value"),
        ("Find pumps with exactly 3 ports.", "This pump has 3 ports.", "measured_value"),
        ("Find pumps that stop if pressure rises.", "This pump stops if pressure rises.", "rule"),
    ],
)
def test_sensitivity_rereads_a_minimal_altered_assertion(monkeypatch, goal, text, expected):
    from app.agent.adaptive import adjudication

    observed = []
    both = adjudication._roles

    def capture(spec, entity, facts, *args, **kwargs):
        observed.append([p.text for p in facts])
        return both(spec, entity, facts, *args, **kwargs)

    monkeypatch.setattr(adjudication, "_roles", capture)
    spec = compile_request(goal)
    row = Passage(subject="Arc", source="one", text=text)
    j = adjudication.review(spec, "Arc", [row], now=1)
    assert j.decision.status == Status.SUPPORTED
    assert any(c.change == expected and c.observed == c.expected == Status.CONTRADICTED for c in j.controls)
    assert len(observed) <= 4
    assert any(a and a[0].strip() != text for a in observed)
    assert j.decision.observations == (row.reference,)


def test_a_reader_blind_to_a_material_reversal_loses_the_finding(monkeypatch):
    from app.agent.adaptive import adjudication

    spec = compile_request("Find fans with a cord and a case.")
    text = "This fan has a cord. It has a case."
    facts = [Passage(subject="Arc", source="one", text=text)]
    both = adjudication._roles

    def immovable(spec, entity, inputs, *args, **kwargs):
        if inputs and "no cord" in inputs[0].text or inputs and "no case" in inputs[0].text:
            inputs = facts
        return both(spec, entity, inputs, *args, **kwargs)

    monkeypatch.setattr(adjudication, "_roles", immovable)
    assert adjudication.review(spec, "Arc", facts, now=3, counterfactual=False).decision.status == Status.SUPPORTED
    revised = adjudication.review(spec, "Arc", facts, now=3)
    assert revised.decision.status == Status.UNKNOWN
    assert revised.seek and [e for e in revised.controls if e.observed != e.expected]


@pytest.mark.browser
async def test_damaged_source_receipt_refuses_an_assisted_grant(client, target, observed_site):  # noqa: F811
    import asyncio
    from app.db import AgentStep, PageVisit, transaction
    from app.jobs import claim
    from app.worker import execute
    from test_adaptive_inventory import OBJECTIVE

    created = client.post(
        "/api/agent/tasks",
        json=dict(website_id=target["id"], objective=OBJECTIVE, mode="assisted", adaptive=True, max_steps=5),
    )
    identifier = created.json()["id"]
    url = "/api/agent/tasks/" + identifier
    execution = asyncio.create_task(execute(*claim()))
    try:
        async with asyncio.timeout(30):
            while not (sid := client.get(url).json().get("pending_step_id")):
                assert not execution.done()
                await asyncio.sleep(0.1)
            with transaction() as db:
                step = db.get(AgentStep, sid)
                saved = step.observation
                visit = db.get(PageVisit, saved["visit_id"])
                original = visit.content_hash
                visit.content_hash = "1" * 64
            answer = dict(step_id=sid, approved=True, answer="")
            assert client.post(url + "/review", json=answer).status_code == 409
            with transaction() as db:
                step = db.get(AgentStep, sid)
                assert step.approved is None
                db.get(PageVisit, saved["visit_id"]).content_hash = original
                step.observation = {}
            assert client.post(url + "/review", json=answer).status_code == 409
            assert client.post(url + "/review", json={**answer, "approved": False}).status_code == 200
            await execution
    finally:
        if not execution.done():
            execution.cancel()
            await asyncio.gather(execution, return_exceptions=True)
    assert observed_site[1] == [("GET", "/copper")]


def test_proofs_of_exclusions_and_inclusions_cannot_borrow_a_retired_step():
    from types import SimpleNamespace
    from app.agent.adaptive.delivery import check_proof_steps

    steps = [SimpleNamespace(id=i, status="succeeded") for i in range(1, 4)]
    result = {"evidence": [{"step_id": 1}], "directory": {"reviews": [{"sources": [{"step_id": 2}]}]}}
    steps[2].status = "interrupted"
    check_proof_steps(steps, result)
    for state in ("failed", "observed", "interrupted"):
        for idx in (0, 1):
            steps[idx].status = state
            with pytest.raises(ValueError):
                check_proof_steps(steps, result)
            steps[idx].status = "succeeded"
    with pytest.raises(ValueError):
        check_proof_steps(steps[:1], result)


@pytest.mark.parametrize(
    ("ask", "proof", "expected"),
    [
        ("Is the seal intact?", "The seal is intact.", "supported"),
        ("Is the seal intact?", "The seal was intact.", "insufficient"),
        ("Is the seal intact?", "The seal is not intact.", "contradicted"),
        ("Is the seal not intact?", "The seal is intact.", "contradicted"),
        ("Is the seal intact?", "The seal is intact unless opened.", "insufficient"),
        ("Is the seal intact?", "The old seal is intact.", "insufficient"),
        ("Is the seal intact?", "The seal is intact. The seal is not intact.", "conflict"),
        ("Is the seal intact?", "The seal is intact. But the seal may now be broken.", "insufficient"),
        (
            "Are both hinges sealed or held in place by a pin?",
            "Both hinges are sealed or held in place by a pin.",
            "supported",
        ),
        ("Does the mechanism open at dawn?", "The mechanism opens at dawn.", "supported"),
        ("Does the mechanism open at dawn?", "The mechanism does not open at dawn.", "contradicted"),
        ("Does the mechanism open at dawn?", "The mechanism opened at dawn.", "insufficient"),
        ("Does the mechanism open at dawn?", "The mechanism opens only after dawn.", "insufficient"),
        ("Did the valve open?", "The valve opened.", "supported"),
        ("Did the valve open?", "The valve did not open.", "contradicted"),
        ("Does Arc control the process?", "Arc controls the process.", "supported"),
        ("Does Arc control the process?", "Arc designs tools to control the process.", "insufficient"),
        ("Does Arc control the process?", "Ray controls the process.", "insufficient"),
        ("Is the span at least 4 m long?", "The span is 401 cm long.", "supported"),
        ("Is the span at least 4 m long?", "The span is 399 cm long.", "contradicted"),
        ("Is the span at least 4 m long?", "The span is 401 cm wide.", "insufficient"),
        ("Is the span at least 4 m long?", "The span is 401 cm long only in summer.", "insufficient"),
        ("Check whether the cabin has two beds.", "The cabin has two beds.", "supported"),
        ("Check if the cabin has two beds.", "The cabin has two beds if requested.", "insufficient"),
        ("Can it supply power?", "It can supply power.", "supported"),
        ("Can it supply power?", "It cannot supply power.", "contradicted"),
        ("Can it supply power?", "It could supply power.", "insufficient"),
        ("Can it supply power?", "Users say it can supply power.", "insufficient"),
        ("Can it supply power?", "It can supply power?", "insufficient"),
        ("Can it supply power?", "It can supply power. Correction: we were wrong.", "insufficient"),
    ],
)
def test_direct_factual_inquiry_retains_subject_predicate_and_modality(ask, proof, expected):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.adjudication import review, verify_review
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.read_scope import listing_request

    plan = compile_request(ask)
    assert listing_request(plan)
    row = Passage(subject="Arc", text=proof, source="x")
    decision = review(plan, "Arc", [row], now=12)
    assert decision.decision.status == expected
    if expected != "insufficient":
        assert decision.decision.citations == (row.reference,)
    assert verify_review(plan, "Arc", [row], decision, now=12)
    assert review(plan, "Arc", [row.model_copy(update={"subject": "Else"})], now=12).decision.status == "insufficient"


def test_factual_inquiry_cannot_substitute_for_a_compound_request():
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.adjudication import review
    from app.agent.adaptive.requirements import compile_request

    plan = compile_request("Is the seal intact? Record its location.")
    assert len(plan.atoms) > 1 or plan.clarification or plan.roles()["fields"]
    row = Passage(subject="Arc", text="The seal is intact.", source="x")
    assert review(plan, "Arc", [row], now=12).decision.status != "supported" or plan.roles()["fields"]


@pytest.mark.parametrize(
    ("ask", "proof", "want"),
    [
        ("Does Bela own a compass?", ["Bela owns a compass.", "Bela doesn't own a compass."], "conflict"),
        ("Is Bela an author?", ["Bela is an author.", "Bela isn't an author."], "conflict"),
        ("Was the line closed?", ["The line wasn't closed."], "contradicted"),
        ("Is the load not over 10 kg?", ["The load is not over 12 kg."], "insufficient"),
        ("Is the load not over 10 kg?", ["The load is 9 kg."], "supported"),
        ("Is the load not over 10 kg?", ["The load is not over 8 kg."], "supported"),
        ("Is the load not over 10 kg?", ["The load is 11 kg."], "contradicted"),
        ("Is the park open in 2025?", ["The park is open in 2026."], "insufficient"),
        ("Has Bela been ill since 2021?", ["Bela has been ill since 2024."], "insufficient"),
        ("Is the output exactly 5 MW?", ["The output is exactly 5 mW."], "contradicted"),
        ("Does the generator supply 5 MW at 2 kV?", ["The generator supplies 5 mW at 2 kV."], "insufficient"),
        ("Is the output 40 mW?", ["The output is 0.04 W."], "supported"),
        ("Is the bridge longer than 5 km?", ["The bridge is longer than 6 km."], "insufficient"),
        ("Is the slope steeper than 5%?", ["The slope is steeper than 6%."], "insufficient"),
        ("Is the valve open?", ["The valve is open. The valve isn't open."], "conflict"),
        ("Is the dye blue?", ["The dye is blue.", "The dye isn't completely blue."], "insufficient"),
        ("Is the area at least 2 m2?", ["The area is 12 m3."], "insufficient"),
        (
            "Is the tower at least 4 m high?",
            ["The tower is 4 m high.", "The tower isn't at least 4 m high."],
            "conflict",
        ),
    ],
)
def test_predicate_scope_does_not_reduce_units_or_polarity(ask, proof, want):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.adjudication import review
    from app.agent.adaptive.requirements import compile_request

    plan = compile_request(ask)
    rows = [Passage(subject="Bela", text=quote, source=str(i)) for i, quote in enumerate(proof)]
    verdict = review(plan, "Bela", rows, now=8)
    assert verdict.decision.status == want, verdict.decision


@pytest.mark.parametrize(
    ("ask", "proof", "want"),
    [
        ("Is Sol a geologist?", ["Is Sol a geologist"], "insufficient"),
        ("Is the 10 kg parcel insured?", ["The 20 kg parcel is insured."], "insufficient"),
        ("Was the 2025 model released?", ["The 2026 model was released."], "insufficient"),
        ("Does Sol sell 5 kg bags?", ["Sol sells 10 kg bags."], "insufficient"),
        ("Is the mill open?", ["The mill is open. The mill is not open!"], "conflict"),
        ("Could you tell me if Sol is a geologist?", ["Sol is a geologist."], "supported"),
        ("Tell me whether Sol is a geologist.", ["Sol is not a geologist."], "contradicted"),
        ("Can the truck carry 500 kg?", ["The truck can carry 500 kg.", "The truck cannot carry 500 kg."], "conflict"),
        ("Was the bridge open until 2020?", ["The bridge was open in 2018."], "insufficient"),
        ('Is the case-sensitive tag "Open"?', ['The case-sensitive tag is "OPEN".'], "insufficient"),
        ("Can the pump deliver at least 500 L?", ["The pump can deliver 100 L."], "insufficient"),
        ("Can the pump deliver 500 L?", ["The pump can deliver 500 L. Is that true?"], "insufficient"),
        ("Is the mill open?", ["The mill is open.", "Correction. The mill is closed."], "insufficient"),
        ("Is the mill open?", ["The mill is open.", "The mill is closed now."], "insufficient"),
        ("Is the mill open?", ["The mill is open.", "The mill is closed."], "insufficient"),
        ("Is the mill open?", ["The mill is open.", "The map is new."], "supported"),
    ],
)
def test_inquiry_with_timing_argument_changes_and_reversal(ask, proof, want):
    test_predicate_scope_does_not_reduce_units_or_polarity(ask, proof, want)


@pytest.mark.parametrize(
    ("ask", "text", "want"),
    [
        ("Did Ina leave?", "Ina left.", "supported"),
        ("Did Ina sing?", "Ina sang.", "supported"),
        ("Did Ina sing?", "Ina sung.", "insufficient"),
        ("Does Ina sing?", "Ina sang.", "insufficient"),
        ("Did Ina sing?", "Ina sings.", "insufficient"),
        ("Did Ina leave?", "Ina leaves.", "insufficient"),
        ("Can some carts turn?", "Some carts cannot turn.", "insufficient"),
        ("Do some assemblies begin at noon?", "Some assemblies do not begin at noon.", "insufficient"),
        ("Are a few units broken?", "A few units are not broken.", "insufficient"),
        ("Are any of them old?", "Any of them are not old.", "insufficient"),
        ("Are all units sealed?", "All units are sealed.", "supported"),
    ],
)
def test_partial_quantification_and_tense(ask, text, want):
    test_predicate_scope_does_not_reduce_units_or_polarity(ask, [text], want)


@pytest.mark.parametrize(
    ("ask", "text", "expected"),
    [
        ("Is the ride free if the bag is under 5 kg?", "The ride is free if the bag is under 8 kg.", "supported"),
        ("Is the ride free if the bag is under 5 kg?", "The ride is free if the bag is under 3 kg.", "insufficient"),
        (
            "Is the ride free only if the bag is under 5 kg?",
            "The ride is free only if the bag is under 3 kg.",
            "insufficient",
        ),
        (
            "Is the ride free only if the bag is under 5 kg?",
            "The ride is free only if the bag is under 10 kg.",
            "insufficient",
        ),
        (
            "Is the ride free unless the bag is under 5 kg?",
            "The ride is free unless the bag is under 3 kg.",
            "insufficient",
        ),
        ("Is a pass issued when the load is 5 kg?", "A pass is issued when the load is 3 kg.", "insufficient"),
        ("Is each load that is under 5 kg weighed?", "Each load that is under 3 kg is weighed.", "insufficient"),
        ("Does the assembly weigh more than 5 kg?", "The assembly weighs 5001 g.", "supported"),
        ("Does the assembly weigh more than 5 kg?", "The assembly weighs 5 kg.", "insufficient"),
        ("Are there fewer than 50 items?", "There are at most 40 items.", "supported"),
        ("Is the output higher than 5 MW?", "The output is higher than 2 MW.", "insufficient"),
    ],
)
def test_strengthening_a_precondition_is_not_proof(ask, text, expected):
    test_predicate_scope_does_not_reduce_units_or_polarity(ask, [text], expected)


@pytest.mark.browser
async def test_inspect_one_published_observation_in_context_never_changes_a_receipt(client, target, observed_site):  # noqa: F811
    from app.db import AgentTask, Job, AgentStep, transaction
    from app.config import settings
    from test_adaptive_inventory import run
    from conftest import OTHER_AUTH

    pages, hits = observed_site
    pages["/copper"] = """<main><h1>Rigs</h1><p>2 records</p>
    <article><h2>Moss</h2><p>This rig lifts cargo.</p></article>
    <article><h2>Bay</h2><p>This rig lifts cargo at dawn.</p></article></main>"""
    outcome = await run(client, target, "Find all rigs.")
    result = outcome["result"]
    assert outcome["status"] == "completed", outcome.get("error")
    digest = result["evaluator_digest"]
    sid = result["evidence"][0]["step_id"]
    identifier = outcome["id"]
    path = "/api/agent/tasks/" + identifier + "/check-evidence"
    question = dict(subject="Moss", question="Does this rig lift cargo?", evaluator_digest=digest)
    assert client.post(path, headers=OTHER_AUTH, json=question).status_code == 404
    with transaction() as db:
        job = db.get(Job, identifier)
        receipt = deepcopy(job.execution_state)
        prior = deepcopy(db.get(AgentTask, identifier).memory)

    def check(**changes):
        return client.post(path, json={**question, **changes})

    answer = check()
    assert answer.status_code == 200, answer.text
    read = answer.json()
    assert read["status"] == "supported" and read["steps"] == [sid]
    assert read["scope"] == "recorded_evidence"
    assert read["evaluator_digest"] == digest
    assert check(subject="Bay").json()["status"] == "insufficient"
    assert check(question="Does this rig not lift cargo?").json()["status"] == "contradicted"
    assert check(subject="Pine").status_code == 409
    assert check(evaluator_digest="d" * 64).status_code == 409
    assert check(question="Change the record").status_code == 422
    assert check(question="Does this rig lift cargo? Then perform the task.").status_code == 422
    assert check(secret="value").status_code == 422
    assert hits == [("GET", "/copper")]
    with transaction() as db:
        task = db.get(AgentTask, identifier)
        assert task.result == result and task.memory == prior
        assert db.get(Job, identifier).execution_state == receipt
    cfg = settings()
    cfg.adaptive_intelligence = False
    try:
        assert check().status_code == 409
    finally:
        cfg.adaptive_intelligence = True
    with transaction() as db:
        db.get(AgentStep, sid).observation = {}
    assert check().status_code == 409


@pytest.mark.parametrize(
    ("request_text", "affirmation", "expect"),
    [
        (
            "Which teams cast circles and always mark the start if the ground is wet?",
            "This team casts circles and always marks the start if the ground is wet.",
            True,
        ),
        (
            "Which teams cast circles and always mark the start if the ground is wet?",
            "This team casts circles and always marks the start only if the ground is wet.",
            False,
        ),
        (
            "Which teams cast circles and always mark the start if the ground is wet?",
            "This team casts circles and always marks the start if the ground is damp.",
            False,
        ),
        (
            "Which teams cast circles and always mark the start if the ground is wet?",
            "This team casts circles and always marks the start if the ground is wet and flat.",
            False,
        ),
        (
            "Which machines cut white cloth and fold it on Fridays?",
            "This machine cuts white cloth and folds it on Fridays.",
            True,
        ),
        (
            "Which machines cut white cloth and fold it on Fridays?",
            "This machine cuts white cloth. Another machine folds it on Fridays.",
            False,
        ),
        (
            "Which machines cut white cloth and fold it on Fridays?",
            "This machine cuts white cloth and folds it on Fridays if requested in advance.",
            False,
        ),
        (
            "Find teams that process values and store results every week.",
            "This team processes values and stores results every week.",
            True,
        ),
        (
            "Find teams that process values and store results every week.",
            "Our team processes values and the lead stores results every week.",
            False,
        ),
        (
            "Find teams that process values and store results every week.",
            "This team processed values and stored results every week.",
            False,
        ),
        (
            "Find all workers who open the gate and always signal if the road is blocked.",
            "This worker opens the gate and always signals if the road is blocked.",
            True,
        ),
        (
            "Find all workers who open the gate and always signal if the road is blocked.",
            "This worker opens the gate and always signals if the road is blocked. This worker never signals.",
            False,
        ),
        (
            "Find all workers who open the gate and always signal if the road is blocked.",
            "Our supervisor says this worker opens the gate and always signals if the road is blocked.",
            False,
        ),
        (
            "Which vessels carry passengers and stop at every crossing?",
            "This vessel carries passengers and stops at every crossing.",
            True,
        ),
        (
            "Which vessels carry passengers and stop at every crossing?",
            "This vessel carries passengers and stops at every crossing except in winter.",
            False,
        ),
        (
            "Which ledgers trim spaces and always recalculate totals when the month changes?",
            "This ledger trims spaces and always recalculates totals when the month changes.",
            True,
        ),
        (
            "Which ledgers trim spaces and always recalculate totals when the month changes?",
            "If approved, this ledger trims spaces and always recalculates totals when the month changes.",
            False,
        ),
        (
            "Which lamps emit 60 W and alternate between red and blue?",
            "This lamp emits 60 mW and alternates between red and blue.",
            False,
        ),
    ],
)
def test_coordinated_predicate_preserves_entire_arguments(request_text, affirmation, expect):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.adjudication import review, verify_review
    from app.agent.adaptive.requirements import compile_request

    plan = compile_request(request_text)
    material = Passage(subject="Arc", text=affirmation, source="s")
    judgment = review(plan, "Arc", [material], now=1)
    assert (judgment.decision.status == "supported") == expect
    assert verify_review(plan, "Arc", [material], judgment, now=1)
    if expect:
        assert judgment.decision.citations == (material.reference,)
        assert (
            review(plan, "Arc", [material.model_copy(update={"truncated": True})], now=1).decision.status != "supported"
        )
        assert (
            review(plan, "Arc", [material.model_copy(update={"subject": "Rival"})], now=1).decision.status
            != "supported"
        )


@pytest.mark.parametrize(
    "statement",
    [
        "This teaming casts circles and always marks the start if the ground is wet.",
        "This team's casts circles and always marks the start if the ground is wet.",
        "This team cast circles and always mark the start if the ground is wet.",
        "This team casts circles but always marks the start if the ground is wet.",
        "This team casts circles and always marks the start unless the ground is wet.",
        "The team casts circles and sometimes marks the start if the ground is wet.",
        "A former team casts circles and always marks the start if the ground is wet.",
        "This team casts circles and always marks the start if the ground is wet, unless it is dark.",
    ],
)
def test_incomplete_agreement_does_not_bind_an_entity(statement):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Which teams cast circles and always mark the start if the ground is wet?")
    p = Passage(subject="Arc", text=statement, source="x")
    assert review(spec, "Arc", [p], now=1).decision.status != Status.SUPPORTED


@pytest.mark.parametrize(
    ("statement", "expect"),
    [
        ("This archive operated in Neru only from 2020 to 2022.", Status.CONTRADICTED),
        ("This archive operated in Neru only from 2016 to 2018.", Status.CONTRADICTED),
        ("This archive operated in Neru only from 2018 to 2020.", Status.UNKNOWN),
        ("This archive operated in Neru only from 2022 to 2020.", Status.UNKNOWN),
        ("This archive operated in Neru only in 2021.", Status.CONTRADICTED),
        ("This archive operated in Neru only on 2021-02-03.", Status.CONTRADICTED),
        ("This archive operated in Neru only on 2019-02-03.", Status.SUPPORTED),
        ("This archive operated in Neru only in 2019.", Status.SUPPORTED),
        ("This archive operated in Neru from 2020 to 2022.", Status.UNKNOWN),
        ("This archive operated in Neru in 2020.", Status.UNKNOWN),
        ("This archive operated in Renu only from 2020 to 2022.", Status.UNKNOWN),
        ("Another archive operated in Neru only from 2020 to 2022.", Status.UNKNOWN),
        ("This archiving operated in Neru only from 2020 to 2022.", Status.UNKNOWN),
        ("This archive's operated in Neru only from 2020 to 2022.", Status.UNKNOWN),
        ("This archive may have operated in Neru only from 2020 to 2022.", Status.UNKNOWN),
        ("This archive operated in Neru only from 2020 to 2022 hours.", Status.UNKNOWN),
        ("This archive operated in Neru only from 2020 to 2022 if selected.", Status.UNKNOWN),
        ("This archive operated in Neru only from 2030 to 2032.", Status.UNKNOWN),
        ("This archive operated in Neru only from 2020 to 2022 but also in 2019.", Status.UNKNOWN),
        (
            "This archive operated in Neru only from 2020 to 2022. This archive operated in Neru in 2019.",
            Status.CONFLICT,
        ),
    ],
)
def test_exclusive_calendar_event(statement, expect):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Which archives operated in Neru in 2019?")
    p = Passage(subject="Arc", text=statement, source="x", observed_at=1700000000)
    assert review(spec, "Arc", [p], now=1800000000).decision.status == expect


@pytest.mark.parametrize(
    ("actor", "expect"),
    [
        ("This archiving", "insufficient"),
        ("This archive's", "insufficient"),
        ("This archive", "supported"),
        ("These archives", "supported"),
    ],
)
def test_subject_number_is_not_a_genitive_or_participle(actor, expect):
    from app.agent.adaptive.adjudication import review

    spec = compile_request("Which archives operated in Neru in 2019?")
    p = Passage(subject="Arc", text=f"{actor} operated in Neru in 2019.", source="x")
    decision = review(spec, "Arc", [p], now=1800000000).decision
    assert decision.status == expect
