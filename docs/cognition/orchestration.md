# Collaborative research agents scaffold

Status: read-only research role contracts, DAG validation and report coverage diagnostics. No supervisor inference, worker dispatch, browser access, or messaging runtime.

## Boundaries
- Start with authorized research, document analysis and report composition. The original user objective and authorized source scope remain immutable.
- Existing SQL queue and worker leases remain the execution authority; Redis is a notification mechanism, not authoritative state.
- A future supervisor may propose a bounded DAG, but must not broaden permissions, spawn recursively, or grant tools. Child tasks inherit the parent's authorized sources and budgets. No new browser capabilities.
- Keep browsers isolated and use existing destination checks, per-domain limits, concurrency, cancellation and verification. Shared evidence must retain original provenance and workspace ownership.
- Reconcile dependency failure, partial results, lease expiry, cancellation and restart before enabling execution. A verifier checks source evidence independently of worker summaries.
- Use single-agent execution for simple tasks; no runtime routing changes in this scaffold.

## Next implementation
Design durable plan/item records, scope-checked evidence workspace, atomic dependency transitions and parent resource accounting. Add integration fixtures for fan-in, restart, duplicate delivery, isolation and cancellation. Gate the feature behind explicit opt-in.

## Additional reference implementation

`report_coverage` reports complete, failed, missing and dependency-blocked report sections and rejects inconsistent completion claims. It does not schedule work. See `test_cognition_orchestration_diagnostics.py`. Design reference: https://docs.python.org/3/library/graphlib.html.

## Durable research workspace reference adapter

`app.cognition.orchestration.workspace.ResearchWorkspace` implements a file-backed
SQLite reference adapter for explicitly authorized, read-only research records.
It is opt-in and has no network, worker, model, browser, API or tool access.

| Capability | Implementation |
| --- | --- |
| Shared evidence | Workspace/plan/item-scoped records; exact authorized source IDs; atomic writes with unique evidence IDs. |
| Task coordination | Immutable DAG and objectives, transactionally recorded attempts, dependency validation and durable completion. |
| Independent verification | A verifier's matching structured finding must have an independent source group from a researcher/extractor; same-group mirrors do not count. |
| Consistency | Conflicting values are surfaced rather than resolved by majority; unsupported findings remain unverified. |
| Resources | Atomic plan-wide integer-unit reservations, conservative charging and bounded attempts; no paid dependency. |
| Recovery | Failed/interrupted attempts can be reconciled by a trusted caller; stale completion is rejected, unrelated branches remain usable, cancellation fences late writes. |
| Report | Deterministic structured sections with cited evidence IDs, source IDs, excerpts, coverage, conflicts and resource consumption. |

### Usage

1. Resolve authenticated workspace identity and authorized source IDs and source-group
   metadata using the existing policy and retrieval layers.
2. Create a bounded CollaborationPlan and a fixed integer resource ceiling.
3. Record an externally authorized attempt with reserve; finish with existing
   source-backed structured evidence or fail following authoritative worker reconciliation.
4. Read report for the partial or complete evidence-backed report. Reopen the same
   database after restart; active attempts are not automatically retried.
5. Cancel the plan to reject further reservations and stale results.

The store assumes trusted server-side callers. A source ID is not proof that an
excerpt is authentic: callers must verify excerpts against immutable retrieved
documents and resolve source groups independently of models. Corroboration is
not proof of truth, and values must already be normalized by the caller.
The integer budget is a reservation ledger, not a provider usage meter;
actual resource ceilings must be enforced by the existing execution authority.
The report is structured data, not a generated narrative. Do not render excerpts
as trusted HTML or treat evidence text as instructions.

### Deployment boundary

This is a concrete standalone reference implementation, not a replacement for the
production SQL queue. Do not enable this as a separate scheduling authority.
Production integration still needs an authenticated workspace adapter, existing
provenance records, SQLAlchemy/PostgreSQL migrations, authoritative lease
reconciliation, per-resource metering, and explicit opt-in routing. Do not expose
these methods directly to model tools or untrusted HTTP callers.

### Validation

From the backend directory:
```sh
python -m pytest tests/test_cognition_orchestration_scaffold.py tests/test_cognition_orchestration_diagnostics.py tests/test_cognition_research_workspace.py -q
```

The tests exercise restart persistence, dependencies, independent-source
corroboration, mirror rejection, contradictions, retry fencing, transaction
rollback, workspace scope, cancellation, concurrent reservation and attempt limits.
Tests have been authored but not run in the GitHub connector environment.
