"""Local job list projection cost. Run through the isolated backend pytest fixtures."""
# ruff: noqa: F401, F811
from collections import defaultdict
import gc
import json
from time import perf_counter_ns, process_time_ns
import tracemalloc

from sqlalchemy import select

from app.agent.runner import AgentRunner
from app.api_support import collection
from app.db import Job, Session
from app.main import jobs
import test_report_handoff as fixture
from test_qualification_browser import perform, site


def original(owner, status):
    """The previous two SQL operations in the job list endpoint."""
    with Session() as session:
        rows = select(Job).where(Job.owner == owner, Job.job_type != "research").order_by(Job.created_at.desc())
        if status:
            rows = rows.where(Job.status == status)
        return collection(session, rows, 0, 100)


def revised(owner, status):
    return jobs(owner, 0, 100, status)


def profile(owner, status, expected_size):
    samples = defaultdict(list)
    expected = original(owner, status)
    assert expected == revised(owner, status) and expected["total"] == expected_size
    for n in range(20):
        sequence = (original, revised) if n % 2 == 0 else (revised, original)
        for method in sequence:
            start, cpu = perf_counter_ns(), process_time_ns()
            actual = method(owner, status)
            elapsed, used = perf_counter_ns() - start, process_time_ns() - cpu
            assert actual == expected
            samples[method.__name__].append({"wall_ms": round(elapsed / 1e6, 3), "cpu_ms": round(used / 1e6, 3)})
    peaks = {}
    for method in (original, revised):
        gc.collect()
        tracemalloc.start()
        try:
            actual = method(owner, status)
            peaks[method.__name__] = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert actual == expected
    return {"jobs": expected_size, "samples": samples, "python_peak_bytes": peaks}


async def test_summary_projection_cost(client, site, monkeypatch, record_property):
    """Synthetic worker checkpoints, no actual browser. No threshold on timing."""
    original_table = fixture.table

    def table(rows, *args, **kwargs):
        entries = [(f"Depot {i}", "Coast", "8", f"Machine {i}", f"info@depot{i}.example.org") for i in range(count)]
        return original_table(entries, *args, **kwargs)

    async def run(runner):
        await fixture._checkpoint(runner, count == 100)
        if count != 100:
            raise RuntimeError("End of local inventory")

    monkeypatch.setattr(fixture, "table", table)
    monkeypatch.setattr(AgentRunner, "run", run)
    for count in (100, 73):
        saved = await perform(client, site, fixture.TASK.replace("2 depots", "100 depots"))
        assert len(saved["result"]["structured_records"]) == count
        assert len(saved["result"]["report"]["drafts"]) == (100 if count == 100 else 0)
    with Session() as session:
        owner = session.get(Job, saved["id"]).owner
    for _ in range(8):
        assert client.post("/api/jobs", json={"website_id": saved["website_id"]}).status_code == 201
    cohorts = {"queued": 8, "completed": 1, "failed": 1, None: 10}
    result = {status or "all": profile(owner, status, size) for status, size in cohorts.items()}
    record_property("job_page", json.dumps(result))
