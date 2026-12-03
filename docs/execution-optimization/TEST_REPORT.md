# Verification report

Local verification is required independently of hosted Actions availability.
Results and remaining limitations are updated after the final audit pass.

## Baseline and focused receipts

- Unchanged main non-browser suite: 625 passed, 14 failed, 1 skipped,
  117 deselected. Failures exposed repeated cloud contract retries versus the
  existing immediate-handoff contract; implementation fixes that behavior.
- New deterministic tests: 14 passed initially.
- Focused cloud/provider/contract/intelligence suite: 114 passed, 3 deselected.
- New browser flows including model outage, dynamic cache invalidation, open
  shadow content and JSON-LD: 6 passed.
- Frontend tests: 72 passed. TypeScript and production Vite build passed.
- Initial backend Ruff over app/tests/testsupport passed.
- `test_agent.py`: 47 passed after updating the model fixture to support answer drafts.
- SQLite migration upgrade and Alembic check passed. npm audit reported zero vulnerabilities;
  pip-audit reported no known vulnerabilities after the Pillow update.
- The complete backend run was interrupted while investigating browser failures;
  a later full run stalled in the accessibility browser test and was interrupted.
  A complete suite pass, PostgreSQL checks and frontend end-to-end suite are not established.

## Scenario coverage map

| Requested scenarios | Verification paths |
|---|---|
| 1–5 relevant initial/navigation/search/results/global search | New worker browser fixtures plus existing execution-orchestration fixtures |
| 6–8 equivalent links, IDs, repeated navigation | Semantic strategy tests plus existing discovery/agent loop tests |
| 9–10 dynamic content, query simplification | New cache/shadow browser fixture and conversational query tests |
| 11–18 evidence before outage, timeout/unsupported/schema/multiple failures/cooldown | New outage worker fixture; cloud_failover, provider_handoff, model_response_contract suites |
| 19–20 compaction/cache | Existing exact-evidence compaction tests; new mutation-invalidated cache test |
| 21–22 early completion/partial criteria | Four healthy flows; existing incomplete-criterion/claim verification suites |
| 23–24 worker/browser recovery | Existing agent_robustness, ownership, lease and session recovery suites |
| 25–27 multi-page, duplicates, conflicting facts | Existing comparison/research verification tests; candidate deduplication and source context tests |
| 28–30 authorization/injection/isolation | Existing security/read-search/concurrency suites; new untrusted unrelated content and task-local progress tests |
| 31–33 cancellation/deadlines/no invented actions | Existing cloud stream/cancellation/deadline tests; strict fence/decision validation tests |
| 34–36 provenance/revisits/low confidence | Exact quote/URL/step tests; content/evidence-reset revisit tests; existing verifier and deterministic ranking escalation |

This maps tests to requirements, not a claim that all 36 scenarios have been
verified in every browser/provider combination. In particular, no real-provider
outage test, production restart experiment, PostgreSQL service test, or native
AdBotGym run is implied by fixture-only results. No site-specific rule or selector
is introduced. No production task/database is mutated during incident inspection.


## Follow-up review (December 1, 2026)

A targeted static review found that the generic in-process stagnation limit
could terminate research before its durable six-action recovery threshold;
the first successful evidence acquisition could also be counted as stagnant.
Research now uses one checkpointed progress counter. Search signatures preserve
word order, repetition and case; canonical URL normalization preserves the
relative ordering of repeated parameters. The loop guard uses the observed
link destination and routes a rejected research loop into bounded recovery.
Terminal model/budget errors retain literal unverified excerpts without
starting another model verification call.

Added focused regression tests in `test_execution_intelligence.py`.
The prior hosted checks reported failure with no job steps; log retrieval
returned 404. The exact infrastructure cause is not established. Local
checkout was blocked by DNS in the follow-up environment; these new tests
have not yet been executed here. Existing benchmark receipts are unchanged.
