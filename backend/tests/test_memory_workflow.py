"""Real browser/native worker continuity, using the repository's local model fixture."""
import pytest

from app.agent.runner import AgentRunner
from app.config import settings
from app.db import MemoryEntry, Session
from app.jobs import claim
from app.worker import execute
from test_agent import agent_config, agent_servers, new_task, set_url  # noqa: F401


@pytest.mark.browser
async def test_completed_agent_task_enters_memory_and_next_task_recalls_it(client, target, agent_config, agent_servers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings(), 'memory_enabled', True)
    monkeypatch.setattr(settings(), 'memory_context_tokens', 1500)
    set_url(client, target, '/agent/news?layout=0')
    task = new_task(client, target, memory_enabled=True)
    await execute(*claim())
    result = client.get('/api/agent/tasks/' + task['id']).json()
    assert result['status'] == 'completed', result
    listing = client.get('/api/memory/v1/memories', params={'namespace': target['id']}).json()
    assert listing['total'] >= 1
    assert any(r['source_job_id'] == task['id'] for r in listing['items'])
    later = new_task(client, target, memory_enabled=True)
    runner = AgentRunner(*claim())
    assert runner.hints and any('Orion' in r['content'] for r in runner.hints)
    assert all('warning' in r for r in runner.hints)
    # Forget without loading any browser authentication material or full histories.
    for row in listing['items']:
        client.delete('/api/memory/v1/memories/' + row['id'], params={'namespace': target['id']})
    with Session() as session:
        assert session.query(MemoryEntry).count() == 0
    assert client.post('/api/jobs/' + later['id'] + '/cancel').status_code == 200
