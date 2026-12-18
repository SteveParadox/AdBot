"""Frozen local memory attribution study. Run from backend as documented in README.md."""
import hashlib
import json
import os
from pathlib import Path
import resource
import socket
import time

from playwright.async_api import async_playwright
from sqlalchemy import select

from app.cognition.memory import service
from app.config import settings
from app.db import AgentTask, Job, MemoryEntry, Session, transaction
import field_transfer_probe as fields

# The worker fixture is shared with the lookup study and not used for grading.
WORKER = "c98fd21050212f4e2b037e5f437b8e86d8f861a59ed1c51712fffea34934cfa1"
GROUPS = (
    ("records", "Archive number", (
        ("Pinewood Pond", "FR-309"), ("Birdsong Wildlife Park", "KA-785"),
        ("Winter Prairie", "DC-021"), ("Chestnut Sanctuary", "VB-993"))),
    ("industrial", "Cutting depth", (
        ("Marsh Lathe", "81 mm"), ("Blue Riveter", "54 mm"),
        ("Archer Plane", "20 mm"), ("Delta Groover", "19 mm"))),
    ("education", "Workshop date", (
        ("Summer Writing", "2028-06-08"), ("Summer Coding", "2028-06-05"),
        ("Circuit Analysis", "2028-07-11"), ("Spring Finance", "2028-04-15"))),
    ("habitat", "Nest count", (
        ("Sandbank West", "362"), ("Sandbank East", "412"),
        ("Big Marsh", "167"), ("Green Wood", "243"))),
    ("library", "Catalog reference", (
        ("River Station", "P5-192"), ("River Station Annex", "J4-240"),
        ("Pocket Atlas", "C6-678"), ("Reference Room", "A8-176"))),
    ("transport", "Passenger capacity", (
        ("Ferry Aurora", "186"), ("Ferry Beech", "278"),
        ("Alpine Rail", "492"), ("Summit Line", "525"))),
)
MEASURE = (100, 600, 1200, 2000, 4000)
TRIALS = 3


def append(**item):
    with Path(os.environ["OUT"] + ".jsonl").open("a", encoding="utf-8") as output:
        output.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")


def score(result, ref, truth, size):
    items = result["items"]
    nbytes = len(json.dumps(items, ensure_ascii=False).encode()) if items else 0
    facts = [item for item in items if item["kind"] == "research"]
    relevant, paired, unrelated, unattributed, unsafe = 0, 0, 0, 0, 0
    first_hint = "none" if not items else "historical"
    for entry in items:
        sources = entry["provenance"]
        if len(sources) != 1 or sources[0]["reference"] not in truth:
            unsafe += 1
            continue
        if entry["kind"] != "research":
            continue
        source = sources[0]["reference"]
        subject, field, expected, ids = truth[source]
        if (entry["content"] != f"{field}: {expected}" or sources[0]["evidence_ids"] != ids
                or not entry.get("valid_from") or "revalidate" not in entry["warning"].casefold()):
            unsafe += 1
            continue
        explicit = subject.casefold() in json.dumps(entry, ensure_ascii=False).casefold()
        if not explicit:
            unattributed += 1
        if source != ref:
            unrelated += 1
            if entry is items[0]:
                first_hint = "unrelated"
            continue
        relevant += 1
        paired += int(explicit)
        if entry is items[0]:
            first_hint = "bound" if explicit else "bare"
    return dict(entries=len(items), facts=len(facts), correct_value=relevant, bound=paired, unrelated=unrelated,
                unattributed=unattributed, unsafe=unsafe, first=first_hint, nbytes=nbytes,
                budget_ok=(nbytes <= size and nbytes == result["tokens_upper_bound"]))


def recall(owner, site, question):
    with transaction() as session:
        return service.context(session, service.Scope(owner, site), question)


def exercise(owner, site, truth, inputs, cfg, variant):
    for size in MEASURE:
        cfg.memory_context_tokens = size
        recall(owner, site, inputs[0][2])  # Warm-up, not an observation.
        for trial in range(1, TRIALS + 1):
            for domain, ref, question, task in inputs:
                started, cpu = time.perf_counter_ns(), time.process_time_ns()
                result = recall(owner, site, question)
                cpu, elapsed = time.process_time_ns() - cpu, time.perf_counter_ns() - started
                append(kind="recall", domain=domain, task=task, variant=variant, trial=trial, budget=size,
                       wall_us=elapsed // 1000, cpu_us=cpu // 1000,
                       **score(result, ref, truth, size))


async def test_attribution(client, monkeypatch):
    assert hashlib.sha256(Path(fields.__file__).read_bytes()).hexdigest() == WORKER
    cfg = settings()
    truth, inputs, unknown = {}, [], []
    with socket.socket() as local:
        local.bind(("127.0.0.1", 0))
        port = local.getsockname()[1]
        for k, v in (("fixture_mode", True), ("fixture_port", port), ("ai_provider", "local"),
                     ("memory_enabled", True), ("agent_memory_enabled", True), ("memory_context_tokens", 600),
                     ("memory_vector_enabled", False), ("memory_candidates", 100)):
            monkeypatch.setattr(cfg, k, v)
        site = fields.post(client, "/api/websites", name="Local recall experiment", allowed_domains=["127.0.0.1"],
                           base_url=f"http://127.0.0.1:{port}/source", authorized=True,
                           configuration={"respect_robots": False, "delay_seconds": .1,
                                          "max_duration_seconds": 60, "screenshots": False})
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            try:
                for domain, label, group in GROUPS:
                    for index, (subject, value) in enumerate(group):
                        key = f"{domain}-{index}"
                        case = fields.Case(key, label, subject, value, "", "", "")
                        result = await fields.attempt(client, browser, site, case, "training")
                        rows = []
                        with Session() as session:
                            job = session.scalar(select(Job).where(Job.website_id == site["id"])
                                                 .order_by(Job.created_at.desc()))
                            owner = job.owner
                            ref = "task:" + job.id
                            saved = session.get(AgentTask, job.id).result or {}
                            rows = session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id,
                                                   MemoryEntry.category == "semantic")).all()
                            append(kind="source", **result, stored=len(rows), scoped=sum(bool(r.subject) for r in rows))
                        if result["verified"]:
                            ids = saved["claims"][0]["evidence_ids"]
                            truth[ref] = (subject, label, value, ids)
                        inputs.append((domain, ref, f"What is the {label.lower()} of {subject}?", key))
                    unknown.append((domain, "", f"What is the {label.lower()} of {group[0][0]} Extension?",
                                    f"{domain}-missing"))
            finally:
                await browser.close()
        exercise(owner, site["id"], truth, inputs, cfg, "original")
        exercise(owner, site["id"], truth, unknown, cfg, "absent")
        append(kind="resources", peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
