# Recalling a verified route when an answer changes

A limited context could fit one historical hint. The previously verified answer displaced the association that helped the browser find it. This mattered on a return visit when the field value changed.

The new ranking applies to an opted-in first factual read with two eligible research memories, one unambiguous association and a successful two-step history for the same question. It checks the owner, site, completed outcomes, observed links, current policy and previous unredirected first hop. The model sees a marked historical hint and must select a currently available action. Current observations, claim checks and the receipt still determine completion. This affects neither permission nor the memory budget. An eligible rerank adds a database read of first steps from two source jobs.

## Controlled results

Six subjects in **one public synthetic workflow** each received a seed question, a different target question, and the target again after its answer changed. Each arm seeded its own site. The memory switch applies to the target and repeat. These controls were prepared by the implementer and frozen before the ranking change. They measure the interaction with a deterministic simulated model that can use a hint. They provide no estimate of real-model performance or Stage 4 acceptance.

| Verified with the current answer and source | Prior | Latest |
| --- | ---: | ---: |
| Seed across both arms | 12/12 | 12/12 |
| Target, memory off | 2/6 | 2/6 |
| Target, memory on | 6/6 | 6/6 |
| Changed answer, memory off | 2/6 | 2/6 |
| Changed answer, memory on | 2/6 | 6/6 |

For changed answers with memory enabled, first choices of the correct page rose from 2/6 to 6/6. The earlier answer was shown 6 then 0 times and the association 0 then 6 times. The descriptive Wilson 95% intervals for completion are 9.7–70.0% and 61.0–100%. All cases share a template. These are paired observations with little statistical power. Across 36 attempts per revision, each had zero observed false successes, duplicate loads, unmarked hints, hints outside decisions or budget discrepancies.

| Resources for six changed answers, memory on | Prior | Latest |
| --- | ---: | ---: |
| Simulated calls | 18 | 18 |
| Page loads | 12 | 12 |
| Request / response bytes | 96970 / 2983 | 98630 / 3520 |
| Input / output token proxies | 34633 / 998 | 35187 / 1176 |

Across all 36 jobs wall time was 27.715 then 31.538 seconds and peak child RSS was 122912 then 123896 KiB. The run used local Chromium, SQLite, the worker, API and a simulated HTTP model. No paid inference occurred. The sample supports a narrow gain in verified outcomes at slightly higher context use. No speed improvement was established. Changed associations, other layouts and live models remain unverified.

## Reproduction

Use Python 3.12 with backend test dependencies and installed Playwright Chromium. The replay uses the public memory-benefit harness and its independent grading function. The grader requires exact current claims, evidence from the observed page, matching checks and a verified completion receipt. Per-job score rows are in prior.jsonl and latest.jsonl. Ignore the auxiliary stored field in both files. The in-process harness supplies tuples where that diagnostic expects JSON lists, so it always reports zero. No completion or recall metric uses that field.

Run the frozen replay from `4daae5394dc3fa04857f3a6e7fa21240086f7098` against each application checkout. Use a fresh output path for each.

```bash
study="$PWD/docs/intelligence/stage4/reviews/choice-priority"
for rev in 548ae065ed0a9be1a24e8e4b38a046db2239014b 15da0e445efa4602bfd1aeb1eedbfbc9fb04a03b
do
    git worktree add --detach "../choice-$rev" "$rev"
    (cd "../choice-$rev" && python -IB "$study/replay.py" "../choice-$rev.jsonl")
done
```

The latest checkout also passed 230 local regression tests with three skips and one browser test deselected. The browser replay above was separate.

```bash
cd backend
python -m pytest -q tests/test_history_choice.py tests/test_hint_dispatch.py tests/test_memory*.py tests/test_stage4_memory*.py tests/test_cognition_memory*.py tests/test_intelligent_memory.py tests/test_stage4_experience.py tests/test_research_memory.py -m 'not browser' --tb=short
```
