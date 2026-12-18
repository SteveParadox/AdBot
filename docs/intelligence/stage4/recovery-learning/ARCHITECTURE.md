# How the passive render skill works

A page can expose a live status and a help link before it renders a requested record. AdBot already has a deterministic render check for a sparse page with **no** actionable controls. In the presence of one ordinary control, the existing policy can reach model selection with no evidence. The worker protects two requests for synthesis and verification. When there are only two admissions left, or when the selection request cannot fit the token allowance after normal provider retries, that first decision cannot run.

The new operation is **one passive OBSERVE** on the current document. It is available only at that failed admission boundary. The controller schedules at most 300 ms of waiting, uses the normal gate, and reads the page again. This consumes a real task step. It grants no additional steps, time, model calls, tokens, site access or permissions. No generated code, click, reload, URL, answer or citation comes from memory. The normal browser observer, source selection, verifier and worker publication checks remain authoritative.

## Operator workflow

1. Enable workspace and agent memory, then opt the task into reuse. Use autonomous mode and a single literal field request. Disable form input, search input, approved POST searches, downloads and session persistence. Leave output format and dataset unset. The task and its only success criterion must agree.
2. Two different ordinary completed tasks can demonstrate that an initial passive observation revealed the requested field. The second can produce a candidate in **Review reusable skills**. A verified source task can also be submitted explicitly. A candidate grants no runtime authority.
3. Check the source task and current site, the proposed operation, validation counts, version digest and controls. Approval and rollback require explicit acknowledgement of this read-only scope. Through the owner API the additional decision field is `acknowledge_recovery: true`. Version and revision checks still apply.
4. Inspect the task’s decision origin, trigger, version and execution steps. A retained attempt can be grouped by version in the experience summary. A high failure count can motivate operator review. It cannot automatically promote or disable a policy.
5. Retire an active version to stop reuse, or roll back to an eligible, previously reviewed superseded version. All source, fixture and authority checks run on rollback. Retirement prevents reactivation of that version. Restores quarantine former approvals. Forgetting or downvoting either original episode blocks use. A different recent success cannot silently replace the missing proof.

## Evidence and scope

The worker must have produced exactly two successful steps on the same document and active tab. The model first proposed OBSERVE with no element, query, or destination. The post-action evidence must show a content change with information gain and match the second step’s observed research blocks. The observer’s document generation supplies a separate check against same-address document replacement. The second step must carry the independently verified published field. The source job must retain all three settled requests in order, matching usage counters, bounded timestamps, the original adaptive budget, a worker receipt, a current active episode and matching experience counters.

The existing literal reader checks subject, label, supported value format, visible quotation, DOM location, step identity, citation and verification agreement. These checks limit the kinds of demonstrations that can teach the operation. The next task may ask for a different subject and field. Its answer still has to come from its own current evidence.

`recovery.profile` inspects a complete, uncached HTTP 200 observation. Title, heading, full visible text and viewport must agree. One visible status and one ordinary button or same-origin link must be present. Framed, ambiguous, disabled, clipped, hidden, sensitive, form-related or modal observations defer to the existing policy. The typed pattern binds the busy flag, control role and digests of the exact status, label and link path. It carries no selectors or executable instructions. Display strings and the path exist transiently for replay. The dashboard exposes only the control role and busy flag.

The first proposal checks up to eight recent eligible episodes on the same owner and site. The peer must have a different normalized subject and evidence identifier. Its origin and full pattern must match. Both original traces are bound to the version. Later use looks up the exact peer through an existing owner-scoped memory fingerprint with the same retention and access restrictions. Newer unrelated work cannot displace that demonstration. No new database table or worker was introduced.

## Validation and execution

| Boundary | Required checks |
|---|---|
| Proposal | Real verified histories, constrained typed pattern, bounded registry capacity, immutable source digests and fresh synthetic transfer checks |
| Review | Owner, website, current revision, exact version digest, operation-specific acknowledgement, retained histories, replayable validation receipt |
| Selection | First step, informational task, no known deterministic route, no evidence or previous actions, valid delivery claim, unpaused controls, active approved version, current workspace opt-in and both site policies |
| Admission | Existing call reservation blocks selection or a real token rejection occurred before a single admission. An unknown settlement, a prior charge or a missing client snapshot after token rejection vetoes the operation |
| Dispatch | Rebuild source and peer, replay the validation panel, check actual observation and exact OBSERVE decision, lease, deadlines and current controls again under the job write lock. Write the dispatch stamp atomically with the executing transition |
| Completion | Fresh evidence, ordinary independent verification and publication. A dispatch stamp cannot establish completion or authorize a later action |
| Retention | Reuse records a version-specific attempt, including interrupted dispatches. A verified current use counts at most once per job. Neither a successful nor a failed reuse can train the same operation |

The field reader and the passive operation share the authoritative first-step scope check. Receipt attribution uses distinct execution-state fields and checks step action, strategy label and version. Owner locks and worker lease checks remain in the existing job and memory infrastructure.

The synthetic promotion gate runs after the recipe digest is fixed. It scores three eligible transfers and 24 adverse changes against the stronger result of declining all and accepting every eligible sparse state. It requires 27/27 and strict improvement. Changing the status, busy state, control, label or destination can invalidate the pattern even when all other scope checks pass. The gate tests whether the operation is admitted as specified. The loopback worker trials separately measure whether observations actually help complete a task.

## Code map

| Component | Responsibility |
|---|---|
| `backend/app/cognition/skills/recovery.py` | Typed observed pattern and conservative page preconditions |
| `backend/app/cognition/skills/recovery_registry.py` | Source reconstruction, peer binding, claims, accounting and version identity |
| `backend/app/cognition/skills/recovery_validation.py` | Independent synthetic admission challenges and reproducible receipts |
| `backend/app/cognition/skills/recovery_runtime.py` | Unavailable-decision gate, current authorization and one-use dispatch |
| `backend/app/cognition/skills/registry.py`, `api.py`, `contracts.py` | Existing review, retirement, rollback and operator-facing state |
| `backend/app/agent/runner.py` | Normal model fallback and controller observation, with document continuity evidence |
| `backend/app/cognition/memory/experience.py` | Version-specific descriptive outcomes and recommendation to review adverse history |
| `frontend/src/SkillRegistry.tsx` | Review information, constrained approval and unavailable-proof warnings |

## Deliberate limits

This operation covers singular English field questions and conservative rendered layouts. Exact matching restricts reuse across wording, link or locale changes. It cannot infer whether a status means progress, guarantee another render will happen, or rescue a decision after any model admission. Unknown authorization, denied destinations and uncertain external effects remain outside its scope. A record appearing only after the wait, or a later verifier needing more tokens than remain, may still leave the job incomplete. The worker cannot increase those limits from history.
