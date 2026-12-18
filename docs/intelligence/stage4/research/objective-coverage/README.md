# Public research completion and release

The [third review](clauses.md) measures follow-up requirements, counterevidence and citation wording on the leased public research worker.

The [second round](#round-two) addresses broader factual questions, ranked alternatives, disagreements and partial publication. The two rounds use separate measured revisions. Neither establishes release readiness.

## Round one

The first candidate agreed with all 19 decisions in the [independently prepared Quick panel](../../reviews/architecture/objective_coverage.py). Broader development probes subsequently found unsupported answers to unparsed objectives. **The first candidate fails the wider completion gate.**

| Measured tree | Revision |
| --- | --- |
| Merged main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Integrated system before this change | `adec590c7e6c9fdf7f04139ed3f31a30e61a066c` |
| Shared coverage rules included in the first candidate | `33f8ff81d3e1f4980c309cb9bd681aa7453125d6` |
| First public research candidate | `282ba93bd47e4dd471fab1d4825a4547254f0c80` |

### Runtime changes

1. Both research routes inspect measured values in the wording of cited statements. Previously a paraphrase could conceal a price conflict, or a different year or entity could make an unrelated dispute apply. The [nine measurement checks](../../../../../backend/tests/test_research_measurements.py) went from 4 to 9 correct. Version 4 of the agent review protocol rechecks earlier verdicts while preserving resource debits.
2. Quick, Deep, Technical and Fact Check use the same objective checks as the website agent. After any pause and after pruning invalid or disputed citations, the evaluator passes only supported factual assertions and actual observation IDs. It counts distinct supported facts by subject, checks questions and source requirements, and limits independence credit for copied passages. A source group is only a possible origin. Inferences, fallback excerpts and uncited observations cannot supply a missing fact.
3. The result includes bounded requirement counts, missing-requirement codes and a verification outcome. Worker completion means an authorized result was stored. Its quality and verification fields identify incomplete research. Direct retains its calculation and draft rules. Shopping retains its offer checks. No private reasoning, generated step IDs or new external permissions enter the result.
4. Research checkpoint version 4 binds the proposal, contrary observations, origins and active context. Recovery rebuilds source groups and rechecks citations, freshness, conflicts and objective coverage. A restored answer cannot mutate the saved claims or accumulate notes across interruptions. Earlier owner-fenced versions 2 and 3 retain their original policy checks and receive the final audit. They lack the full input digest. The digest detects changed state under the existing lease and confers no authority against a compromised database.
5. The shared worker now checks research authority under the same transaction as publication. The checks cover operator policy, current conversation ownership, task identity, worker leases, immutable request and budget, charged usage and output integrity. A late pause holds the projection without redispatch. A failed check withholds answers and memory writes. Changed memory callback output, expired observations and late leases roll back storage and stream events together.

### Paired decisions and cost

[Raw decisions and timings](paired.json) cover 19 scenarios with 15 distinct question texts, four synthetic documents, six supported controls and 13 insufficient candidate sets. The proposal is scripted and the simulated verifier approves every proposed citation. Each scenario collects the documents in memory, runs synthesis, captures a checkpoint and restores the answer. Correct means that the full or partial decision matches the independent label. False complete counts acceptance among insufficient sets. False partial counts rejection among supported sets.

| Measure | Main | Integrated before | First candidate |
| --- | ---: | ---: | ---: |
| Correct decisions | 7/19 | 8/19 | 19/19 |
| False complete | 12/13 | 11/13 | 0/13 |
| False partial | 0/6 | 0/6 | 0/6 |
| Same status and text on recovery | 19/19 | 19/19 | 19/19 |
| Median / p95 elapsed per pair, ms | 7.7704 / 33.3479 | 11.3380 / 46.8232 | 12.7873 / 40.7007 |
| Median / p95 process CPU per pair, ms | 6.1914 / 10.0177 | 7.0760 / 15.5390 | 8.3864 / 13.8265 |
| Peak process RSS including imports, KiB | 73,720 | 74,392 | 74,888 |
| Simulated calls per 19 cases | 37 | 37 | 37 |

There were ten repeats per scenario in two fresh processes per revision, 190 initial runs and 190 resumptions per revision. The p95 uses nearest rank. Timings include capture and recovery and exclude interpreter startup. Shared host contention affected wall time. The additional checks increased median CPU time. No production speedup is established. Live requests, billed tokens, inference cost and browser actions were zero. The scripted proposal supplies the observations verbatim, so citation coverage cannot establish independent real-world citation precision.

Nominal Wilson 95% intervals for decision agreement are 19.1–59.0%, 23.1–63.7% and 83.2–100%. Even 0/13 false completions permits an upper limit of 22.8%. These related development probes were visible to implementers. The intervals illustrate sample size limits and the results do not establish Stage 4 completion rates.

### Publication and regression gates

The [unchanged 31-case fault suite](worker-pairs.json) from `b3471e285ec25dc802106f393ee2c2a66136b88a` passed 0/31 before and 31/31 after in an archived SQLite replay. An earlier run passed 1/31 before the fix. Loss of an execution slot could already be observed by the live watcher depending on timing. The final transaction now checks the slot even when the watcher missed it. Test times include setup and teardown.

The expanded 40-case publication file plus the existing agent publication and research memory integration tests passed **82/82** on SQLite and **82/82** on a separate disposable PostgreSQL 17 database. Pytest took 31.14 and 141.48 seconds respectively. PostgreSQL used the local `pgvector/pgvector:pg17` image on a random loopback port with temporary storage and fsync disabled. These tests exercise transaction logic. They cannot establish durability after host power loss. The [existing research panel](publication-regression.json) retained 46/46 correct decisions over five runs per case.

### Additional open failures

Before extending the parser, a temporary merge of the first candidate and `df996121bc3840703e85314fb91b46a88fdb18d5` produced tree `f86907cb8305f06cd4afd7254db02d7b4e316ada`. It passed 164 focused tests and the independent 19-case panel. The separate [16-request breadth panel](breadth-before.json) exposed nine false completions among 11 insufficient sets and one false partial among five positive controls. The same three proposed facts were used for every request. Unsupported descriptions, comparisons and yes/no questions could still pass when the parser found no explicit requirement. These examples are development diagnostics.

### Reproduction

Use trusted local checkouts of the listed commits and their backend dependencies. The measured environment used Linux, Python 3.12.14, pytest 8.4.2, Ruff 0.14.0, SQLAlchemy 2.0.44 and psycopg 3.2.10. Run from the repository root. Set `MAIN`, `BEFORE` and `CANDIDATE` to the three clean checkout paths, and `MERGED` to the temporary merged source tree. The independent panel is frozen at SHA-256 `5d71607519ec79a3cac3cec4844721d985ff30a9de2e758005ea27b4a9de5633`.

```sh
dir=docs/intelligence/stage4/research/objective-coverage
probe=docs/intelligence/stage4/reviews/architecture/objective_coverage.py
python -IB "$dir/measure.py" "$probe" "$MAIN" "$BEFORE" "$CANDIDATE" > paired.json
python -IB "$dir/worker_pairs.py" b3471e285ec25dc802106f393ee2c2a66136b88a 282ba93bd47e4dd471fab1d4825a4547254f0c80 > worker-pairs.json
python -IB "$dir/breadth.py" "$probe" "$MERGED" > breadth-before.json
python -IB scripts/benchmark_stage4_research.py --tree "$CANDIDATE" --out publication-regression.json --repeats 5
cd "$CANDIDATE/backend"
python -m pytest -q -m 'not browser' tests/test_research_publication.py tests/test_publication_authority.py tests/test_memory_research_integration.py
```

The test fixture selects a temporary SQLite database by default. To repeat on PostgreSQL, supply only a disposable test database through the test environment's `ADBOT_TEST_DATABASE_URL`. The fixture drops test tables between cases. No provider credentials or public network access are needed.

## Round two

| Change | Revision |
| --- | --- |
| Integrated agent and first public research rules | `4c2d876e042bc857e5ed284b5f4765f07b28e64a` |
| First broad-question repair | `07f5021e9a14626c755fa77f881e0fd6584f5dbc` |
| Before the independent worker corrections | `87bfcea5fa79e889876c489e406d5e8b86c5c554` |
| Field-specific correction and disagreement checks | `b335584e3a64b0fd2adf7a134c204ce81cfdd6b6` |
| Rejection handling on partial responses | `0ca317f0f34b33d72d85bdf6b68c335b7d68508c` |
| Adjacent field alerts and corrections | `d4397ab98340d9af4de5ec65a75da6b140670b84` |
| Ordered options and duplicate statement handling | `6831005338fb62e5fe1a9d37510def36ce5248ab` |
| Text-only dispute adapter compatibility | `4a8919cce266a028f87d4b5e44d6fa3ea4cc91c0` |
| Round two research candidate | `cbad17990f4947283e9c73a0c08655dc4ee9eaa6` |

### What changed

The existing factual checks now run on more read-only routes. Descriptions, questions about a relationship, requests for reasons and named rankings retain their original obligations even when separate success criteria are present. Each side of a comparison needs an answer in the selected assertion as well as a cited observation. Rewordings of the same amount or benefit cannot automatically count twice.

The verification code checks whether the selected observation states the requested count, price, time or predicate. A plan or schedule cannot prove the date of an actual past event. Source groups must agree on a measured answer. A year common to two different fares cannot corroborate either fare. Disputes include relevant uncited observations. Compact fields can inherit a visible subject heading, with checks for rival labels, same-subject conflicts and nearby corrections. The counterevidence review uses protocol version 5 and keeps earlier review costs charged when it invalidates a stale result.

When an individual claim lacks approval, a blanket positive verdict cannot promote the same observation on a later partial retry. Verified quotations can survive a rejected paraphrase if separately supported. Context-only observations and unresolved conflicts stay unverified. The partial response logic records rejected observation IDs. A fresh, unambiguous claim-level approval can restore eligibility.

### Development probes and regressions

* The [16 broad requests before](breadth-before.json) improved from 6/16 to [16/16 after](breadth-after.json), with matching fresh and restored decisions in all 16 cases.
* The frozen [52 lexical cases](language-before.json) improved from 28/52 at `07f5021` to 52/52 in the intermediate parser and [51/52 on the final candidate](language-after.json). One original lexical expectation remains unmet. The question asks whether a park is open on Mondays. The source says it is closed on Mondays. Explicit opposite states now answer this yes/no question. The original lexical rubric required abstention and remains unchanged.
* The [existing publication panel](statement-regression-before.json) initially fell to 45/46 because the parser missed a registry that listed a named party as licensed. Recognizing explicit reporting verbs restored [46/46 over 230 trials](statement-regression-after.json). Separate rendered-field tests caught a false rejection of inspection dates. The label parser now preserves the requested time precision while checking for a rival subject.
* The larger regression run exposed nine incompatible calls to the text-only dispute adapter. Its corrected version passed 9/9 measurement tests plus 23/23 field-context tests. The rerun launched at `4a8919c` passed 1,237 tests in 287.20 seconds with 39 browser tests deselected. The last status and date correction passed another focused selection of 92 tests. These selections overlap. The first round PostgreSQL counts apply only to that earlier tree.

### Independent worker diagnostics

The [independent review](../independent/facts2/README.md) initially found 17 false completions and two missed positives in its 63 public cases. That review used a different integrated revision. The following paired replay compares `87bfcea` with `cbad179` on the same five frozen panels. There were **34 distinct question texts and 279 attempts per revision**. Several controls deliberately reuse the same question with different evidence, contradictions or reviewer votes. Results measure agreement on the final decision. A correct rejection counts as agreement. These numbers cannot be used as a task completion rate.

| Panel | Expected complete | Correct before → after | False complete before → after | False partial before → after | Simulated calls before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Public research | 13/63 | 45 → 63 | 16 → 0 | 2 → 0 | 138 → 138 |
| Website agent | 16/73 | 47 → 73 | 21 → 0 | 5 → 0 | 137 → 145 |
| Route and heading variants | 9/39 | 16 → 38 | 21 → 1 | 2 → 0 | 107 → 139 |
| Mirrored public and website checks | 24/80 | 47 → 80 | 31 → 0 | 2 → 0 | 189 → 219 |
| Claim publication and memory | 2/24 | 22 → 24 | 2 → 0 | 0 → 0 | 48 → 48 |

The [paired worker results](worker-matrix.json) contain per-attempt statuses, claim and observation counts, scripted call counts and nominal Wilson intervals for each panel. The intervals assume independent trials. Shared fixtures, repeated phrasings and access to failure examples make that assumption optimistic. All examples became visible during diagnosis. A fresh acceptance cohort is required.

The 24 claim tests separately check whether the target statement appears as a fact, becomes active semantic memory, or receives a verified label on a partial answer. Each error count fell from four to zero. The experiment measures admission of these synthetic statements. It gives no estimate of memory retrieval usefulness.

Across the five panels, 177 decisions matched the expected outcome before the changes and 278 matched afterward. False completion fell from 91 to 1. Missed supported controls fell from 11 to zero. Simulated calls increased from 619 to 689.

One standalone route still completed on a partial HTTP 206 observation. This depends on the concurrent general extraction fix. A [separate three-case replay](http-integration.json) at integrated revision `aab75667be72b5fabcca4c4b9678dd9d6c4ebc27` withheld both partial and error HTTP responses while retaining the supported control. The standalone 38/39 result remains recorded.

Each worker replay used a temporary SQLite database, in-process API, leased worker and readbacks. Search results, pages, model responses and browser observation boundaries were simulated. Fixture reservations of 128 input and 64 output tokens per request exercise accounting. Real provider requests, real tokens, inference cost and real browser actions were zero. The extra simulated calls reflect additional evidence reviews and rejected completion attempts.

### Paired capture and recovery timing

The [latest timing run](paired-latest.json) repeats the same 19 original decisions and ten runs per decision on each tree. The new candidate retained 19/19 correct and unchanged answers on restoration. The same 37 simulated calls per set were used on all three trees.

| Measure | Main | Integrated before | Round two candidate |
| --- | ---: | ---: | ---: |
| Decision agreement | 7/19 | 8/19 | 19/19 |
| Median / p95 elapsed per pair, ms | 20.6433 / 57.6730 | 15.2975 / 42.2911 | 20.1876 / 67.8952 |
| Median / p95 process CPU per pair, ms | 6.8039 / 10.3314 | 7.0931 / 11.2969 | 10.2039 / 23.4418 |
| Peak RSS including imports, KiB | 73,712 | 74,388 | 75,300 |

Median CPU per capture and recovery pair increased by 3.11 ms over the integrated baseline. Concurrent local tests affected the timing distribution. No live throughput estimate is justified.

### Replay the second round

For timings use the round one commands with `CANDIDATE` pointing to `cbad179`. Keep `MAIN` and `BEFORE` unchanged. Set `PREWORKER` to a checkout of `87bfcea`. Run these additional commands from a merged documentation checkout. The worker replays intentionally exit with status 1 for differing judgments. A failure to execute or a missing result must stop comparison.

```sh
dir=docs/intelligence/stage4/research/objective-coverage
archive=docs/intelligence/stage4/research/independent/facts2
probe=docs/intelligence/stage4/reviews/architecture/objective_coverage.py
work=$(mktemp -d)
python -IB "$dir/breadth.py" "$probe" "$CANDIDATE" > "$work/breadth-after.json"
python -IB "$dir/breadth.py" "$probe" "$CANDIDATE" --language > "$work/language-after.json"
for panel in public website route pair claims
do
    python -B "$archive/replay.py" "$panel" "$PREWORKER/backend" "$work/before" || test "$?" = 1 || exit 2
    python -B "$archive/replay.py" "$panel" "$CANDIDATE/backend" "$work/after" || test "$?" = 1 || exit 2
done
python -IB "$dir/worker_matrix.py" "$work/before" "$work/after" \
    "$(git -C "$PREWORKER" rev-parse HEAD)" "$(git -C "$CANDIDATE" rev-parse HEAD)" > "$work/worker-matrix.json"
cd "$CANDIDATE/backend"
python -m pytest -q -m 'not browser' --tb=short \
    tests/test_research*.py tests/test_memory_research_integration.py tests/test_review*.py \
    tests/test_durable_review.py tests/test_adaptive_research*.py tests/test_factual_obligations.py \
    tests/test_publication_authority.py tests/test_provider_consumers.py tests/test_agent_answer_obligations.py \
    tests/test_agent_export_authority.py tests/test_answer_scope.py tests/test_cardinality.py \
    tests/test_execution_intelligence.py tests/test_execution_orchestration.py tests/test_factual_lookup.py \
    tests/test_objective_outcomes.py tests/test_planning.py tests/test_strategy_state.py \
    tests/test_agent_robustness.py tests/test_audit_outcomes.py tests/test_category_enumeration.py \
    tests/test_stage4_field_conflicts.py tests/test_provider_controls.py
```

The archived reviewer runner and the development copy used here share the same five expectation hashes. The archived runner formats imports differently, omits a tracing guard, changes the diagnostic for prohibited network access and checks strict boolean identity on the public completion flag. All measured public completion flags were booleans. The comparison script rejects missing cases, changed expectations, inconsistent persistence checks and non-boolean completion flags. It keeps no credentials, temporary task IDs or model prompts in the projected data.

### Remaining limitations

The English rules are conservative checks for specific kinds of evidence. They cannot prove arbitrary entailment, resolve implicit or multidocument relationships, establish complete source independence or recognize all equivalent facts. Explicitly named rankings support up to ten options. Unsupported modifier, quantity and time constructions can still abstain incorrectly or admit incomplete evidence. Real sites, live providers, multilingual tasks, long-horizon recovery, durable memory reuse and unseen-task accuracy remain unverified by these diagnostics.

In a separate field-transfer review at `91c7edc58cdb19b57e0d0588ffc6a77174db708e`, six literal date controls recovered after the date-label correction. One document dates a previous inspection later than the reported current inspection. The published date matches the literal field. Chronological consistency in that case remains unresolved in the research candidate assessed here.
