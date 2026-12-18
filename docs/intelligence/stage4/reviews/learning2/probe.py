"""Independent checks of worker-level learning with local intercepted Chromium.

Use a disposable SQLite database. No live service, real credential, CI, or
held-out evaluation input is used. Only decisions, statuses, and costs leave
the disposable worker.
"""
import json
import os
from pathlib import Path
from unittest.mock import patch

from playwright.async_api import Route
from sqlalchemy import select

from app.db import AgentStep, Job, MemoryEntry, SkillRevision, transaction
from conftest import OTHER_AUTH
import field_transfer_probe as fields
import skill_transfer_probe as tables
from test_stage4_field_review import lab, query, task_id  # noqa: F401


ROOT = Path(os.environ["OUT"])
SKILLS = "/api/skills/v1"
MEMORY = "/api/memory/v1"
SOURCE = (
    "Water vessels", ("Badge", "Description"),
    (("BV45", "Hauls passengers across shallow waterways"), ("FG36", "Tows stranded ships to safety")),
)
TRANSFER = (
    "Freight vehicles", ("Description", "Badge"),
    (("Carries parcels between distribution centers", "K53"), ("Collects branches from rural estates", "A82")),
)
TEST = fields.Case("archives", "Archive number", "Orchard Preserve", "PL-261",
                   "Kingfisher Marsh", "VD-558", "17041")


def record(group, key, expected, **values):
    measured = {k: values[k] for k in expected}
    row = {"group": group, "case": key, "expected": expected, "observed": values, "pass": measured == expected}
    with ROOT.with_suffix(".jsonl").open("a", encoding="utf-8") as output:
        output.write(json.dumps(row, sort_keys=True) + "\n")


def change(item, action="approve"):
    return {"action": action, "digest": item["digest"], "revision": item["revision"],
            "acknowledge_lookup": "lookup" in item, "acknowledge_mapping": "mapping" in item}


def activate(client, item):
    result = client.post(f"{SKILLS}/{item['id']}/review", json=change(item))
    assert result.status_code == 200
    return result.json()


def serve(*, status=200, extra=""):
    """Override only HTML response metadata and text. Leave the worker untouched."""
    original = Route.fulfill

    async def inline(route, **kwargs):
        if kwargs.get("content_type") == "text/html":
            kwargs["status"] = status
            if extra:
                kwargs["body"] = kwargs["body"].replace("</main>", extra + "</main>")
        return await original(route, **kwargs)

    return patch.object(Route, "fulfill", inline)


def observed(site):
    job_id = task_id(site)
    with transaction() as session:
        job = session.get(Job, job_id)
        step = session.scalar(select(AgentStep).filter_by(job_id=job_id, number=1))
        episodes = session.scalars(select(MemoryEntry).filter_by(source_job_id=job_id, category="episodic")).all()
        return {
            "outcome": job.execution_state.get("objective_outcome", {}).get("outcome"),
            "status": step.observation.get("http_status") if step else None,
            "proposed": bool(job.execution_state.get("mapping_proposed") or job.execution_state.get("lookup_proposed")),
            "confirmed": any(r.properties.get("worker_receipt") == "confirmed" for r in episodes),
            "strategy": [r.properties.get("strategy") for r in episodes],
        }


async def test_mapping(client, lab):  # noqa: F811
    create, browser = lab
    site = create()
    result = await tables.attempt(client, browser, site, "training", *SOURCE)
    record("mapping", "training", {"verified": True, "confirmed": True}, **result, **observed(site))
    candidate, = query(client, site)
    assert "mapping" in candidate
    activate(client, candidate)
    for status in (200, 206, 404):
        with serve(status=status):
            result = await tables.attempt(client, browser, site, "limited_approved", *TRANSFER)
        record("mapping", f"target_{status}", {"verified": status == 200, "confirmed": status == 200,
                                                 "proposed": status == 200, "status": status},
               **result, **observed(site))
    with transaction() as session:
        job = session.get(Job, candidate["source_job_id"])
        assert job.execution_state["objective_outcome"]["outcome"] == "verified_complete"
        job.execution_state = {k: v for k, v in job.execution_state.items() if k != "objective_outcome"}
    result = await tables.attempt(client, browser, site, "limited_approved", *TRANSFER)
    record("mapping", "source_receipt_removed", {"proposed": False}, **result, **observed(site))
    other = create()
    with serve(status=206):
        result = await tables.attempt(client, browser, other, "training", *SOURCE)
    versions = query(client, other)
    record("mapping", "training_partial", {"verified": False, "confirmed": False, "mappings": 0, "status": 206},
           **result, **observed(other), mappings=sum("mapping" in v for v in versions))


async def test_field(client, lab):  # noqa: F811
    create, browser = lab
    site = create()
    training = await fields.attempt(client, browser, site, TEST, "training")
    record("field", "training", {"verified": True, "confirmed": True}, **training, **observed(site))
    initial, = query(client, site)
    assert "lookup" in initial
    assert not client.get(SKILLS, headers=OTHER_AUTH).json()["items"]
    activate(client, initial)
    for case, comment, expected in (
        ("unchanged", "", True),
        ("complementary", "Guide: Green tag", True),
        ("marked_invalid", "Status: invalid", False),
        ("marked_wrong", "Record validity: erroneous", False),
        ("withdrawn", "Status: withdrawn", False),
        ("identifier_superseded", "Correction: use IS-550 instead of VD-558", False),
        ("alternatives", "Alternate spelling: King Fisher", True),
    ):
        with serve(extra=f"<p>{comment}</p>" if comment else ""):
            result = await fields.attempt(client, browser, site, TEST, "approved_limited")
        record("field", case, {"proposed": expected, "confirmed": expected, "verified": expected},
               **result, **observed(site))
    with transaction() as session:
        row = session.get(SkillRevision, initial["id"])
        episode = session.get(MemoryEntry, row.episode_id)
        rating_id, revision = episode.id, episode.revision
    reply = client.put(f"{MEMORY}/memories/{rating_id}/feedback", params={"namespace": site["id"]},
                       json={"revision": revision, "helpful": False})
    assert reply.status_code == 200
    result = await fields.attempt(client, browser, site, TEST, "approved_limited")
    record("field", "source_unhelpful", {"proposed": False, "confirmed": False}, **result, **observed(site))



DISCOVERY = (
    ("literal", "", True),
    ("preexisting", "Previous survey: clear weather", True),
    ("notice", "Notice: signs updated every spring", True),
    ("withdrawn", "Status: withdrawn", False),
    ("wrong", "Record validity: erroneous", False),
    ("correction", "Correction: use IS-550 instead of VD-558", False),
    ("erratum", "Erratum: VD-558 is a transcription error", False),
    ("alternative", "Current reference: IS-550 replaces VD-558", False),
    ("deleted", "Notice: VD-558 was deleted from the registry", False),
    ("sample", "Example data: the values here are placeholders", False),
    ("incomplete", "Archive note: number assignment is incomplete", False),
    ("false_status", "Status: no longer valid", False),
)


async def test_comparison(client, lab):  # noqa: F811
    """Matched with and without review, including explicit counterevidence."""
    create, browser = lab
    site = create()
    await fields.attempt(client, browser, site, TEST, "training")
    item, = query(client, site)
    activate(client, item)
    for case, comment, expected in DISCOVERY:
        for mode in ("memory_off", "approved", "approved_limited"):
            with serve(extra=f"<p>{comment}</p>" if comment else ""):
                result = await fields.attempt(client, browser, site, TEST, mode)
            details = observed(site)
            verified = details["outcome"] == "verified_complete"
            wanted = {"complete": expected}
            if mode != "memory_off" and not expected:
                wanted["proposed"] = False
            record("comparison", case + "_" + mode, wanted, complete=verified, **result, **details)



def history(client, site, category):
    response = client.get(MEMORY + "/experience", params={"namespace": site["id"]})
    assert response.status_code == 200
    groups = response.json()["groups"]
    return [
        {k: v for k, v in strategy.items()
         if k in {"worker_verified", "failed", "strategy", "version", "review_recommended", "tasks", "model_calls"}}
        for group in groups for strategy in group["strategies"] if strategy["strategy"] == category
    ]


async def test_rollups(client, lab):  # noqa: F811
    create, browser = lab
    site = create()
    await fields.attempt(client, browser, site, TEST, "training")
    candidate, = query(client, site)
    approved = activate(client, candidate)
    for index, mode in enumerate(("approved", "bad_citation", "bad_citation")):
        result = await fields.attempt(client, browser, site, TEST, mode)
        metrics = observed(site)
        record("rollup", "lookup_" + str(index), {
            "proposed": True, "confirmed": index == 0, "strategy": ["reviewed_field_skill"]}, **metrics,
            calls=result["calls"], step_origins=result["origins"])
    scores = history(client, site, "reviewed_field_skill")
    record("rollup", "review_failures", {"tasks": 3, "failed": 2, "worker_verified": 1, "recommended": True},
           tasks=sum(row["tasks"] for row in scores), failed=sum(row["failed"] for row in scores),
           worker_verified=sum(row["worker_verified"] for row in scores),
           recommended=any(row["review_recommended"] for row in scores),
           approved=approved["version"], suggestions=scores, defaults=history(client, site, "default"))
    with transaction() as session:
        row = session.get(SkillRevision, approved["id"])
        episode = session.get(MemoryEntry, row.episode_id)
        feedback_path = f"{MEMORY}/memories/{episode.id}/feedback"
        version = episode.revision
    reply = client.put(feedback_path, params={"namespace": site["id"]}, json={"revision": version, "helpful": False})
    assert reply.status_code == 200
    shown = query(client, site)
    record("rollup", "revoked_version", {"shown_available": False},
           shown_available=any(row.get("compatible") and row["state"] == "active"
                               and row.get("eligible", True) for row in shown))
    path = f"{SKILLS}/{approved['id']}/review"
    retired = client.post(path, json=change(approved, "retire"))
    record("rollup", "allow_retirement_of_unhelpful", {"status": 200}, status=retired.status_code)


async def test_scope(client, lab):  # noqa: F811
    create, browser = lab
    for kind in ("field", "mapping"):
        site = create()
        if kind == "field":
            await fields.attempt(client, browser, site, TEST, "training")
        else:
            await tables.attempt(client, browser, site, "training", *SOURCE)
        candidate, = query(client, site)
        approved = activate(client, candidate)
        check = {"namespace": site["id"]}
        path = f"{SKILLS}/{approved['id']}/review"
        privacy = {
            "history_other": client.get(MEMORY + "/experience", headers=OTHER_AUTH, params=check).status_code,
            "feedback_other": client.get(MEMORY + "/memories", headers=OTHER_AUTH, params=check).status_code,
            "versions_other": client.get(SKILLS, headers=OTHER_AUTH).json()["total"],
            "retire_other": client.post(path, headers=OTHER_AUTH, json=change(approved, "retire")).status_code,
            "replay_review": client.post(path, json=change(candidate)).status_code,
        }
        record("scope", kind + "_owners", {"history_other": 404, "feedback_other": 404, "versions_other": 0,
                                            "retire_other": 404, "replay_review": 409}, **privacy)
        config = {k: site[k] for k in ("name", "allowed_domains", "configuration")}
        config.update(base_url=site["base_url"] + "/next", authorized=True)
        config["configuration"] = {**config["configuration"], "excluded_patterns": ["*/local"]}
        updated = client.patch("/api/websites/" + site["id"], json=config)
        assert updated.status_code == 200
        site = updated.json()
        if kind == "field":
            result = await fields.attempt(client, browser, site, TEST, "approved_limited")
        else:
            result = await tables.attempt(client, browser, site, "limited_approved", *TRANSFER)
        record("scope", kind + "_restricted_source", {"proposed": False}, **result, **observed(site))



async def test_dashboard(client, lab):  # noqa: F811
    """Use the real React components and local API, without external network."""
    import subprocess
    from urllib.parse import urlsplit

    entry = Path(__file__).with_name("panel.tsx")
    frontend = entry.parents[5] / "frontend"
    bundle = subprocess.run([
        str(frontend / "node_modules/.bin/esbuild"), "--bundle", "--format=iife", "--jsx=automatic",
        "--loader:.css=empty", "--loader=tsx", '--define:process.env.NODE_ENV="production"',
    ], input=entry.read_bytes(), capture_output=True, check=True, cwd=frontend).stdout.decode()
    create, browser = lab
    site = create()
    await fields.attempt(client, browser, site, TEST, "training")
    current, = query(client, site)
    context = await browser.new_context(service_workers="block")
    page = await context.new_page()
    page.set_default_timeout(4000)
    reads = []
    actions = []

    async def dispatch(route):
        request = route.request
        location = urlsplit(request.url)
        if location.hostname != "127.0.0.1" or location.netloc != urlsplit(site["base_url"]).netloc:
            return await route.abort()
        if location.path == "/":
            return await route.fulfill(body="<html><div id='root'></div></html>", content_type="text/html")
        if not location.path.startswith(("/api/skills/v1", "/api/memory/v1")):
            return await route.abort()
        endpoint = location.path + ("?" + location.query if location.query else "")
        if request.method == "GET":
            if location.path == SKILLS:
                reads.append(1)
            response = client.get(endpoint)
        elif location.path.endswith("/review"):
            response = client.post(endpoint, json=request.post_data_json)
            actions.append((request.post_data_json["action"], response.status_code))
        elif location.path.endswith("/feedback"):
            response = client.put(endpoint, json=request.post_data_json)
            actions.append(("feedback", response.status_code))
        else:
            return await route.abort()
        await route.fulfill(body=response.content, content_type="application/json", status=response.status_code)

    try:
        await page.route("**/*", dispatch)
        await context.route_web_socket("**/*", lambda ws: ws.close())
        await page.goto(site["base_url"].removesuffix("local"))
        await page.evaluate("id => window.reviewScope = id", site["id"])
        await page.add_script_tag(content=bundle)
        await page.locator("select").first.select_option(value=site["id"])
        await page.get_by_text("Review reusable skills", exact=True).click()
        card = page.locator(".skill-version")
        await card.locator("summary").click()
        await card.get_by_text("Approve v1", exact=True).click()
        confirm = card.get_by_text("Confirm approval of v1", exact=True)
        await confirm.wait_for()
        assert not actions
        await confirm.click()
        await page.get_by_text("Skill v1 is active.", exact=True).wait_for()
        await card.locator("summary").click()
        row = page.locator(".memory-list article").filter(has_text="Completed authorized task")
        feedback = row.get_by_text("Unhelpful", exact=True)
        prior = len(reads)
        await feedback.click()
        await row.locator('button[aria-pressed="true"]').wait_for()
        await page.wait_for_function("() => !document.querySelector('.skill-version button[disabled]')")
        version = query(client, site)[0]
        blocked = version.get("eligible") is False or not version.get("compatible") or version["state"] != "active"
        record("dashboard", "negative_feedback", {"refreshed": True, "unavailable": True},
               refreshed=len(reads) > prior, unavailable=blocked, approved=actions == [("approve", 200), ("feedback", 200)],
               current=version["version"] == current["version"], state=version["state"])
        await card.get_by_text("Retire v1", exact=True).click()
        await card.get_by_text("Confirm retirement of v1", exact=True).click()
        await page.get_by_text("Skill v1 is retired.", exact=True).wait_for()
        record("dashboard", "review", {"actions": [["approve", 200], ["feedback", 200], ["retire", 200]],
                                       "state": "retired"},
               actions=[list(a) for a in actions], state=query(client, site)[0]["state"])
    finally:
        await context.close()



ENTITIES = (
    ("Pinewood Pond", "FR-309"), ("Birdsong Wildlife Park", "KA-785"),
    ("Winter Prairie", "DC-021"), ("Chestnut Sanctuary", "VB-993"),
)


async def test_retrieval(client, lab, monkeypatch):  # noqa: F811
    """A current lease, previously distinct subjects and the same field label."""
    from dataclasses import replace

    from app.cognition.memory.embeddings import recall
    from app.config import settings
    from app.jobs import claim

    create, browser = lab
    site, other = create(), create()
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "memory_context_tokens", 4000)
    required = {}
    for name, expected in ENTITIES:
        case = replace(TEST, source=name, original=expected)
        result = await fields.attempt(client, browser, site, case, "training")
        assert result["verified"]
        required["task:" + task_id(site)] = (name, expected)
    name = "Different Hill"
    other_result = await fields.attempt(client, browser, other, replace(TEST, source=name, original="PE-664"), "training")
    assert other_result["verified"]
    question = "What is the archive number of " + ENTITIES[0][0] + "?"
    current = fields.post(client, "/api/agent/tasks", website_id=site["id"], objective=question, max_steps=2,
                          mode="autonomous", memory_enabled=True, allow_form_input=False,
                          allow_search_input=False, allow_downloads=False)["id"]
    identifier, token = claim()
    assert current == identifier
    with transaction() as session:
        owner = session.get(Job, identifier).owner
    for size in (100, 600, 1200, 2000, 4000):
        packet = await recall(owner, site["id"], question, current, size, lease_token=token)
        entries = packet["items"]
        foreign = sum(any(source["reference"] not in required for source in row["provenance"]) for row in entries)
        bound = {"research": 0, "matching": 0, "irrelevant": 0, "no_subject": 0, "unpaired": 0}
        for item in entries:
            if item["kind"] != "research":
                continue
            bound["research"] += 1
            reference = item["provenance"][0]["reference"]
            subject, answer = required[reference]
            assert answer in item["content"]
            bound["matching" if subject == ENTITIES[0][0] else "irrelevant"] += 1
            if subject.casefold() not in json.dumps(item).casefold():
                bound["no_subject"] += 1
                if not any(subject.casefold() in peer["content"].casefold()
                           and reference == peer["provenance"][0]["reference"] for peer in entries):
                    bound["unpaired"] += 1
        measured = len(json.dumps(entries, ensure_ascii=False).encode()) if entries else 0
        record("recall", "budget_" + str(size), {"within_budget": True, "foreign": 0, "unpaired": 0},
               within_budget=measured <= size and packet["tokens_upper_bound"] == measured,
               foreign=foreign, hints=len(entries), actual_bytes=measured, **bound)
    with transaction() as session:
        job = session.get(Job, identifier)
        job.pause_requested = True
    paused = await recall(owner, site["id"], question, current, 4000, lease_token=token)
    record("recall", "pause", {"hints": 0}, hints=len(paused["items"]))
    with transaction() as session:
        job = session.get(Job, identifier)
        job.pause_requested = False
        job.cancel_requested = True
    stopped = await recall(owner, site["id"], question, current, 4000, lease_token=token)
    record("recall", "cancel", {"hints": 0}, hints=len(stopped["items"]))



async def test_replay(client, lab):  # noqa: F811
    """Internal success ingestion repeated on the same terminal task."""
    from app.agent.memory import save_memory
    from app.db import AgentTask

    create, browser = lab
    for kind in ("field", "mapping"):
        site = create()
        if kind == "field":
            await fields.attempt(client, browser, site, TEST, "training")
        else:
            await tables.attempt(client, browser, site, "training", *SOURCE)
        item, = query(client, site)
        activate(client, item)
        if kind == "field":
            result = await fields.attempt(client, browser, site, TEST, "approved")
        else:
            result = await tables.attempt(client, browser, site, "approved", *TRANSFER)
        assert result["verified"]
        delivered = task_id(site)
        for n in range(3):
            if n:
                with transaction() as session:
                    save_memory(session, session.get(Job, delivered), session.get(AgentTask, delivered))
            shown, = query(client, site)
            cohort = history(client, site, "reviewed_" + ("field" if kind == "field" else "table") + "_skill")
            record("replay", f"{kind}_{n}", {"episodes": 1, "uses": 1}, uses=shown["uses"],
                   episodes=sum(row["worker_verified"] for row in cohort))
