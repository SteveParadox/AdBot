# Policy-aware resource enforcement

This change extends the existing runner, model adapter, planning state and SQL
admission path. It reuses reviewed commit `23f9444` from the unmerged execution
routing branch rather than duplicating its prompt routing/finite-budget work.

## Policy and recovery

Direct navigation and link clicks receive the existing `permitted()` check before
dispatch. Robots/allowlist failures enter a task-scoped, checkpointed registry.
Canonical URL identities ignore fragments/query ordering without discarding
application query parameters. Equivalent known restrictions fail before repeating
network checks. Blocked links are excluded from model-facing controls/frontiers;
the planner receives a restriction count without the denied URLs. A temporary
robots.txt outage still blocks navigation but does not populate the denial cache.
Existing live controller,
redirect, DNS, mutation and network checks remain authoritative for every action.
The registry is bounded and fails closed on overflow. It lasts for the immutable
task/policy snapshot; a new authorized task starts a new registry.

Policy restrictions have distinct classifications from transient network errors.
Failed policy actions now update replan history, action counts and stagnation.
Alternative discovery remains possible; prohibited actions are not treated as
temporarily broken network operations. Initialization navigation is no longer
reported as a successful goal-directed agent action. Call-budget exhaustion is
reported separately from provider unavailability.

## Resource bounds

All runner routes now resolve a finite shared model-call ceiling. Read-only
enumeration and general research receive adaptive limits too, closing the null
call-budget gap in the reported listing task. Configured interactive workflows
retain their token/step/time ceilings and gain a 50-admission upper bound. Existing
durable envelopes can only tighten and deadlines remain anchored to job start.
No budget expansion is introduced. The user's proposed 8k/4-call defaults are
not claimed optimal or adopted without representative live measurements.

One logical inference has at most three admitted provider attempts for adaptive
tasks and four for configured workflows, including format repair and fallback.
Cooldown waits carry the remaining allowance rather
than resetting it. SQL task admission still atomically bounds aggregate calls and
tokens. Existing reported-versus-estimated usage accounting remains unchanged;
unknown failed transport usage is not presented as a reconciled provider bill.

## Verification and comparison

Deterministic fixture: two equivalent denied URLs previously required two policy
checks; the registry performs one check, then blocks the equivalent retry. Model
calls for this registry test are zero. Mocked provider fixture permits exactly two
dispatches under a two-attempt limit; cooldown recovery preserves a three-attempt
logical allowance across requests. These are operation-count regressions, not
production latency or token-efficiency benchmarks. Six existing local worker
browser scenarios pass. Representative live completion/latency benchmarks and a
full end-to-end/frontend/PostgreSQL run remain unverified.

Recorded local checks:

- Selected policy, budget, execution, planning and cloud-failover suite: 144 passed,
  two browser cases deselected. This preceded the final frontier canonicalization.
- Final policy/budget/foundation/orchestration suite: 50 passed, three deselected.
- Final extraction/discovery regressions: 27 passed, 11 browser cases deselected.
- Agent suite: 47 passed. Local execution-intelligence browser suite: six passed.
- Ruff and whitespace validation passed. Test totals overlap; they must not be
  added together as a count of unique tests.

## Existing components reused in the audit

| Concern | Existing implementation and treatment |
| --- | --- |
| Authorization | Browser `permitted()` and controller dispatch checks remain authoritative; preflight adds durable negative knowledge. |
| Accounting | Runner `account()` and serialized database admission retain atomic task token/call accounting and separate provider usage totals. |
| Provider health | Model adapter and shared provider quota store already handle cooldowns, capability rejection, fallback and timeouts; the new logical attempt allowance bounds amplification across them. |
| Context | Existing model request fitting and compact semantic observations remain in use; this PR does not establish new measured compression gains. |
| Evidence | Existing source capture, citation validation, completion verification and partial-evidence recovery remain required; policy memory cannot create evidence or declare success. |
| Checkpoints | Restriction state lives in the runner's existing memory checkpoint; adaptive envelopes tighten on resume without extending job deadlines. |

The operation-count fixtures establish bounded behavior for the exercised paths.
They do not establish comparative completion rate, latency, evidence quality,
multi-worker throughput or billed-token savings for representative production
workloads. Those remain release gates for the broader architecture request.

## Scope and limitations

The website-agent API requires an authorized website. A broad information request
does not justify expanding its network boundaries. General knowledge, open-web
research and website research need an explicit product/API source-scope contract;
automatic cross-mode dispatch is not implemented here. Existing scoped listing
extraction is retained rather than silently changing its semantic guarantees.

AdBotGym/learning integration is on separate unmerged infrastructure branches.
This PR leaves failure categories, resource admissions and replan outcomes in
the native execution records for a future reviewed adapter. It does not perform
training, publish candidates or treat failed/unverified decisions as positive
examples. Full semantic routing, adaptive budget expansion, provider latency
learning and production-level benchmark acceptance remain outstanding.

No dependencies, database migration or paid service is added. Restart the backend
worker/API after deployment. The original main checkout and its uncommitted
research/UI changes are preserved; this work is on a separate feature branch.

## Audio listing incident follow-up

The supplied `66e5ca18-ffc5-4b3b-b5ac-9e43687c800b` trace records an older,
configured/unlimited call envelope, three browser steps, 11 model admissions and
49,646 displayed tokens. Those displayed tokens are not independently reconciled
billed usage. Classification correctly rejected homepage section cards, but the
next decision spent inference resources despite an observed discovery frontier.
After HTTP 413 compaction, JSON-schema negotiation restored the original larger
request text. This amplification is separate from the provider-attempt ceiling.

Follow-up changes:

- Automatic capture requires subject context beyond a shared type noun, avoiding
  classification solely because a generic release card mentions a model. This is
  an automatic-mapping heuristic; lexical absence is not proof of exclusion, and
  model-assisted inspection remains available.
- Rejected collection scopes schedule one bounded observed-frontier recovery
  after checking for another deterministic capture, before requesting a model
  decision. The destination still passes all existing policy checks. The pending
  recovery is checkpointed in native memory. When automatic mapping detects
  missing subject context, an observed ranked alternative also precedes model
  inference; unrelated section cards need not be captured first.
- Schema negotiation starts from the currently compacted observation, preserves
  immutable requirements/schema, and recalculates input estimates. After a size
  rejection it cannot increase the previous serialized wire payload; inability
  to fit produces a context failure and existing bounded fallback rather than
  resending the original large observation.
  A previously learned limit that cannot fit the required contract is not
  silently ignored on a subsequent request.

The new local worker regression exercises capture, semantic rejection and
navigation to an observed alternative with zero decision-model calls. Its
classification is a test double and its intentionally three-step job does not
claim successful completion. A mocked 413 -> schema rejection -> valid response
regression verifies bounded payload size, retained objective/schema and exact
agreement between request estimates and admission metadata. A selected suite of
118 tests passed (two browser cases deselected), and the new browser regression
passed separately. These results do not replay the live site or production
provider failures and do not prove that the requested audio models exist there.

Additional checks: agent/provider-handoff/browser suite 82 passed before the
final learned-limit guard and direct subject-link case; final cloud failover and
provider handoff suite 112 passed, two browser cases deselected. Groups overlap.
The final local execution-intelligence browser suite passed all eight cases.
