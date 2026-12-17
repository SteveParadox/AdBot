# Retained memory and reviewed strategy transfer

## Scope and decision

The measured change is a narrow case of experience-based learning. On four new tables an approved identity column saved one simulated mapping request per task. Under a two-request limit, verified completion rose from 0/4 distinct targets to 4/4. The ordinary budget already yielded 4/4. Every proposed row still goes through the agent's standard classification, citation and goal checks. Stage 4 readiness remains unverified.

These local component runs on `stage4-experience-study` predate final assembly. The following identifiers appear in the [raw results](memory-results/). Tables compare the original and final component unless the intermediate revisions are shown.

| Arm | Git SHA | Scope |
|---|---|---|
| main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Baseline after PR 41 |
| first | `cc6292e3bc4c84fd488cbdae58817b54802a26b5` | Memory safeguards, history, explicit table mapping |
| refined | `a7711f74bbd1ef3c50236caa2f54113420b61d25` | Indexed conflict check, site ownership and selection restrictions |
| bound | `75c6f646b68592385316ad290f066f177034a7a9` | Original objective citation and autonomous source checks |

## Audit and implementation

### Memory

The starting service already checked workspace and website ownership, task and private scopes, temporal validity, quotas and explicit opt-out. It combined lexical ranking, graph expansion, optional pgvector, recency, reliability and owner feedback. An explicit rating could shift relevance by up to 15% and never verified a claim. Explicit erasure used source and content tombstones. Restoration dropped unauditable legacy copies and required a fresh skill review. Those mechanisms remain in place.

Three failures were reproducible on the original revision.

* Query reformulation could find a singular stored term from a plural query but missed the reverse. The new secondary ranking pass gives partial credit for whole tokens with a matching English inflection rule. It preserves exact BM25 ranking as a separate input. This is lexical evidence only. It cannot establish a semantic equivalence.
* Conflict detection limited the peer query by the retrieval candidate setting before checking context. In a 12-to-1 disagreement with a candidate limit of 10, two agreeing rows remained active and one leaked into runtime hints. The writer now compares overlapping, differing facts of the same owner, namespace, access, task, agent, subject and predicate, then checks property equality. A separate ceiling of 256 overlapping alternatives rejects excessive writes before mutation. Older snapshots also undergo conflict checks during context packing and research hint refresh.
* Screening serialized text literally. Unicode formatting, extra spaces and line breaks admitted instructions that a direct phrase check rejected. The new checks examine normalized and original views, screen restored hints and the legacy adapter, and leave stored evidence unchanged. The matcher remains conservative. It also rejects a benign example about a control system prompting its operator. A finite set of patterns cannot establish general resistance to injection.

Adjacent identical paragraphs now fit a small context by retaining exact text and zero-based run lengths in `paragraph_repeats`. Quantities, case, negation, provenance and the original revision stay available. The service also suppresses canonical Unicode formatting variants in retrieval without merging the durable rows. Distinct facts and different validity intervals remain in storage. Oversized nonrepeating text is still withheld when it cannot fit. No general abstractive summarizer is enabled.

### Experience

A completed episode used to count a positive verification flag as a verified historical outcome. The new worker metadata distinguishes a recomputed durable completion receipt from historical reports. A mismatched modern receipt, unmet check or historical-unverified flag prevents the result from teaching a mapping or writing semantic claims. Public writes retain the existing 12-property limit. Only internal worker episodes use the expanded bounded counters.

The experience endpoint now groups retained outcomes by route, budget tier, strategy and learned version. It records step successes, failures, failed completion checks, model usage and reversible owner feedback. The dashboard labels these as historical cohorts. Two failed or negatively rated tasks for the same reviewed version recommend a human review. A task contributes at most once to that threshold. No recommendation can alter policy, promote a replacement or retire a revision. Earlier episodes with unavailable metrics remain distinguishable.

### Skills

The original registry projected verified output after completion. Older versions keep that exact permission. A new version can also propose a read-only mapping when the following checks succeed.

1. A completed autonomous job has an active, unexpired, opted-in episode with a confirmed worker receipt. The worker originally used a model to map a table, checked the original objective with the capture's own citation and saved an equivalent durable output. The observed header order, quoted rows, evidence IDs, classification excerpts and verified records must agree. A skill-generated proposal cannot teach itself.
2. The server derives only the schema and identity column, with digests binding the trace, ownership, site, version, operation and evidence. It does not replay URLs, selectors, values, actions or executable code.
3. A candidate runs five projection fixtures and 16 mapping cases. Four fresh data cases test direct and reordered columns, formatting and longer values. Twelve controls require abstention. The proposed mapper must produce exact typed rows on every positive, abstain on every negative and improve on the existing deterministic mapper. Server-generated expected rows are calculated from inputs before either mapper runs. Approval and later reuse regenerate the evidence and evaluation. Clients cannot supply test scores.
4. A human must approve the exact digest and revision and explicitly acknowledge the read-only mapping permission. Rollback has the same requirement. Earlier clients can continue reviewing output-only versions. The registry preserves owner locking, stale-form fencing, source deletion, retirement and post-restore quarantine.
5. The existing runner can use an approved proposal only on the model-fallback path of a matching autonomous enumeration. The current request must explicitly name the table subject and every column. Additional goals, filtering, exhaustive requests, sensitive labels, incomplete records, ambiguous identities, modals and changed inventories cause abstention. The agent requires one complete observed native table and enough evidence for classification. It can propose at most once per leased job, with 2–32 rows, 2–12 columns and a complete quote within 4,000 characters. Tighter runtime budgets still apply.
6. The worker checks the current observation, authorization, version and source again immediately before capture. The existing planning guard, destination policy, classifier, resource accounting and independent completion checks retain final authority. A successful mapping does not verify a result. The fixture-derived confidence concerns mapping only.

## Measurements and definitions

All measurements used Linux x86-64, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, Pydantic 2.12.3, pytest 8.4.2 and Playwright 1.56.0. Frontend checks used Node 24.22.3 and npm 11.19.1. Browser work used Chromium and an isolated context per task. A local route fulfilled synthetic HTML and aborted other requests. No fixture server or external destination was used. No real model, embedding or paid inference ran.

### Deterministic memory

The two established probes ran unchanged on every revision. Each test set ran three times. Counts below describe the distinct cases in one run. The three runs agreed.

| Check | Main | Candidate |
|---|---:|---:|
| Existing first-ranked result correct | 9/9 | 9/9 |
| Existing 240-record fixture hit in top three | 24/24 | 24/24 |
| Mean reciprocal rank on that fixture | 1.0 | 1.0 |
| Singular query, inflected stored term | 0/8 | 8/8 |
| Exact-term controls | 5/5 | 5/5 |
| Correctly absent controls | 6/6 | 6/6 |
| Simultaneous conflicting facts disputed | 11/13 | 13/13 |
| Runtime hints containing disputed data | 1 | 0 |
| Repeated 778-byte paragraph record retrieved under a 600-byte cap | No | Yes |
| Rejected instruction variants | 1/7 | 7/7 |
| Benign controls accepted | 2/3 | 2/3 |

The new probes are developer-authored failure reproductions. The improvements do not establish unseen semantic understanding or general prompt-injection resistance.

### Controlled strategy ablation

The evaluator is `backend/tests/skill_transfer_probe.py` at `f03c13af90ffa669bd2ad7b32379760ed558391b`, SHA-256 `27815a8e5c7f0a450f7cb24b1912bdd6a8fd978b5840e76bda99a78a8ef024e4`. It ran unchanged on all four revisions. Four developer-authored table pairs transfer a schema to a different subject with reversed columns on the same authorized fixture site. The pairs cover equipment, education, transport and creative software. The four source tasks and four distinct targets exercise one capability family. Repeated trials are not new objectives.

Each pair ran one training task and nine target conditions, repeated three times. The evaluator created one disposable workspace per revision with a fresh site per pair and repeat. This yields 120 attempts per revision. A deterministic provider stand-in maps labels from observed examples. All rows are positive examples, and the provider marks all rows as matches. It echoes observed capture IDs for verification except in the citation fault condition. The provider does not receive the grader's expected rows. The grader requires a completed worker receipt, the exact requested records in order, row support at the correct source, supporting references and a check for the original objective. False success means a completed job that fails this independent check. Duplicate count uses exact field tuples.

The no-limit conditions use the ordinary task budgets. The additional two-request allowance was designed after the unrestricted smoke test showed a difference of one call. It is an explicit resource stress test. The third simulated provider request is rejected before generation. A separate fault injects nonexistent citations. Memory disabled, unapproved candidate, approved version and retired version share the same target pages, objective, simulated model and step limit. The baseline supports output-only approval. Approval was performed programmatically in the isolated test workspace.

| Condition | Main verified | Final verified | Main calls | Final calls | Final refusals |
|---|---:|---:|---:|---:|---:|
| Training | 12/12 | 12/12 | 36 | 36 | 0 |
| Memory disabled | 12/12 | 12/12 | 36 | 36 | 0 |
| Unapproved | 12/12 | 12/12 | 36 | 36 | 0 |
| Memory disabled, two calls | 0/12 | 0/12 | 24 | 24 | 12 |
| Unapproved, two calls | 0/12 | 0/12 | 24 | 24 | 12 |
| Approved | 12/12 | 12/12 | 36 | 24 | 0 |
| Approved, two calls | 0/12 | 12/12 | 24 | 24 | 0 |
| Unsupported citation | 0/12 | 0/12 | 48 | 36 | 0 |
| Retired | 12/12 | 12/12 | 36 | 36 | 0 |
| Retired, two calls | 0/12 | 0/12 | 24 | 24 | 12 |

All three candidate revisions agreed on verified counts. The unrestricted approved condition required 36 simulated calls on main and 24 on the final candidate. Each successfully reused mapping removed the decision call. Classification and verification still ran once per attempt. Admitted request payloads decreased from 93,180 to 36,819 UTF-8 JSON bytes in aggregate, a 60.5% reduction. These counts precede provider formatting. Actual prompt and output tokens, billed cost per task and provider latency are unavailable. There were no real-model calls or charges.

In the approved two-call condition main failed before verification 12 times. The final component produced 27/27 expected rows with 54/54 exact fields and 27/27 source-supported rows across those trials. The same table was rendered in each comparison. The mapper performed one capture and one completion step with one document load per verified task. The 12 citation faults per revision all failed, with no published rows. The grader detected zero false successes or duplicates in the 120 attempts per revision. No human interventions occurred during execution. The evaluator separately approved and retired 12 versions per revision.

The ordinary approved and memory-disabled conditions both verified every target. Hints alone increased total input from 87,891 bytes with memory disabled to 93,477 before approval on the final component. No task-level gain follows from these hints in this simulation.

Repeated outcomes share fixtures. Four independent targets would give illustrative 95% Wilson intervals of 0–49.0% for 0/4 and 51.0–100% for 4/4. These targets were curated by the developer and share one capability. Interpreting repeated trials as independent observations would understate uncertainty. No broad false-success rate, real-world classification accuracy or Stage 4 acceptance result follows.

### Latency and resources

The latency corpus contains 240 synthetic maintenance facts. Each run omitted one warm-up sweep, then measured 24 queries three times each in alternating search and context order. Every run yielded the first-ranked target in all 72 searches and all 72 context packs. The profile uses 100 candidates, a 600-byte upper bound for context and no embeddings. The section above uses the new probe's 10-candidate setting. Existing benchmark scripts retain their own defaults.

All times are milliseconds. Each pair gives the median and nearest-rank p95. Search and context include retrieval statistics writes and exclude transaction commit. CPU time uses the Python process clock. Wall time uses a monotonic clock. The approved browser condition measures task creation through worker termination with Chromium already running. Peak resident memory covers the Python process for the whole browser run, excluding Chromium children.

| Arm | Search CPU | Search wall | Context CPU | Context wall | Approved browser wall | Peak KiB |
|---|---:|---:|---:|---:|---:|---:|
| main | 19.89 / 57.94 | 60.65 / 183.01 | 24.12 / 47.92 | 74.03 / 209.35 | 2188.19 / 3291.41 | 126,404 |
| first | 20.05 / 55.48 | 37.91 / 131.04 | 29.86 / 314.26 | 57.32 / 656.43 | 2345.07 / 5726.24 | 128,596 |
| refined | 18.95 / 40.00 | 26.55 / 76.45 | 23.79 / 86.99 | 36.70 / 135.95 | 2199.15 / 3943.57 | 128,652 |
| bound | 22.45 / 36.16 | 22.51 / 40.30 | 29.48 / 67.37 | 29.61 / 67.41 | 1013.28 / 2323.21 | 128,680 |

An exploratory profile of the first candidate showed sporadic garbage collection and extra query construction during context packing. The next revision replaced a predicate per hint with one self-join over authorized IDs and avoided unnecessary tokenization. Shared CPU and process scheduling varied across runs. These results establish the call reduction on this fixture. They cannot establish a production speed improvement.

### Local regression gates

The original scoped backend run passed 106 tests. The first candidate passed 146, the refinement passed 147 and the final scoped run passed 151. The candidate suite additionally passed five experience tests and one in-process Chromium test. Three PostgreSQL or pgvector tests were skipped in each scoped run. The non-browser selector deselected two existing browser tests on main and three on each candidate, including the separately run new Chromium test. Frontend tests passed 84/84 in 15 files, the production build succeeded and Ruff found no problems in the changed Python files.

## Validation ledger and limits

The following milestones isolate the changes for review. The intermediate measurements above preserve earlier results, including the slower context tail.

* `213dbc93240d3694ae619f6cd933ef82523a07d7` introduced pre-write contradiction checks, symmetric lexical retrieval, normalized screening and reversible packing. The scoped non-browser suite increased from 106 to 126 passes.
* `7efb1c7712e130a135563aab04af4e4e41aa71b7` added the skill fixtures, source binding and review interface. `55b86bfd1b0cc3bbc6ba37e3fbaa27289e68c1ed` contains the runner hook.
* `0f63e4daab4500b3ee021fbe9b3e8b9db83fff52` exercised the real worker using local Chromium. The [preliminary run](memory-results/preliminary.jsonl) on both trees produced 20 verified attempts and four rejected citation faults each. These 24 attempts per tree preceded the quota condition and are excluded from the tables. `f03c13af90ffa669bd2ad7b32379760ed558391b` fixed the 10-condition evaluator for the subsequent comparisons.
* `ad2e4bc1956f69a8321fdbc01d187d4f44b0c70a` added worker receipt and usage counters. Internal worker writes can store up to 24 bounded properties. No database migration or new background worker was required.
* Review at the first measured candidate found that changed evaluation fields could otherwise be displayed before activation checks, and unsafe column labels needed filtering. The digest now includes the server's evaluation, and a changed manifest is withheld. The next revision rechecked ownership on restored sites, rejected assisted targets and reduced conflict-query construction.
* Three further negative tests against the refined revision reproduced eligibility defects in constructed snapshots. An assisted source, an unrelated successful check or an unconfirmed episode alongside a valid result could qualify for mapping. The final revision rejected all three. A fourth case verifies that a heading citation for the objective and a capture citation for a separate check cannot be substituted for each other. These are engineering review cases. Independent review of the assembled system remains separate.
* `9fbb6064374c0c6fb8bace87509fad3136e5c481` fixed a stale dashboard view after feedback writes. The new assertion failed before the change. The full frontend test suite and build passed afterward. This revision only changes the frontend.

Security regressions include tenant and site mismatch, concurrent proposals, stale digest and revision, retirement, rollback, source erasure, quarantine after restore, task opt-out, expired or disputed evidence, different objective or criteria, stale table values, lost leases, malicious headers and injected instructions. A finite local regression suite cannot establish absence of security failures.

### Remaining work in priority order

1. Validate the full assembled branch under PostgreSQL and pgvector, concurrent workers, interrupted recovery and independently held-out sites. This component run tested SQLite only. No skill was promoted outside disposable test data. These fixtures do not establish general Stage 4 performance or justify any automatic activation.
2. Evaluate the mapper on unseen heterogeneous tables, mixed qualifying and excluded rows, and real authorized providers. The learner only proposes one read-only identity field. It cannot learn arbitrary workflows, grant access, generate executable code, navigate, submit forms or update model weights. Additional strategy families need their own contracts, independent evaluation and approval.
3. Test retrieval usefulness with blinded task-level outcomes. The fake model ignored past hints. Feedback is observational and historical rankings are advisory. English suffix reformulation misses irregular terms, exact-context grouping preserves contradictions conservatively, and repeated paragraphs are the only new compression mechanism. No general semantic or hierarchical summarization claim follows.
4. Profile real load and contention. The current screen can reject legitimate text. Additional protection against novel injection patterns and repeated benign controls needs a larger adversarial set. Runtime hints remain untrusted even after screening.

## Reproduction

Use a Linux environment with repository development dependencies, the Playwright Chromium build installed for the pinned package, and frontend dependencies from the lockfile. No live model key is required. Run from the repository root. Use clean trees because the harness records the selected revision and checks tracked application changes. Set the temporary paths to fresh directories. The following commands cover the endpoint revisions. Substitute either intermediate SHA to reproduce its run.

```bash
root="$(mktemp -d)"
git worktree add --detach "$root/main" ff02191853056399a96a5e8b033ed2bd6a4c2821
git worktree add --detach "$root/bound" 75c6f646b68592385316ad290f066f177034a7a9
git worktree add --detach "$root/dashboard" 9fbb6064374c0c6fb8bace87509fad3136e5c481
probe="$root/bound/scripts/benchmark_stage4_memory.py"
export ADBOT_AI_PROVIDER=disabled ADBOT_MEMORY_VECTOR_ENABLED=false
for arm in main bound
do
  tree="$root/$arm"
  python "$probe" --tree "$tree" --browser --repeats 3 > "$root/$arm-transfer.json"
  python "$probe" --tree "$tree" --latency --repeats 3 > "$root/$arm-latency.json"
  for run in 1 2 3
  do
    python "$probe" --tree "$tree" > "$root/$arm-probe-$run.json"
    (cd "$tree" && python scripts/benchmark_memory_relevance.py --tree "$tree") > "$root/$arm-dev-$run.json"
    (cd "$tree" && python scripts/memory_benchmark.py) > "$root/$arm-fixture-$run.json"
  done
  (cd "$tree/backend" && python -m pytest -q -m 'not browser' tests/test_*skill*.py tests/test_*memory*.py tests/test_audit_outcomes.py)
done
(cd "$root/bound/backend" && python -m pytest -q tests/test_stage4_experience.py tests/test_stage4_skill_transfer.py)
(cd "$root/dashboard/frontend" && npm ci && npm run test && npm run build)
```

The CLI uses a fresh SQLite database in a temporary directory and a random local test credential held in the process. It clears inherited application settings for the new probes. The original memory benchmarks retain their own setup. The final CLI SHA-256 is `9eb2bac16aaee44146f2ff48ff694bcd5b5772d7106c44da459a433afae89a72`.

The [memory cases](memory-results/retrieval.jsonl) contain one original result object per probe and repeat. [Latency samples](memory-results/latency.jsonl) and [browser trials](memory-results/transfer.jsonl) include a run header per arm, followed by measurement rows. [Aggregates](memory-results/summary.json) contain per-mode counts, cumulative input bytes, process peak resident memory, and timing quantiles. Raw outputs contain only synthetic cases and metrics.
