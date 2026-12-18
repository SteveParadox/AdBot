"""Reissue only the three pre-claim worker fixtures using the real queue.

Run from the chosen checkout's backend directory, in the same environment
as scripts/provider_review/probe.py. All grade predicates, responses and
the network-denial hook come directly from the pinned original.
"""
from hashlib import sha256
from pathlib import Path


def adapted():
    probe = Path(__file__).resolve().parents[4] / "scripts/provider_review/probe.py"
    content = probe.read_bytes()
    if sha256(content).hexdigest() != "6c33ce716ad588d882fd21c4f32a8c2994acc39a17fe75986a8f1e131400b337":
        raise ValueError("The original review must remain frozen")
    text = content.decode()

    def substitute(old, new, occurrences=1):
        nonlocal text
        if text.count(old) != occurrences:
            raise ValueError("Unexpected fixture boundary")
        text = text.replace(old, new)

    substitute("def job_for_agent(*, limit=", """def take_delivery(job, *, first=True):
    from app.jobs import claim
    if first:
        # The older direct runner probes leave unclaimed 'running' rows
        # in this disposable SQLite database. Expire only those mock rows
        # before measuring a real queue claim in a different case.
        with db.transaction() as session:
            for row in session.scalars(select(db.Job).where(db.Job.lease_token == "test-lease")):
                assert not row.execution_state.get("worker_started")
                row.lease_until = 0
            current = session.get(db.Job, job)
            assert current.status == "running" and current.lease_token == "test-lease"
            current.status, current.lease_token = "queued", None
    delivery = claim()
    assert delivery and delivery[0] == job
    return delivery[1]


def job_for_agent(*, limit=""")
    substitute('await worker.execute(job, "test-lease", active_io.get())',
               'await worker.execute(job, take_delivery(job), active_io.get())', 3)
    substitute('''            row.status = "running"
            row.lease_token = "new-test-lease"
            row.lease_until = time.time() + 90
        await worker.execute(job, "new-test-lease", active_io.get())''',
               '''        await worker.execute(job, take_delivery(job, first=False), active_io.get())''')
    return text


if __name__ == "__main__":
    exec(compile(adapted(), "provider_review/probe.py+claims", "exec"), {"__name__": "__main__"})
