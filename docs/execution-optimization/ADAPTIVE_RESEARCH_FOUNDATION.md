# Adaptive read-only research foundation

The initial implementation is deliberately scoped to authorized information
retrieval. Existing action authorization, provider allowlists and approvals
remain authoritative. No permissions are granted by a semantic hint.

- Conservative lexical-semantic scores supplement the existing deterministic
  router only when it otherwise returns general. Ambiguous and side-effecting
  requests abstain. Scores are not calibrated probabilities.
- A durable research envelope is anchored to the job start and persisted before
  execution. It can tighten, never expand, across resume. Simple/moderate/complex
  read-only autonomous research receives at most 20k/45k/90k tokens,
  20/40/80 steps, 120/240/600 seconds and 12/24/48 model admissions respectively,
  further bounded by the existing user/server caps. Two admissions are reserved
  for finalization. These initial limits are engineering defaults, not measured
  production targets. Unclassified and side-effecting tasks retain configured
  ceilings. The initial classification is deliberately deterministic.
- Shared reservation rejects calls before dispatch, including retry and fallback
  admissions; the existing token reservation/settlement remains authoritative.
  All purposes share the accounting lock, and the job lease guards SQL writes.
- Provider observations are process-local, bounded and expiring. They use
  provider, hashed endpoint/credential identity, model and contract scope.
  Negative observations require an explicit unsupported-feature rejection.
  Positive schema/JSON observations are recorded only after contract validation.
  A validated reply is not a strict schema guarantee or proof of support across
  OpenRouter upstreams. Existing configured capabilities remain authoritative;
  runtime rejection temporarily suppresses an incompatible request feature.
- No speculative provider calls, new credentials or outbound destinations.

Still required before merge: explicit administrative catalog refresh and
provider metadata adapters with cross-worker invalidation; broader capability
coverage and upstream-specific OpenRouter metadata; real-provider integration
tests; benchmark-driven budget tuning; cross-PR compatibility/rebase testing
against #26–29, #32 and #33. The new tests are unexecuted at this writing.


## Follow-up correctness audit

The final resolved route now tightens the existing absolute budget before
research actions, including model-assisted lookups. The persisted envelope is
authoritative for token admission. Criteria containing potential side effects
are excluded from adaptive read-only budgeting. Synthesis cannot consume the
last verification admission. Malformed/incomplete checkpoints fail closed.

Runtime compatibility adaptations are scoped to the credential/endpoint,
model and contract and expire independently of the capability evidence cache.
A positive response cannot overwrite an active explicit rejection from a
concurrent request. Conversational comparisons use literal subject extraction
rather than inferring subject names. New regression cases cover these edges.

The catalog refresh and distributed capability work are still pending.
The previous hosted jobs reported failure with no executed steps and missing
logs; local GitHub checkout fails DNS. The new tests are not yet run in full.
