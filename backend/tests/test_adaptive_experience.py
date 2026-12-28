"""Reviewed prior experience cannot carry a category, example or permission."""

from dataclasses import replace
import json

import pytest

from app.agent.adaptive import learning
from app.agent.adaptive.logic import fingerprint
from app.agent.adaptive.requirements import compile_request
from app.config import settings
from conftest import OTHER_AUTH
from test_adaptive_inventory import fixture_server, observed_site  # noqa: F401
from test_adaptive_priority import submit


def test_explicit_retention_and_use_are_different_opt_ins(client, target, monkeypatch):
    cfg = settings()
    for key in ("adaptive_intelligence", "adaptive_learning", "memory_enabled", "agent_memory_enabled"):
        monkeypatch.setattr(cfg, key, True)
    assert submit(client, target, adaptive_experience="record").status_code == 403
    monkeypatch.setattr(cfg, "adaptive_experience", True)
    assert submit(client, target, adaptive_experience="consult", memory_enabled=False).status_code == 422
    assert submit(client, target, adaptive_experience="record", adaptive_learning=False).status_code == 422
    assert submit(client, target, adaptive_experience="automatic").status_code == 422
    assert submit(client, target, adaptive_experience=True).status_code == 422
    for intent in ("record", "consult"):
        r = submit(client, target, adaptive_experience=intent)
        assert r.status_code == 201, r.text
        assert r.json()["options"]["memory_enabled"] is False
        assert r.json()["options"]["adaptive_experience"] == intent
    assert "adaptive_experience" not in submit(client, target).json()["options"]


GOAL = "Find all meters with width at most 12 cm."
OTHER_GOAL = "List three boards with length at most 30 cm."
SCOPE = learning.Cohort("actor", "site", "private-source-job", compile_request(GOAL).identity, "identity")


def examples(count=12, *, scope=SCOPE, flip=False, reverse=False, fresh=False):
    pairs = []
    for i in range(count):
        group = (i % 4 in (2, 3)) if i >= 4 else bool(i % 2)
        name = ("Elm" if fresh else "Copper") + f" {i}"
        if fresh:
            words = "dove saddle ash" if group else "lemon canyon flax"
        else:
            words = "pantry pink oak" if group else "frost pebble fern"
        yes = group ^ (flip and i >= 4) ^ reverse
        card = learning.Card(name, f"s{i}", f"g{i}", f"t{i}", f"{name} {words} version {i}", 101)
        label = learning.Label(scope, card.digest, "match" if yes else "nonmatch",
                               "independent", "receipt", 103, (fingerprint([name, yes]),))
        pairs.append((card, label))
    return pairs


def test_transfer_uses_only_structure_and_the_new_readers_own_observations():
    from app.agent.adaptive import transfer as t

    prior = t.compare(SCOPE, compile_request(GOAL), examples(), now=104)
    assert prior.useful
    serialized = json.dumps(prior.report())
    for secret in ("pink", "Copper", "meters", "pantry", "s0", "width", GOAL, SCOPE.task):
        assert secret not in serialized
    goal = compile_request(OTHER_GOAL)
    now = replace(SCOPE, task="again", evaluator=goal.identity)
    assert prior.structure == t.structure(goal)
    # An unseen vocabulary with a new direction within the current anchors.
    current = examples(scope=now, reverse=True, fresh=True)
    pairs = current[:4]
    cards = [c for c, _ in current[6:]]
    assert t.recommend(now, goal, prior.structure, pairs, cards, now=104) == 2
    assert t.recommend(now, goal, prior.structure, pairs[:2], cards, now=104) is None
    assert t.recommend(now, goal, "0" * 64, pairs, cards, now=104) is None
    assert not t.compare(SCOPE, compile_request(GOAL), examples(flip=True), now=104).useful
    assert prior.structure != t.structure(compile_request(OTHER_GOAL.replace("at most", "at least")))


@pytest.mark.parametrize("change", [
    {"basis": "provisional"}, {"uncertain": True}, {"scope": replace(SCOPE, owner="other")},
    {"scope": replace(SCOPE, workspace="elsewhere")}, {"scope": replace(SCOPE, task="second")},
    {"at": 220}, {"value": "unknown"}, {"references": ()},
])
def test_no_example_transfer_or_untrusted_support(change):
    from app.agent.adaptive import transfer

    pairs = examples()
    c, y = pairs[-1]
    pairs[-1] = c, replace(y, **change)
    with pytest.raises(ValueError):
        transfer.compare(SCOPE, compile_request(GOAL), pairs, now=104)


def populate(pages, *, current=False, changed=False):
    rows = []
    for i in range(12):
        group = i % 4 in (2, 3) if i >= 4 else bool(i % 2)
        ok = group ^ (changed and i >= 4)
        if current:
            name, field = f"New {i}", "Length"
            words = "grey soft wool" if group else "bright yellow metal"
            label, sentence = "Boards", f"This board has a {words} edge."
            value = 16 if ok else 57
        else:
            name, field = f"Old {i}", "Width"
            words = "pale umber slim" if group else "bright orange solid"
            label, sentence = "Meters", f"This meter has a {words} frame."
            value = 11 if ok else 18
        path = f"/profile/{i}"
        rows.append(f'<article><h2><a href="{path}">{name}</a></h2><p>{sentence}</p></article>')
        pages[path] = f"<main><h1>{name}</h1><dl><dt>{field}</dt><dd>{value} cm</dd></dl></main>"
    pages["/copper"] = f"<main><h1>{label}</h1><p>12 records</p>{''.join(rows)}</main>"


@pytest.fixture
def workspace(client, target, observed_site, monkeypatch):  # noqa: F811
    from app.fixture import app
    from starlette.responses import HTMLResponse
    from starlette.routing import Route

    for key in ("adaptive_learning", "memory_enabled", "agent_memory_enabled", "adaptive_experience"):
        monkeypatch.setattr(settings(), key, True)
    pages, visits = observed_site
    populate(pages)

    async def serve(request):
        visits.append((request.method, request.url.path))
        return HTMLResponse(pages[request.url.path])

    monkeypatch.setattr(app.router, "routes", [Route("/profile/{i:int}", serve)] + app.router.routes)
    changes = {k: target[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
    changes.update(base_url=target["base_url"] + "copper", authorized=True)
    changes["configuration"] = {**target["configuration"], "max_pages": 24, "max_duration_seconds": 100,
                                "screenshots": False}
    assert client.patch("/api/websites/" + target["id"], json=changes).status_code == 200
    return pages, visits


async def run(client, target, intent="record", *, goal=GOAL, limit=16):
    from app.jobs import claim
    from app.worker import execute

    req = submit(client, target, objective=goal, adaptive_experience=intent, max_steps=limit)
    assert req.status_code == 201, req.text
    key = req.json()["id"]
    await execute(*claim())
    return client.get(f"/api/agent/tasks/{key}").json()


SKILLS = "/api/skills/v1"
MEMORIES = "/api/memory/v1/memories"


def review(client, skill, action="approve", **kwargs):
    return client.post(
        f"{SKILLS}/{skill['id']}/review",
        json={"revision": skill["revision"], "digest": skill["digest"], "action": action, **kwargs},
    )


@pytest.mark.browser
async def test_human_review_precedes_transfer_and_every_new_result_needs_its_own_proof(client, target, workspace):
    pages, visits = workspace
    initial = await run(client, target)
    assert initial["status"] == "completed", initial.get("error_message")
    assert len(initial["result"]["directory"]["records"]) == 6
    assert initial["learning"]["recorded"] == "proposed"
    skills = client.get(SKILLS).json()
    assert skills["total"] == 1, skills
    [proposed] = skills["items"]
    assert proposed["state"] == "candidate"
    assert proposed["ordering"]["guided"] > proposed["ordering"]["direct"]
    listed = client.get(MEMORIES, params={"namespace": target["id"]}).json()
    [episode] = listed["items"]
    assert episode["category"] == "episodic"
    assert episode["properties"]["outcome"] == "verified"
    for term in ("old 0", "meter", "width", "umber", "/profile/", "frame", "copper"):
        assert term not in json.dumps([proposed, episode]).lower()
    assert client.get(SKILLS, headers=OTHER_AUTH).json()["items"] == []
    assert review(client, proposed).status_code == 409
    populate(pages, current=True)
    visits.clear()
    cold = await run(client, target, "consult", goal=OTHER_GOAL, limit=6)
    assert cold["status"] == "failed"
    assert visits[-1] == ("GET", "/profile/4")
    assert cold["learning"]["experience"]["reason"] == "no_review"
    accepted = review(client, proposed, acknowledge_ordering=True)
    assert accepted.status_code == 200, accepted.text
    assert review(client, proposed, acknowledge_ordering=True).status_code == 409
    visits.clear()
    warm = await run(client, target, "consult", goal=OTHER_GOAL, limit=6)
    assert warm["status"] == "completed", (warm.get("error_message"), warm.get("learning"))
    assert visits[-1] == ("GET", "/profile/6")
    assert len(visits) == 6
    assert warm["learning"]["experience"]["suggested"] == 1
    assert [r["name"] for r in warm["result"]["directory"]["records"]] == ["New 1", "New 3", "New 6"]
    assert all("Old" not in e["quote"] for e in warm["result"]["evidence"])
    assert warm["model_calls"] == 0
    assert client.get(SKILLS).json()["total"] == 1
    assert client.get(MEMORIES, params={"namespace": target["id"]}).json()["total"] == 1


async def activate(client, target):
    result = await run(client, target)
    assert result["status"] == "completed"
    row = client.get(SKILLS).json()["items"][0]
    assert row["state"] == "candidate"
    r = review(client, row, acknowledge_ordering=True)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.browser
async def test_lookalike_cannot_supply_a_verdict_or_feed_itself(client, target, workspace):
    pages, visits = workspace
    approved = await activate(client, target)
    populate(pages, current=True, changed=True)
    visits.clear()
    current = await run(client, target, "consult", goal=OTHER_GOAL, limit=7)
    assert current["status"] == "completed"
    assert visits[-2:] == [("GET", "/profile/6"), ("GET", "/profile/4")]
    assert current["learning"]["experience"] == dict(
        version=approved["version"], suggested=1, positive=0, negative=1, reason="adverse"
    )
    assert {r["name"] for r in current["result"]["directory"]["records"]} == {"New 1", "New 3", "New 4"}
    assert client.get(SKILLS).json()["total"] == 1


@pytest.mark.browser
async def test_explicit_rollback_retirement_and_deletion(client, target, workspace):
    from app.db import MemoryTombstone, transaction

    pages, visits = workspace
    original = await activate(client, target)
    later = await activate(client, target)
    [live, older] = client.get(SKILLS).json()["items"]
    assert (live["version"], older["version"]) == (later["version"], original["version"])
    assert [live["state"], older["state"]] == ["active", "superseded"]
    assert review(client, original, "rollback", acknowledge_ordering=True).status_code == 409
    assert review(client, older, "rollback").status_code == 409
    back = review(client, older, "rollback", acknowledge_ordering=True)
    assert back.status_code == 200
    assert back.json()["state"] == "active"
    assert review(client, back.json(), "retire").json()["state"] == "retired"
    [other, retired] = client.get(SKILLS).json()["items"]
    assert review(client, retired, "rollback", acknowledge_ordering=True).status_code == 409
    assert review(client, other, "rollback", acknowledge_ordering=True).status_code == 200
    params = {"namespace": target["id"]}
    memories = client.get(MEMORIES, params=params).json()["items"]
    chosen = next(r for r in memories if r["source_job_id"] == later["source_job_id"])
    url = f"{MEMORIES}/{chosen['id']}"
    assert client.delete(url, params=params, headers=OTHER_AUTH).status_code == 404
    assert client.delete(url, params=params).status_code == 204
    with transaction() as db:
        assert db.query(MemoryTombstone).filter_by(memory_id=chosen["id"]).count() >= 2
    assert client.get(SKILLS).json()["total"] == 1
    populate(pages, current=True)
    visits.clear()
    cold = await run(client, target, "consult", goal=OTHER_GOAL, limit=6)
    assert cold["status"] == "failed" and visits[-1] == ("GET", "/profile/4")
    assert cold["learning"]["experience"]["reason"] == "no_review"


@pytest.mark.browser
@pytest.mark.parametrize("change", ["retire", "modify_source", "delete", "feedback", "disable", "expiry"])
async def test_revalidate_between_checkpoint_and_handoff(client, target, workspace, monkeypatch, change):
    import time

    from app.agent.runner import AgentRunner
    from app.agent.adaptive import priority
    from app.db import AgentTask, MemoryEntry, transaction

    # Exercise the dispatch guard even if the CPU is under load.
    monkeypatch.setattr(priority, "_direct_cost", lambda book: 2_000_000)

    pages, visits = workspace
    approved = await activate(client, target)
    populate(pages, current=True)
    visits.clear()
    checkpoint = AgentRunner.checkpoint
    fired = []

    async def change_after_selection(runner, controller):
        await checkpoint(runner, controller)
        if not fired and getattr(runner, "ordering_pending", None):
            fired.append(True)
            params = {"namespace": target["id"]}
            [episode] = client.get(MEMORIES, params=params).json()["items"]
            url = f"{MEMORIES}/{episode['id']}"
            if change == "retire":
                assert review(client, approved, "retire").status_code == 200
            if change == "delete":
                assert client.delete(url, params=params).status_code == 204
            if change == "feedback":
                assert client.put(url + "/feedback", params=params, json=dict(
                    revision=episode["revision"], helpful=False
                )).status_code == 200
            if change == "disable":
                monkeypatch.setattr(settings(), "agent_memory_enabled", False)
            if change == "expiry":
                with transaction() as db:
                    db.get(MemoryEntry, episode["id"]).expires_at = time.time() - 1
            if change == "modify_source":
                with transaction() as db:
                    task = db.get(AgentTask, approved["source_job_id"])
                    task.result = {**task.result, "evidence": []}
            fired.append("done")

    monkeypatch.setattr(AgentRunner, "checkpoint", change_after_selection)
    answer = await run(client, target, "consult", goal=OTHER_GOAL, limit=6)
    assert fired == [True, "done"], answer.get("learning")
    assert ("GET", "/profile/6") not in visits
    assert answer["status"] != "completed"
    assert not (answer.get("result") or {}).get("verification", {}).get("complete")


@pytest.mark.parametrize("suffix", [
    " Do not use memory.", " Do not retain any information.", " Don't use previous examples.",
    " Never save my experience.", " Do not store or share this search.", " Do not learn from this task.",
    " No use of prior strategies.", " No retention.",
])
def test_user_restrictions_cannot_be_overridden_by_a_recording_option(client, target, monkeypatch, suffix):
    for key in ("adaptive_intelligence", "adaptive_experience", "adaptive_learning", "memory_enabled"):
        monkeypatch.setattr(settings(), key, True)
    for mode in ("record", "consult"):
        r = submit(client, target, objective=GOAL + suffix, adaptive_experience=mode)
        assert r.status_code == 422, suffix

def test_positive_block_averages_cannot_hide_a_failed_first_displacement():
    from app.agent.adaptive import transfer

    pairs = []
    for (card, label), phrase, outcome in zip(
        examples(), "SSBBABBBBSAB", "110010000010", strict=True
    ):
        detail = {"S": "silver wheels", "B": "black tires", "A": "silver alloy wheels"}[phrase]
        card = replace(card, text=f"{card.entity} is a bicycle with {detail}.")
        label = replace(label, card=card.digest, value="match" if outcome == "1" else "nonmatch")
        pairs.append((card, label))
    spec = compile_request(GOAL)
    order = transfer.rank(SCOPE, spec, transfer.structure(spec), pairs[:4], [c for c, _ in pairs[4:]], now=104)
    assert order and order[0] != 0 and not pairs[4+order[0]][1].positive and pairs[4][1].positive
    assert not transfer.compare(SCOPE, spec, pairs, now=104).useful

def test_replay_cannot_push_a_zero_margin_record_ahead_of_a_losing_one():
    from app.agent.adaptive import transfer
    spec = compile_request(GOAL)
    pairs = []
    for (card, label), phrase, outcome in zip(
        examples(), "SSBBSSSSSBWB", "110010001010", strict=True
    ):
        detail = {"S": "silver wheels", "B": "black tires", "W": "white frame"}[phrase]
        card = replace(card, text=f"{card.entity} is a bicycle with {detail}.")
        label = replace(label, card=card.digest, value="match" if outcome == "1" else "nonmatch")
        pairs.append((card, label))
    assert not transfer.compare(SCOPE, spec, pairs, now=104).useful


@pytest.mark.browser
async def test_later_contrary_experience_blocks_the_earlier_strategy(client, target, workspace):
    pages, visits = workspace
    await activate(client, target)
    populate(pages, changed=True)
    negative = await run(client, target)
    assert negative["status"] == "completed"
    assert negative["learning"]["recorded"] == "episode"
    [older] = client.get(SKILLS).json()["items"]
    assert not older["compatible"]
    assert older["unavailable_reason"] == "adverse_replay"
    assert review(client, older, "rollback", acknowledge_ordering=True).status_code == 409
    populate(pages, current=True)
    visits.clear()
    cold = await run(client, target, "consult", goal=OTHER_GOAL, limit=6)
    assert cold["status"] == "failed"
    assert cold["learning"]["experience"]["reason"] == "no_review"
    assert visits[-1] == ("GET", "/profile/4")
