# Evidence-driven execution integration

The existing `AgentRunner`, `Controller`, `Observer`, planning DAG, `ModelClient`,
SQL checkpoints, worker leases, and completion verifier remain authoritative.
No second execution engine or paid dependency was added.

1. Deterministic intent routing recognizes conversational recommendations.
2. The observer scans bounded rendered content separately from control discovery.
3. Ranking and candidate capture occur before the next action is chosen.
4. Simple research attempts grounded synthesis using captured excerpts. Empty
   drafts or failed verification preserve discovery and complex planning paths.
5. Completion still validates every criterion and citation through `complete()`.
6. Failed synthesis retains literal source excerpts as an explicitly incomplete
   partial result; checkpoint state survives provider switching and worker leases.

Relevant observed navigation precedes opening global search for informational
tasks. Existing search authorization, live search-interface checks and network
policies still run for every action. Candidate coverage is a discovery hint,
never a deterministic authorization or completion verdict.

`progress.py` canonicalizes URLs without removing application query parameters,
fingerprints content independent of DOM IDs, and bounds strategy counts/edges.
Repeated read strategies without evidence growth are rejected after two attempts
on equivalent source content. Changed content and new evidence allow revisits.
Research no longer uses the old blanket no-revisit navigation guard; exhaustive
directory coverage retains its specialized safeguards.

## Compatibility audit of all six open PRs

Branch tips were fetched; comparisons use merge-base diffs. No PR was merged.

| PR | Areas inspected | Integration concerns |
|---|---|---|
| #33 next-generation AI infrastructure | Model request wrapper/runtime, profiles, tools, governance, cache, observability | `model.py` overlaps request entry, timeout selection, accounting and success/failure hooks. Reconcile provider slices inside its `_request()`; keep governance wrapper and policy ceilings. |
| #32 adaptive research | Agent routing, runner, discovery, planning, model; research objective/retrieval/synthesis | Direct overlap in agent files. Keep authoritative source constraints and verified research contracts; apply this extraction ordering inside the final combined runner. |
| #29 skill acquisition | Cognition contracts and fixture registry | No direct changed-file overlap; no registration or trust model changed. |
| #28 learning/AdBotGym | Offline gym, graders, telemetry, worker hooks | Gym is absent on main. JSONL receipts and standalone summarizer provide a local interface; no unverified native Gym integration claimed. |
| #27 collaborative intelligence | Shared research workspaces, API, runner, controller and model hooks | Preserve workspace contribution/cancellation boundaries. New state lives in each task memory; no shared browser or unconstrained extraction workers. |
| #26 long-term memory | Agent API/memory/runner, research integration, durable memory tables | Preserve tenant/retention boundaries. Candidate excerpts must not become verified long-term claims merely because captured. Task-local telemetry does not replace its memory integration. |

Merge conflicts are expected in `runner.py`, `model.py`, `api.py`, and portions of
discovery/planning/routing; compatibility has been assessed by inspection, not by
merging unfinished branches or running their combined implementation.

## Deployment

No migration or new environment variable is required. Install the updated backend
requirements (Pillow 13.0.0) before restarting. Existing ProviderQuota rows
also hold hashed model contract cooldown identities. Restart backend workers/API
and deploy the rebuilt frontend. In-flight legacy task memory is handled lazily;
the immutable task specification remains checked on resumption.

## Second implementation audit

The second pass checked source attribution after navigation, canceled inference,
bounded per-provider retry time, legacy checkpoint counters, stale synthesis
markers, shadow-root cache invalidation, duplicate JSON keys, partial-result
monitoring and dependency security. It corrected each discovered issue in those
paths. Regression fixtures preserve citation/authorization validation rather than
assuming successful navigation is proof. The test model gained the canonical
answer-draft response shape; it still returns literal observed quotes only.

Pillow 12.3.0 was flagged by the requirements audit. The 13.0.0 pin supports the
project's Python 3.11 minimum according to its published PyPI metadata; the updated
requirements audit reports no known vulnerabilities. Validation uses an isolated
environment so the original checkout's installed packages remain unchanged.
