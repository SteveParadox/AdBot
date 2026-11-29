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

## Evidence handoffs and writer review

On worker initialization the native agent runner reads verified completed
ancestors in the same workspace, site and immutable collaboration manifest.
It supplies a bounded round-robin handoff to downstream model decisions.
Upstream excerpts are untrusted data and do not become local citation IDs.
Verifiers must still retrieve and cite their own evidence.

A writer that reaches normal native verification additionally uses the existing
model provider for bounded semantic comparisons and cited narrative sections.
The model distinguishes contradiction, agreement, different scope and uncertainty.
Pair IDs must refer to distinct agents and every narrative citation must resolve
to a supplied finding. A second native verification call checks each section
against its cited excerpts. Unverified narratives are withheld. Comparisons are
provisional model judgments, and truncated or incomplete pair coverage is explicit.
The report exposes writer assessments alongside native verified findings.
No claim is made that different hostnames establish publisher independence.

## Aggregate budget enforcement

Registration reserves fixed, non-borrowable allocations for all members whose
sum cannot exceed the group budget. The native queue validates the partition
before claim or recovery. Native token accounting validates the allocation under
the existing job lease lock before provider requests; the next reservation is
denied once its allocation is exhausted. Page visits reserve before navigation,
including interrupted attempts; this counts logical page visits, not every HTTP
request or internal navigation retry. Native persisted step numbers and elapsed
deadlines bound steps and time. Worker completion rejects token/page overruns.
Provider-reported actual tokens may exceed an estimate; the excess is recorded,
not hidden, and subsequent reservations are denied. These constraints do not
establish a strict upper bound on provider-reported tokens for an in-flight
request, nor dynamically redistribute unused allocations. Disabled collaboration
cancels active workers through the existing control loop.

## Frontend

The existing AI Agent panel contains a collaboration workspace for creating a
researcher/verifier/writer group, inspecting owner-scoped history, polling
progress, displaying aggregate resource usage, and reviewing citations,
provisional semantic conflicts and verified narrative sections. All requests use
the native authenticated API; the operator opt-in remains required to create
groups.

## Validation and remaining integration

Run the backend suite and Ruff, particularly:
```sh
python -m pytest tests/test_cognition_orchestration_scaffold.py tests/test_cognition_orchestration_diagnostics.py tests/test_cognition_research_workspace.py -q
```
Run the frontend type check and build using the repository scripts.
New regression tests exercise scoped handoff, semantic references, narrative
verification and native lease-owned token reservation denial. The reservation
test uses concurrent workers when configured with PostgreSQL, and sequential
reservations with SQLite. Tests and builds were authored but not executed in
the connector session. PostgreSQL concurrency, live provider behavior, browser
policy and UI regressions remain unverified. The branch predates the newer
research-service API on main: synchronize and validate before merging.
