# Native collaborative research jobs

Collaboration extends AdBot's existing agent API and SQLAlchemy job queue. It does
not create another database, worker pool, scheduler, browser manager or provider
client.

## API and lifecycle

- Create existing supervised agent jobs with their normal authenticated task API.
  Use explicit restricted research settings: disable form input, search input,
  downloads, session persistence, memory, approved POST searches and dataset
  extraction. These settings do not replace existing destination policies or
  supervised review.
- Before any member starts, register the group with
  `POST /api/agent/collaborations`. The authenticated owner supplies an objective,
  two to twenty member job IDs, their roles, exact objectives, dependencies and
  aggregate budget (tokens, steps, pages, seconds).
- Registration locks the existing automation policy row and validates ownership,
  queued state, site scope, member allocations and an acyclic dependency graph.
  No additional jobs are created. Registration persists the manifest in each
  member's existing job snapshot.
- The existing queue checks collaboration dependencies before acquiring leases.
  Failed or cancelled prerequisites block dependent jobs; independent branches
  remain eligible. The normal worker lease, heartbeat, recovery, cancellation,
  policy and domain concurrency behavior remains in force.
- Read the structured report with
  `GET /api/agent/collaborations/{identifier}`, using the first member's job ID.
  The report is assembled from the native Job and AgentTask records, not from a
  second persistence system.

## Resource accounting

Aggregate reservations are the sum of each existing member's configured limits.
Registration rejects plans exceeding the submitted budget or operator token/step
ceilings. The normal worker remains responsible for individual limits. Reports
aggregate existing token, page, action and elapsed-time counters. These are not
a new real-time cross-worker usage meter; retry and step-counter semantics
remain those of the existing worker.

## Evidence and verification

Completed members must have a native verification result marked complete. Claims
are only published when their evidence references exist in that member's native
result. Exact normalized claims can be grouped across members, and matching
researcher/extractor and verifier claims with distinct source hostnames are
identified as cross-source candidates. A hostname is not an independent publisher
identity or proof of factual correctness. Conflicting boolean outcomes for the
same verification criterion are exposed when available. This is not semantic
contradiction detection.

The report provides a shared read model for evidence, coverage and budgets.
Members do not yet receive upstream evidence as model context, and the writer
role does not automatically synthesize a narrative. Existing research execution
and verification are not bypassed.

## Integration constraints and next validation

PR #27 predates the newer /api/research implementation on main. This change
targets the existing agent job and API architecture available on the branch.
After synchronizing the branch with main, verify compatibility with the current
research service and connect its task/evidence interfaces where appropriate,
rather than introducing an independent scheduler.

Run the repository's backend tests, including
`tests/test_cognition_research_workspace.py` and
`tests/test_cognition_orchestration.py` if present. Add end-to-end coverage of
transactional registration, concurrent queue claims, authorization, cancellation,
worker restart and real evidence payloads before enabling in production.
