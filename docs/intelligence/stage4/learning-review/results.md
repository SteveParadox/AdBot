# Memory and learning integration review

The original ordering failure was isolated to test configuration. Independent local review then reproduced separate runtime defects in retention, provenance, recovery, retrieval and opt-out. See the [initial audit](audit.md) for the order of discovery. This work does not establish Stage 4 capability or justify a release.

## Reviewed revisions

| Revision | Commit | Backend application tree |
| --- | --- | --- |
| Integrated rehearsal | f39721e14ead44839687cbe5795cd47dd8eb2938 | 793795a3722462d32c12d248f670dff00c0b0fb3 |
| Isolated test registry | 8094ee14831b344757a2cbe26b99a2217103abf9 | 793795a3722462d32c12d248f670dff00c0b0fb3 |
| First runtime repairs | 76de7d601c6105842a4bbc70e3bf2c9cdcfccd1a | 23cc84e0c61e6bcaecb985b0ab2af1588c9c9353 |
| Follow-up runtime repairs | ae670fb9b90e413023cceee28f5354ca91313c66 | 1cc0e9d99e10db40b5d2478e9b58cc057022b4ac |

The test-first commits are a95ed758d984773beedadbe5155834b040006721 and f6faa5d6dc8ee1930bca55e95dbc4e2fd3501c22 on study-learning-integration. All measured work used local synthetic data on Linux with Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, Pydantic 2.12.3, pytest 8.4.2 and Ruff 0.14.0. The tests use disposable databases. Tests of optional embedding dispatch use in-process stubs. There were no real provider requests, billed tokens, browser actions or external writes.

## Paired results

| Probe | Before | After | Raw observations |
| --- | ---: | ---: | --- |
| Eight original controls in isolation | 8/8 | 8/8 | [before](order-before.jsonl), [isolated](order-after.jsonl) |
| Same controls following synthetic outbound registration | 0/8 | 8/8 | [before](order-before.jsonl), [isolated](order-after.jsonl), [final](order-final.jsonl) |
| Original memory, retention, experience and skill regression selection | 180/180 | 180/180 | [before](existing-before.jsonl), [final](existing-after.jsonl) |
| Review suite against unchanged runtime and repaired runtime | 2/28 | 28/28 | [before](review-before.jsonl), [final](review-after.jsonl) |
| Recovery suite against rehearsal and repaired runtime | 5/25 | 25/25 | [before](recovery-before.jsonl), [first repair](recovery-first.jsonl), [final](recovery-after.jsonl) |

Each count is a passing assertion case over executed cases. The eight screening variants also occur in the original local suite. These grouped regressions share fixtures, include related parameterizations and were designed after inspecting the system. They are unsuitable as independent held-out tasks or as estimates of real-world failure frequency. Every ordered replay intentionally skips the outbound test immediately after construction. Browser coverage is excluded. The [combined local suite](pytest-after.txt) passed 233 cases with one deselection and three warnings.

The recovery fixture for a boolean receipt version originally assigned a Python dictionary differing only by a boolean in place of integer 1. SQLAlchemy considered the values equal and elided the write. The fixture now forces JSON persistence and verifies the restored type before running the unchanged rejection assertion. Both baseline arms were replayed with that correction.

## What changed in the running system

* **Memory corrections** retain the source job, conversation, scope, temporal end and earliest permitted expiry. Current facts split at correction time. A historical or scheduled fact keeps its original interval. Retired records cannot be reopened, and a rejected replacement rolls back inside a larger transaction. The original and replacement remain connected for erasure.
* **Consolidation** dates the combined provenance from the latest source start. Earlier valid-time queries follow the original dated assertions in search and graph views. The consolidated record observes the earliest source expiry from its first version.
* **Bounded retrieval** checks token boundaries and permitted inflections before the lexical candidate cap. New entries fold Unicode case in their search-only representation. The original text, evidence and units remain unchanged.
* **Worker consent** requires a Boolean opt-in for both legacy and unified memory. Restored runners obey the operator setting, task state and cancellation. The worker rechecks its lease and task before legacy hint refresh, before dispatching an embedding and again when reading the results. Research retains its separate workspace gate.
* **Experience summaries** select the latest retained observation per source task before the sample cap. Cumulative counters from a replayed failure now contribute one task and one vote. The summary omits malformed receipts, inconsistent totals and broken provenance. The dashboard continues to show historical measurements. Recommendations cannot modify policy or activate any skill.
* **Promotion and reuse** require the retained episode to identify the original task. For modern jobs the learning path compares the terminal receipt to the worker's current deterministic adjudication and checks durable external effect receipts. The checks cover creation, approval, reuse and immediate pre-execution revalidation. Restored approvals still require a new review and explicit acknowledgement of the mapping permission. This review used the normal authenticated API in a disposable test workspace and never promoted a production skill.

## Timing controls

The original local latency probe measured 240 records and 24 queries over three measured repetitions after one full warmup. Each mode made 72 measured requests. All 72 in each mode and revision ranked the intended memory first. The lexical candidate limit was 100, the context byte ceiling was 600, and vectors and models were disabled. Durations include ranking and the retrieval-counter updates. They exclude the transaction commit. Each timing pair below gives median and nearest-rank p95 in milliseconds.

| Revision | Search wall | Search CPU | Context wall | Context CPU | Peak process RSS in KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Unchanged runtime](latency-before.json) | 26.960 / 51.682 | 26.375 / 45.546 | 37.787 / 92.054 | 37.171 / 55.146 | 74,304 |
| [First repairs](latency-first.json) | 19.898 / 25.164 | 19.895 / 24.677 | 26.105 / 35.346 | 26.061 / 35.342 | 74,300 |
| [Follow-up repairs](latency-after.json) | 22.772 / 37.726 | 22.724 / 34.877 | 30.678 / 67.724 | 30.349 / 67.719 | 74,380 |

Median wall time fell in this run. Context p95 CPU time increased from 55.146 to 67.719 ms. The machine was shared and the first repair showed different tail behavior. These samples do not establish a speedup or rule out a tail regression under load.

## Reproduction

Use a clean repository with the commits above available locally and the pinned backend dependencies installed. Run from the repository root with the final review tests and replay script. Each replay extracts the requested backend snapshot, copies only the selected review test when needed, starts one pytest session and emits call statuses without payloads. The failing baseline commands intentionally exit 1.

~~~sh
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled
review=docs/intelligence/stage4/learning-review/replay.py
base=f39721e14ead44839687cbe5795cd47dd8eb2938
fixture=8094ee14831b344757a2cbe26b99a2217103abf9
first=76de7d601c6105842a4bbc70e3bf2c9cdcfccd1a
final=ae670fb9b90e413023cceee28f5354ca91313c66
python "$review" "$base" alone
python "$review" "$base" ordered
python "$review" "$fixture" ordered
python "$review" "$fixture" alone
python "$review" "$fixture" review
python "$review" "$base" recovery
python "$review" "$first" recovery
python "$review" "$final" review
python "$review" "$final" recovery
python "$review" "$final" ordered
python "$review" "$base" existing
python "$review" "$final" existing
~~~

For timing, run the following command once in each clean checkout of the fixture-only, first repair and follow-up repair revisions. Results are printed as JSON. The stored files only compact whitespace.

~~~sh
python scripts/benchmark_stage4_memory.py --latency --repeats 3
~~~

For a combined run on the final revision, use the following commands from the repository root.

~~~sh
ruff check --config backend/pyproject.toml backend/app/cognition/memory backend/app/cognition/skills \
  backend/app/agent/runner.py backend/app/agent/memory.py backend/tests/test_stage4_recovery_review.py \
  backend/tests/test_stage4_memory_review.py backend/tests/conftest.py docs/intelligence/stage4/learning-review/replay.py
cd backend
python -m pytest -q -m 'not browser' --disable-warnings --tb=no \
  tests/test_stage4_memory_review.py tests/test_stage4_memory.py tests/test_stage4_experience.py \
  tests/test_intelligent_memory.py tests/test_research_memory.py tests/test_memory_experience.py \
  tests/test_cognition_memory_retention.py tests/test_cognition_memory_scaffold.py \
  tests/test_cognition_skill_fixtures.py tests/test_cognition_skills_scaffold.py \
  tests/test_reviewed_skills.py tests/test_skill_boundaries.py tests/test_stage4_skill_mapping.py \
  tests/test_stage4_recovery_review.py \
  tests/test_audit_outcomes.py::test_partial_outcome_retains_stable_facts_without_claiming_completion \
  tests/test_audit_outcomes.py::test_repeated_decisions_reuse_only_embedding_and_refresh_rows \
  tests/test_audit_outcomes.py::test_no_embedding_without_context_capacity
~~~

| Input | SHA-256 |
| --- | --- |
| test_stage4_memory_review.py | 1727b6b7e16ce3e51db88d7050196c76cbf5bbb8ccfea9c24a5b688cabdfae81 |
| test_stage4_recovery_review.py | 43fe6ec1332420845a5b217079119fd31606ee0755003a255c642a7aaebe57f0 |
| replay.py | 7d8e99733a9fff5f9ca3b01fde6e692cd7fdc3e8c669521d74aefe203a592544 |
| benchmark_stage4_memory.py | 9eb2bac16aaee44146f2ff48ff694bcd5b5772d7106c44da459a433afae89a72 |

## Remaining work

1. Validate the PostgreSQL regular-expression path, collations, pgvector and concurrent lease transitions under service load. The SQLite results here cannot establish those properties.
2. Measure search tails near the workspace quota with longer documents. Existing pre-upgrade search text has no automatic backfill for multi-character Unicode casefold expansions. Earlier stored corrections or summaries are not retroactively rewritten.
3. Retest browser transfer using held-out sites and independent graders. This review establishes bounded reuse and rejection behavior on synthetic fixtures. It does not measure a general learning gain or authorize new task families, automatic promotion or release.
