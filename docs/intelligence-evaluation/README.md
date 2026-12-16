# AdBot intelligence evaluation: issue #11 / PR #37

Evaluation only. No workflow, application code, deployment, or main changes. Node 18+ with no npm dependencies; Python development dependencies and Playwright for the existing backend fixtures.

## Revisions and offline execution

PR #37 is already merged; current main contains #38. Three pinned revisions separate the original audit from subsequent changes:
- main: 764788e4c0de8070cd634a89fb5e5f53a9765059
- audited: 6a8daf185180622af236fab8871ce7e0c9a5e188
- preaudit: 79271df3929a4cc7dd77cd64cfd16ae5620d0ad6

From the evaluation branch:
```sh
node scripts/intelligence_eval.mjs self-test
git worktree add --detach ../adbot-main 764788e4c0de8070cd634a89fb5e5f53a9765059
git worktree add --detach ../adbot-audited 6a8daf185180622af236fab8871ce7e0c9a5e188
git worktree add --detach ../adbot-preaudit 79271df3929a4cc7dd77cd64cfd16ae5620d0ad6
node scripts/intelligence_eval.mjs offline ../adbot-eval-results main=../adbot-main audited=../adbot-audited preaudit=../adbot-preaudit
```
Use clean worktrees and a fresh output directory. Install pinned dependencies/browser binaries beforehand; set ADBOT_EVAL_PYTHON to the absolute dedicated Python executable if needed. Use an OS environment denying outbound network except loopback. The harness strips inherited AdBot and known inference credentials, refuses .env files, disables fallback and memory/vector providers, and runs only existing local fixture tests. It is not an OS network sandbox. Never use real test-provider credentials. No CI/Actions. Cases run sequentially. Missing files, all/partly skipped cases, collection errors and timeouts are unavailable; failed assertions are unclassified failures until reviewed. The four worker and directory test blobs match across all three revisions; other regression suites may differ. Do not infer causal improvements from changed test assertions. Repeat in new directories for timing uncertainty.

Worker cases reuse the exact-quote and source-observation oracle; directory uses 119 records/23 known matches with cycles, rankings, reload and bounded failure. The suite also runs reasoning, corroboration and false-verifier regressions; native/custom/ambiguous controls; extraction field normalization, pagination, exports, partial retention, scrolling and planning. Assertions alone do not generate numeric field or reasoning scores. Worker receipt tokens are fixture estimates, not billed usage. Fixture logs stay local. Median/p95 use measured worker timings, with subprocess wall time separate. Four samples cannot establish production performance. The historical audit JSON reports 4/4 vs 4/4, median 1.3815 vs 1.321 seconds and 1724 estimated tokens each; its recorded implementation is 3d0ca39fcaaf9d290a8655e0a8b09f6e2105ea91, not a fresh run on the final audited head.

## Independent reference and live scoring

See targets.json for candidates and the historical XavKit scope. No current external site is authorized by this task. Historical names are not current verified references. An independent reviewer must enumerate all pages, freeze timestamped source quotes and expected records, verify inclusion/exclusion, and authorize the target. Revalidate titles, URLs, scope and classification before scoring. A changed catalog invalidates the paired comparison. The scorer cannot verify reviewer honesty or semantic equivalence. Document any normalization and use blinded review. Do not use an LLM judge.

REFERENCES.json is an array: each object has id, mode (fixture/live), expectComplete, records (key plus fields object of scalar values), claims (key, exact text, sources with url, quote, optional independently established group, optional minSources). For expected failure set minRetainedRecords. Live references also require target, objective, scope, reviewer, reviewedAt, authorized:true, reviewed:true, exhaustive:true. Put title and source URL in required fields. For extraction and export, parse the actual JSON/CSV and preserve duplicates before normalizing. Include every returned record and every claim, including extras. Never use AdBot output as its own reference.

RUNS.json is an array: revision (40-character SHA), mode, provider, model, browser, browserVersion, os, providerOrder, budgets, schema, referenceDigest, receipts. Receipts contain caseId, mode, status (completed/failed/cancelled/blocked/error), verified, optional failure (website/model/tool/environment/provider_unavailable), seconds, records, claims ({key,text,evidenceIds}), evidence ({id,url,quote}), usage ({kind:fixture_estimate/provider_reported/unknown,promptTokens,completionTokens,calls,billedUsd,inputUsdPerMillion,outputUsdPerMillion}). Normalize claim keys and exact wording under independent human review, retaining all incorrect claims and duplicate rows. Record evidence must be checked against the actual captured/exported artifact. Missing fields are wrong unless explicitly null. Live numeric usage must come from provider reporting or remain unknown. For multi-provider runs externally account per provider; the estimator assumes one provider. Billed cost is separate from estimates; missing cost is null. Never pool providers, fixture/live, different budgets or reference snapshots. Store raw API data privately; publish sanitized receipts and review provenance.

```sh
node scripts/intelligence_eval.mjs reference-digest REFERENCES.json
node scripts/intelligence_eval.mjs score REFERENCES.json RUNS.json SCORED.json
```
The scorer distinguishes reasoning/expected claim match, exact independent evidence support, completion, field accuracy, unique coverage, duplicates, false success, retained rows, latency and model cost. Unavailable attempts remain in live completion denominators; missing receipts are not passes. False-success rate divides invalid reported successes by reported successes. Pair only identical reference digest, provider/model, budgets, schema and environment. Deltas are right minus left. For assertion-only fixture groups no numeric rates are invented. Publish regression priorities: false success/unsupported claims and incorrect fields first; then coverage/retention; then timing/cost after repeated matched trials.

## Explicit live authorization gate

No live calls are made by default, by self-test, offline, score, or live-plan. No authorization is inferred from issue #11. One independently verified LIVE_REFERENCE.json object is required. SETTINGS.json contains revision, provider, model, browser, browserVersion, os, providerOrder:"single", fallbackDisabled:true, retriesDisabled:true, maxTokens (2000–60000), maxSteps (1–100), maxPages (1–100), maxSeconds (1–300), inputUsdPerMillion, outputUsdPerMillion, schema. Confirm rates independently. Qwen is a model family, not an AdBot provider enum: select local, openai_compatible or openrouter as appropriate and record the exact model ID. Generate an immutable plan:
```sh
node scripts/intelligence_eval.mjs live-plan LIVE_REFERENCE.json SETTINGS.json PLAN.json
node scripts/intelligence_eval.mjs approve-plan PLAN.json APPROVAL.json
```
Only after the user's explicit approval, create APPROVAL.json with explicitApproval:true, planDigest, revision, provider, model, maxUsd, authorizedReadOnly:true, isolatedWorker:true, providerSpendLimitConfirmed:true, expiresAt (UTC). A plan digest, matching provider/revision/model, expiry and estimated budget are checked. This is not cryptographic proof of user consent. The estimate is not a hard billing guarantee; a provider-side hard cap is required. Verify actual provider routing, fallback and retries, browser, server revision, isolated database and egress outside the script; API config cannot independently attest every setting. Do not run if these cannot be confirmed. The live command requires the clean pinned checkout, an isolated already-running loopback API, and ADBOT_EVAL_LOCAL_API_KEY set only for that disposable server. It creates one public read-only website/task through normal API, checks provider/model/fallback and server budget, polls once per second, writes submission intent, task ID and terminal receipt privately (separate files) and never automatically retries or resubmits. No production credentials. Do not start until approval.
```sh
node scripts/intelligence_eval.mjs live PLAN.json APPROVAL.json ../adbot-audited http://127.0.0.1:8000 PRIVATE-RESULT.json
```
On timeout or uncertain submission inspect the saved website ID and, when available, task ID in the isolated environment before any other submission. The task POST carries a plan-derived idempotency key, but this is not a cross-database spend lock; never rerun an approved plan against a different database or recreate its website after an ambiguous response. The live driver disables form/search input, downloads, persistent sessions and vision. Live interactive demos or export task creation require separate approval and configured schemas; extraction/export results can already be scored from externally produced normalized receipts. Model provider costs and real-site accuracy remain unknown until approved runs. Live normalized receipt review remains manual.

## Verification

33 offline scorer assertions passed in the isolated JavaScript evaluator on the same function bodies serialized into the committed Node script. Full Node CLI, Python/browser matrix and live API driver were not executed here: GitHub connector read access worked, but the execution container could not resolve github.com to clone the repository. No paid inference or site visits were made. The historical benchmark is explicitly not a new result. Issue #11 remains open until current independent XavKit gold records and authorized live trials are available.
