# Evidence-preserving recovery protocol

Existing SQL task memory/checkpoints remain the durable execution boundary:
objective/specification, plan, active subtask, evidence, tabs/history, discovery
frontier, search attempts, failures and new semantic progress/telemetry are saved
through the same lease-fenced runner checkpoint. Provider selection never clears
them. Browser-state restoration retains the original ownership/session policy.

Provider failures do not mark a synthesis signature complete. A resumed task can
retry synthesis with the same evidence. Legacy general routes can be upgraded to
new deterministic informational/research routes without changing permissions.
Worker lease recovery is reused, not replaced by a new queue or persistence
layer. A failed final job is not silently restarted; authorized retry/resumption
still follows existing job APIs and lifecycle rules.

If semantic verification can run, independently supported partial claims use the
existing partial-verification path. Otherwise a failed task returns exact observed
source excerpts, empty verified claims, `partial=true`, `complete=false` and all
still-unverified criteria. This prevents an outage from returning an empty result
while also preventing source navigation from being mislabeled task success.

Cancellation propagates through asyncio model/browser operations. Ambiguous
mutations are persisted before recovery observation and never automatically
replayed. Search continues through the existing scoped read-only controls.
Domain restrictions, SSRF/DNS/redirect validation, ownership and resource
admission remain enforced by their existing controller/network/worker layers.

Subtask actions and recovery attempts are distinct. Each admitted action consumes
the action budget; failures consume bounded recovery retries. Semantic loop
tracking also survives checkpoint round trips and bounds stored graphs/counts.
