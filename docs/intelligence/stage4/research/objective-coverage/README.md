# Public research completion and release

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
