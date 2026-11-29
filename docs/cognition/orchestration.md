# Native collaborative research jobs

Collaboration extends AdBot's existing agent API and SQLAlchemy job queue. No
second database, worker pool, scheduler, browser manager or provider is needed.

## Lifecycle and configuration

Enable explicitly with `ADBOT_AGENT_COLLABORATION_ENABLED=true` (default false).
Use the authenticated `POST /api/agent/collaborations` endpoint and a required
Idempotency-Key header. Submit a single existing authorized website ID, objective,
2–20 members with caller-defined item IDs, roles, objectives, explicit token and
step limits, dependency item IDs, and a total tokens/steps/pages/seconds budget.
The API validates the DAG and creates all native jobs, tasks and manifests in a
single database transaction. Failed registration rolls back all jobs; matching
idempotency replays return the same manifest; conflicting payloads return 409.
The manifest ID is the first job's ID. The GET endpoint at
`/api/agent/collaborations/{identifier}` returns the owner-scoped report.

The existing queue enforces the DAG and native worker leases. A completed
prerequisite without a valid evidence-backed result blocks its dependents.
A disabled collaboration feature prevents new groups and queued members from
starting. Ordinary agent tasks retain their existing behavior.

## Restricted research boundary

Members inherit one existing site scope and its page/time limits. Form input,
search input, approved POST searches, downloads, persisted browser sessions,
memory, visual reasoning and dataset extraction are disabled. The controller
rejects non-read HTTP methods and non-allowlisted browser actions even if a
model proposes them; no mutation proxy grants are issued. Existing navigation
and destination controls remain in force. GET endpoints may have server-side
effects; this is not proof that every authorized website is read-only.

## Resource accounting and evidence

The plan budget must cover all member allocations. Native per-task token,
page, step and time limits remain authoritative. Reports aggregate native token,
page and elapsed counters, and the maximum persisted AgentStep number for
each member. Over-budget reports cannot claim completion. This is not a
real-time cross-worker resource meter; provider accounting and retry semantics
remain those of the native worker.

Only completed nonpartial native results with valid checks and cited claims
count as verified. Missing, malformed or duplicate evidence IDs cannot support
claims; invalid results cannot unblock dependencies. Exact normalized claims
from a researcher/extractor and verifier with distinct source hostnames are
cross-source candidates, not proof of publisher independence. Conflicting
verification booleans for identical criteria are retained, including from
failed terminal jobs when available. No semantic contradiction detector or
automatic narrative synthesis is claimed.

## Validation and remaining integration

Run the backend suite and Ruff, particularly:
```sh
python -m pytest tests/test_cognition_orchestration_scaffold.py tests/test_cognition_orchestration_diagnostics.py tests/test_cognition_research_workspace.py -q
```

Tests cover atomic creation and rollback, replay, feature gating, dependency
fencing, evidence rejection and budget reporting. They were authored but not
executed in the connector session. PostgreSQL concurrency and full browser
policy regression testing are still required. The branch predates the newer
research-service API on main: synchronize and validate before merging.
Upstream evidence injection, semantic contradiction detection, independent
publisher provenance and narrative report synthesis are still pending.
