"""Run a real task-scoped export and handoff without a browser or provider."""

from copy import deepcopy

import pytest

from app import worker
from app.agent.planning import evaluate
from app.agent.runner import AgentRunner
from app.db import DatasetExport, Job, transaction
from app.extraction.engine import process_record
from app.extraction.persistence import save_page
from conftest import OTHER_AUTH
from test_extraction import setup_dataset
from test_publication_authority import complete, start  # noqa: F401


@pytest.mark.parametrize("substitute", [False, True, "source", "request", "receipt", "version"])
async def test_agent_export_preserves_frozen_authority(client, target, start, monkeypatch, substitute):  # noqa: F811
    _, dataset = setup_dataset(client, target)
    job_id, token = start("Find the launch month for Lark then export JSON with the source.",
                          dataset_id=dataset["id"], output_format="json", memory_enabled=False)
    with transaction() as session:
        original = deepcopy(session.get(Job, job_id).snapshot)
    quote = "Lark will launch in December 2027."
    url = target["base_url"]
    record = process_record(
        {"name": quote, "price": "$12.30", "product_url": "/product/1"},
        original["extraction"]["definition"], url + "/other" if substitute == "source" else url,
    )
    save_page(job_id, token, url, [record])
    exported = []

    async def run(runner):
        url = runner.snapshot["base_url"]
        row = {"id": "proof", "url": url, "step_id": 1, "quote": quote}
        evaluate(runner.memory["planning"], {"url": url}, [row], dataset_count=runner.dataset_count())
        exported.append(await runner.export_dataset())
        await complete(runner, quote)
        if substitute is True:
            with transaction() as session:
                job = session.get(Job, job_id)
                job.snapshot = {**job.snapshot, "export_schema": {"fields": {}}}
        elif substitute in {"request", "receipt", "version"}:
            from app.db import Dataset
            with transaction() as session:
                job = session.get(Job, job_id)
                if substitute == "version":
                    dataset = session.get(Dataset, session.get(DatasetExport, job_id).dataset_id)
                    dataset.version += 1
                else:
                    job.execution_state = {**job.execution_state, "export_" + substitute: "0" * 64}

    monkeypatch.setattr(AgentRunner, "run", run)
    await worker.execute(job_id, token)
    saved = client.get("/api/agent/tasks/" + job_id).json()
    assert exported, saved.get("error_message")
    if substitute:
        assert saved["status"] == "failed" and not saved.get("result")
        if substitute == "source":
            assert "after the task capture" in saved["error_message"]
        return
    assert saved["status"] == "completed", saved.get("error_message")
    with transaction() as session:
        assert session.get(Job, job_id).snapshot == original
        assert session.get(DatasetExport, job_id).rows == 1
    download = saved["result"]["artifact"]["download_url"]
    content = client.get(download).json()
    assert content["schema"] == original["extraction"]["definition"]
    assert content["records"][0]["data"]["name"] == quote
    assert client.get(download, headers=OTHER_AUTH).status_code == 404
