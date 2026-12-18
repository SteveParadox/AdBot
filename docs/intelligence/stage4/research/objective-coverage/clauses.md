# Follow-up requirements and disputed status

The [paired worker decisions](paired-clauses.tsv) compare the local integration at `b181e6a91e3037a4137b7074f14a9803cd963b20` with `c13b6a2a22bf22a3a91c728bf9abda6e0845e310`. Both ran the public subset of the [independent factual review](../../reviews/factual-repeat/README.md) from `0996cc6652d09267c5be5bac087f038974f6f503`. These examples had been disclosed before the repair. They measure regression behavior on scripted evidence.

## Paired outcomes

Each arm used one attempt per case, 42 attempts spanning 14 distinct question texts. Agreement means the worker's verified completion flag equaled the independently assigned expectation. A false completion means the worker verified an insufficient response. A missed positive means it withheld a sufficient one. The denominators below separate the two errors.

| Public Quick worker | Before | After |
| --- | ---: | ---: |
| Decision agreement | 38/42 | 42/42 |
| False completions | 2/25 | 0/25 |
| Missed positives | 2/17 | 0/17 |
| Scripted synthesis and review calls | 84 | 84 |
| Active semantic observations across runs | 71 | 70 |
| Additional diagnostic controls | 2/2 | 2/2 |

The nominal 95% Wilson interval for agreement is 77.93–96.23% before and 91.62–100% after. Repeated questions and shared fixtures violate the independence assumption. Zero false completions on these 25 counterexamples gives no population guarantee. Two additional controls used four scripted calls per arm and are excluded from the 42 attempts.

The harness used Python 3.12.14, isolated temporary SQLite databases, the in-process HTTP API, a leased worker, synthetic retrieval and optimistic model outputs. It checked citation IDs, final results, streamed text, events and active memory. The public subset made no provider requests or browser actions and incurred no inference cost. It cannot establish remote-model accuracy, browser performance, general factual reliability or Stage 4 readiness.

## What changed

* `425ea2b971201de5ab3521dd77421be209f5632c` shares citation formatting across routing, ranking and requirement parsing. Counts still use the original request. A separately requested attribute must appear in the selected answer and its own approved observations. A mere mention of a policy is insufficient. Equivalent present-tense status verbs now share a conflict key while retaining subject, audience, date and tense. Specialist receipts from versions 3–5 cannot authorize new publication. Rechecking still consumes budget.
* A price response with no requested policy now receives `verified_partial`. When an observed policy was omitted from the answer, the worker previously withheld completion only for source count. It now also records `question_focus`. A status conflict formerly entered semantic memory as a settled fact. The answer now records `unresolved` and both sides are excerpts. The two restored positive decisions were a citation-format variation and an explicit ordering with a citation request.
* `4a2da561e7b69017b9eef76605dc25ff1ff8febf` added embedded questions and a bounded route check for read-only follow-ups. Ten additional development controls improved from 0/10 to 10/10. This routing change does not enable the direct single-field shortcut.
* The first two candidates scored 18/19 on the earlier [architecture panel](../../reviews/architecture/objective_coverage.py). Both missed a required resource description following a quantified topic. `c13b6a2a22bf22a3a91c728bf9abda6e0845e310` carries a single explicit topic into its following attributes and matches a named resource to a passive statement with the same owner and a concrete supplier. Four development controls covering funding, heating, cooling and a separate physical attribute improved from 0/4 to 4/4.

On the final candidate the focused backend selection passed 1,027 tests with 17 deselected and three dependency warnings. Ruff found no issues in the changed Python files. The selection excluded browser execution.

The final revision agreed on 19/19 architecture and 16/16 broader cases. Each restored run preserved its answer and decision. The original lexical panel stayed at [51/52](language-after.json), with the same disagreement over whether a supported negative answer addresses a yes/no question. The [publication panel](publication-clauses.tsv) recorded 46/46 correct decisions and 138 timing samples. It scores the last of three invocations per case. Elapsed median and nearest-rank p95 were 1.077 and 5.782 ms per local check. Peak process RSS was 75,516 KiB including imports. Concurrent workloads affect these timings.

These bounded rules cover explicit English constructions. Unusual paraphrases, ambiguous antecedents and relationships spanning several statements can still require human review. The evidence graph does not prove semantic entailment.

## Reproduction

Use the installed backend dependencies and two clean checkouts at the revisions above. Set `BEFORE` and `AFTER` to their absolute paths. Run from a checkout containing the archived review. A mismatch on the older fresh set returns code 1. Inspect each row for fixture errors and failed consistency checks before counting disagreement.

```sh
review=docs/intelligence/stage4/reviews/factual-repeat
evidence=docs/intelligence/stage4/research/objective-coverage
probe=docs/intelligence/stage4/reviews/architecture/objective_coverage.py
work=$(mktemp -d)
expected=1
for tree in "$BEFORE" "$AFTER"
do
    label=$(git -C "$tree" rev-parse HEAD)
    status=0
    env -i PATH="$PATH" nice -n 16 python -B "$review/check_fresh.py" public \
        "$tree/backend" "$work/$label/fresh" || status=$?
    test "$status" = "$expected" || exit 2
    expected=0
    env -i PATH="$PATH" nice -n 16 python -B "$review/check_fresh.py" --controls public \
        "$tree/backend" "$work/$label/controls" || exit 2
done
python -IB "$probe" "$AFTER" > "$work/architecture.json"
python -IB "$evidence/breadth.py" "$probe" "$AFTER" > "$work/breadth.json"
python -IB "$evidence/breadth.py" "$probe" "$AFTER" --language > "$work/language.json"
python -IB scripts/benchmark_stage4_research.py --tree "$AFTER" --out "$work/panel.json" --repeats 3
cd "$AFTER/backend"
nice -n 16 python -m pytest -q -m 'not browser' --tb=short tests/test_research*.py \
    --ignore=tests/test_research_pipeline.py tests/test_agent_answer_obligations.py \
    tests/test_answer_scope.py tests/test_cardinality.py tests/test_factual_lookup.py \
    tests/test_factual_obligations.py tests/test_factual_routes_and_obligations.py tests/test_durable_review.py \
    tests/test_review_attribution.py tests/test_review_coordination.py tests/test_review_field_context.py \
    tests/test_review_partial_excerpts.py tests/test_review_units.py tests/test_objective_outcomes.py
```

The [paired projection](paired-clauses.tsv) joins the two `public.raw.jsonl` files for each panel by immutable case key. It records the expected completion flag and both outcome codes, decision labels, missing criteria, graph conflicts, reported claims, observations, active semantic memory counts and scripted calls. The review's `audit.verify_fresh` passed for every row in both arms. All projected values for the baseline also match the earlier public archive at `8706d8260e6dcea5f1343deb21a755146e33fa7d`. The archived fixture digests are `da705b992226d27768321eaf6c141217e66b3ec8c4dda49e094ce66d54c2213a` for the full 90-case input and `45d0cbbfb95575c266c401fcf7ae72e13ca455e110001949cac3d30438bf3d60` for the six diagnostic controls.
