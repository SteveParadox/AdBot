# Research verification, recovery and measured limits

The research candidate made the expected publication decision on **46 of 46** open development probes, up from **16 of 46** on main. It retained all 14 supported controls and refused or downgraded all 32 unsupported cases. The extra checks increased p95 latency on this fixture. The sample cannot establish real-world factual accuracy, citation precision, objective completion or Stage 4 readiness.

## Scope and provenance

The baseline was #41's merged main at `ff02191853056399a96a5e8b033ed2bd6a4c2821`. The measured runtime was `78848a4d29733bdeacbd7c52d0069e3076fb6b6e` on the isolated `stage4-research-study` branch. The application came directly from main for this experiment. It has no dependency on #40, an offline model, another workstream or an external service. The IDs identify the original measurement commits, which can change on integration. [verification.json](verification.json) also identifies every changed runtime file by SHA-256.

The [development panel](../../../../scripts/benchmark_stage4_research.py) was recorded before application edits in `02f66e4d8d68ec60c2d543f7d871456b6779b9d3`. Its ordered input and label digest is `34ac19191b8a62d0b4e8cdf1a5b6c379aa6a123799cdd77fa00d73f9068cd85d`. The developer could see these cases and used them to refine the implementation. They remain separate from the original acceptance datasets.

## What changed in execution

The prior [research architecture](../../research.md) already separated search and retrieval, model proposal, model verification, deterministic audit and final reporting. The changes extend those stages and preserve the existing website worker, owner scopes, public URL policy, provider selection, model budgets and durable accounting.

| Existing stage | Confirmed risk | Runtime change |
| --- | --- | --- |
| Source grouping | Distinct domains repeated a short release with a new introduction or pointed to one primary source. | `ranking.py` and `retrieval.py` group shared passages, source references and cross-domain canonical declarations conservatively. A canonical hint is retained as a digest. It cannot change the source URL, trigger a fetch or confer credibility. Identical structured retail offers retain their existing treatment. |
| Page and document observation | Fixed character cuts turned an amount into a smaller amount. Nested editable and hidden text reached research snippets. A headed table could lose its body. | `agent/research.py` bounds visible excerpts at statement boundaries and keeps heading context inside one root. It omits partial HTTP responses. `tables.py`, `retrieval.py` and `pdf_worker.py` preserve bounded rows and omit ambiguous or clipped evidence. |
| Follow-up retrieval | A single relevant table stopped on its first page. A stale recovery queue could spend navigation allowance again. | `navigation.py` and `service.py` admit a unique observed adjacent numeric page from a relevant table under existing browser-enabled modes, same origin and path, with at most two linked reads per round. The two slots share the page budget. `checkpoint.py` records the count and binds pending links to a parent and child digest. The normal fetcher still checks policy, cache age and redirects. |
| Quantitative reasoning | Pooled values, column dates, product identifiers, rate periods and percent bases changed meaning. | `integrity.py` preserves exact units, qualified values, identifiers and aligned columns. `comparison.py` uses exact differences and fractions, validates the direction and right-hand percentage base and refuses ambiguous or incompatible measures. Both research routes call these checks. |
| Claim review | Unsupported clauses, missing conditions, unknown labels and selective excerpts survived optimistic approval. | `statements.py` checks individual statements. `evidence.py` reuses the same checks for proposals and the final audit. Recovered excerpts must equal a full cited observation. Retrieved observations retain the immutable provenance fields used to validate quote IDs. `agent/claim_review.py` applies the stronger statement checks to factual research and preserves the separate contract for action summaries. |
| Contradictions and scope | A changed ordering of year and subject hid disputes. A source about a different event could close a geographic or temporal gap. | `graph.py` reconciles polarity, dates and structured row conflicts against retained observations across batches. `scope.py` checks explicit country and time combinations against cited statements, including lists, strict cutoffs and date precision. `gaps.py` reopens unsupported subquestions for the existing planner. |
| Completion | Unverified model-only Direct responses could finish as complete. Exhaustive requests could omit observed rows. | `service.py` keeps the existing exact solver first. Direct returns a new `verification` object. An unresolved computation stays partial. A generated draft remains available but is always partial, including creative writing. Explicit exhaustive table requests remain partial when known rows or forward pages lack cited evidence. |

The web result adds bounded fields to the existing evidence graph. `objective_scope` identifies requested country and period pairs and up to four cited observations per pair. More than 12 pairs leave an explicit unassessed count. `table_coverage` reports observed rows, cited rows, pending pages and completeness for known headed HTML tables. Claim links include subject anchors and stated periods. The projection contains no model deliberation. A source-count heuristic only limits corroboration credit. It cannot prove editorial independence.

The HTML reader examines at most eight tables, 160 rows total including headers, 12 columns and 160 characters per cell. It withholds merged, hidden, nested and malformed tables. A source contributes at most 12 selected passages and rows in this path. A sampled table therefore remains partial on an exhaustive request if any known row is missing. A read-only continuation is optional. Browser-disabled research never gains navigation authority.

## Results and measurement contract

A positive decision is a complete result from `Research.audit_final_claims` for the fact-check and quick cases, absence of analyst and counterevidence findings on the website cases, or acceptance by `numerical_support` on the numerical cases. A false accept counts a positive decision among 32 negative controls. A false reject counts a withheld positive among 14 supported controls. Correctness is agreement with the developer labels over 46 unique scenarios. Positive and negative variants are related. Results count recurring timing trials once per scenario.

| Route | Main correct | Candidate correct | Negative controls | Supported controls |
| --- | ---: | ---: | ---: | ---: |
| Fact check | 6/16 | 16/16 | 12 | 4 |
| Quick research | 3/8 | 8/8 | 6 | 2 |
| Numerical attribution | 4/13 | 13/13 | 8 | 5 |
| Website claim review | 3/9 | 9/9 | 6 | 3 |
| All routes | 16/46 | 46/46 | 32 | 14 |

| Decision metric | Main | Candidate |
| --- | ---: | ---: |
| Correct | 34.8% | 100% |
| False accepts | 24/32 | 0/32 |
| False rejects | 6/14 | 0/14 |

The nominal Wilson 95% intervals for decision agreement are 22.7–49.2% and 92.3–100%. Even a binomial sample with zero false accepts in 32 negatives would have a 10.7% upper bound. The designed sample violates independent random sampling assumptions. These figures illustrate uncertainty and cannot support a deployment claim.

[baseline.json](baseline.json) and [candidate.json](candidate.json) contain the original five repeats per case, 230 timed decisions per revision. [paired.jsonl](paired.jsonl) preserves a second check in main, candidate, candidate, main order with ten repeats per block, 920 additional timings per revision. Each block ran in a new Python process. All blocks reproduced their revision's decisions. Times use monotonic elapsed milliseconds, the median and nearest-rank p95. RSS is peak process memory including imports.

| Measurement | Main | Candidate |
| --- | ---: | ---: |
| Initial median / p95 | 0.432 / 2.045 ms | 0.607 / 5.908 ms |
| Initial peak RSS | 74,556 KiB | 74,208 KiB |
| Paired median / p95 | 0.509 / 2.050 ms | 0.5915 / 4.434 ms |
| Paired peak RSS by block | 75,472 and 74,000 KiB | 74,752 and 74,784 KiB |
| Live model requests, input tokens, output tokens, inference dollars | 0, 0, 0, $0 | 0, 0, 0, $0 |
| Network calls and browser actions in the deterministic panel | 0 and 0 | 0 and 0 |

The paired p95 increased by 2.384 ms. Host load varied during simultaneous work. No throughput, paid cost, token saving or production speedup is established. An intermediate cProfile comparison at 16 repeats per case found redundant URL normalization and repeated grouping. From `391aaf6e9be8545eb94d3c42bb7aec27b13c0918` to `07865c67448cb663cd30c2244b239c13864b2503`, origin-digest calls declined from 2,624 to 128 and lineage passes from 912 to 528 while preserving all 46 decisions. The changes defer reference matching until a reference exists and avoid rescreening the same group before graph reconciliation. They add no persistent cache of user data.

## Test and review ledger

The run used Linux x86-64, Python 3.12.14, pytest 8.4.2, Ruff 0.14.0 and Playwright 1.56.0 under a shared four-core quota and 32 GiB memory limit. Exact commands, package versions, durations, RSS and results are in [verification.json](verification.json). The test selection covered research, factual lookup, review coordination, verification failures, research memory integration and prompt limits.

| Local run | Passed | Deselected | pytest wall time |
| --- | ---: | ---: | ---: |
| Main research selection before edits | 320 | 15 | 41.85 s |
| Candidate with added regressions | 499 | 17 | 69.45 s |
| Candidate exact reasoning and audit outcomes | 41 | 0 | 4.42 s |
| Candidate inline Chromium controls | 6 | 1 | 9.64 s |

The research selection excludes browser-marked tests. Six specific inline Chromium controls were run separately with synthetic HTML and no web server. Other browser cases remain outside this workstream's receipt. The suites emitted existing FastAPI telemetry, Starlette test-client and optional PySocks warnings. Ruff checked the changed Python files and `git diff --check` passed.

The existing simulated quick-research fixture ran six cold and six warm repeats per revision. Its mock median cold/warm times were 176/107.5 ms on main and 436/207 ms on the candidate. Both revisions used four mock HTTP requests and two mock searches cold, then zero of each warm, with median 96 simulated completion tokens per attempt. These measurements include worker and fixture overhead under variable host load and are separate from deterministic decision timing.

[Additional development observations](review-diagnostics.json) record mistakes found after freezing the panel. They are excluded from its score.

- One intermediate gate rejected an established disputed range assembled from two exact measurements. The corrected check permits that direction while refusing to infer a single exact price from a range.
- Synthetic interruptions after the first or second table page retained evidence and existing usage. Recovery rejected altered child URLs. With page budgets of 2, 3 and 7 the navigation fixture progressed from 1, 1 and 1 retained rows to 2, 3 and 3. The two-link cap held.
- The coordination workstream independently reported acceptance of an unobserved annual interval and rejection of a price paraphrase. A follow-up check improved from 4/10 to 10/10. An incompatible monthly versus annual cost comparison is rejected. A different action word in otherwise identical advice can still cause conservative abstention.
- Follow-up place and deadline checks improved from 8/22 to 22/22. These include swapped countries and dates, absent second list members, years used as day-level evidence and a nonexistent leap day. The scope check treats a directly supported negative finding as relevant to a verification question.

## Reproduction

Use the pinned backend development dependencies and installed Chromium. Run from a candidate checkout with clean `backend/app`. The panel creates a temporary local environment, disables model access and supplies synthetic observations directly to application functions. Supply the main checkout as a separate path.

```bash
output=$(mktemp -d)
git worktree add --detach "$output/main" ff02191853056399a96a5e8b033ed2bd6a4c2821
python scripts/benchmark_stage4_research.py --tree "$output/main" --out "$output/main.json"
python scripts/benchmark_stage4_research.py --tree . --out "$output/candidate.json"
index=0
for tree in "$output/main" . . "$output/main"
do
    index=$((index+1))
    python scripts/benchmark_stage4_research.py --tree "$tree" --repeats 10 --out "$output/trial-$index.json"
done
git worktree remove "$output/main"
```

For each package tree, use the same backend environment and run the first test selection below. The latter two commands describe the candidate-only controls.

```bash
cd backend
python -m pytest -q tests/test_research*.py tests/test_adaptive_research_foundation.py \
    tests/test_review_coordination.py tests/test_factual_lookup.py tests/test_verification_incident.py \
    tests/test_memory_research_integration.py tests/test_prompt_lookup_budget.py -m 'not browser' --tb=short
python -m pytest -q tests/test_exact_reasoning.py tests/test_audit_outcomes.py -m 'not browser' --tb=short
python -m pytest -q tests/test_research_observations.py \
    tests/test_research_completion_quality.py::test_ranked_products_survive_repeated_introductions_and_are_all_captured \
    tests/test_verification_incident.py::test_linked_descriptions_are_retained_but_metadata_urls_are_not_facts \
    -m browser --tb=short
```

## Remaining work in priority order

1. Independent held-out testing of substantive entailment, citation precision, abstention and contradicted conclusions is still required. These deterministic checks veto particular errors. A plausible rewording, a subtle unsupported qualifier or sources carrying copied facts without shared text can still fool them. No general inference or provenance guarantee follows from the local scores.
2. Explicit locations use the existing country recognizer. Date checks handle years, ISO dates and simple strict cutoffs. Implicit time zones, relative dates, cities, alternative lists, ambiguous pairings and event identity still require additional verification. A publication date alone cannot establish an event date.
3. Coverage reports concern observed headed HTML tables. Virtualized lists, scanned PDFs, merged cells, unobserved pages and arbitrary navigation require other mechanisms. This stream did not implement OCR or exhaustive live crawling. Recovery checks use a synthetic fetcher. Production lease, database and provider failure behavior needs system-level verification.
4. Profile real long documents and multi-stage workloads with fixed concurrency before changing limits. The latency regression in these local runs remains visible. No paid model, live provider, off-site browser test or independent release audit occurred in this worktree.
