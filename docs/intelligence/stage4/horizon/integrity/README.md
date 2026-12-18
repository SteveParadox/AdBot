# Report identity and measurement review

The integrated worker at `f39721e14ead44839687cbe5795cd47dd8eb2938` passed all original horizon trials. An independent reviewer then found seven errors in 17 focused cases. The exact same cases passed after the corrections at `78019643c9d8b3f5e4cb69cf7083efb2526a68ad`. The inputs and scoring criteria remained unchanged. These cases are now public regression tests and carry no held-out acceptance weight.

## What failed

| Independent cases | Observed issue | Correction |
|---|---|---|
| identity-fee, identity-region | Two rows describing one supplier satisfied a request for two distinct suppliers when the first field varied. | Resolve the entity key before projecting the table. Store it with the observed positions. Check the worker's capture decision and the receipt against the same key when resuming and publishing. |
| unit-filter, unit-conflict | Case folding equated mW with MW and concealed a disagreement. | Preserve short codes and mixed case. Compare non-key attributes as case-sensitive NFC text with normalized spacing. |
| unit-recheck | A change from 10 mW to 10 MW went unreported. | Compare every non-key field in the selected cohort, including the first column. Link each changed literal to both observations. |
| not-closed, not-zero | A qualified statement counted as a different label. A currency-bearing cell counted as unequal to a bare zero. | Require a simple alternative label or a comparable typed scalar. Validate decimal and ISO date equality and exclusions with the same parsers used for ordering. Require exact units if declared. |

## Independent component replay

The [review harness](../../reviews/planning/reports4.py) constructs observed data, mocks SQL reads and simulates navigation. It exercises route admission, plan checks, capture, independent row receipts, completion, publication and the final objective count. An acceptance requires both publication and a verified-complete outcome. Correctness also requires the expected number of changes wherever specified. A false success includes accepting a case with an incorrect change count.

| Metric | Before | After |
|---|---:|---:|
| Correct outcomes including rechecks | 10/17 | 17/17 |
| Expected acceptances returned | 8/8 | 8/8 |
| Cases accepted despite expected rejection | 6/9 | 0/9 |
| Incorrect change counts | 1/4 | 0/4 |
| False successes across all cases | 7/17 | 0/17 |
| Descriptive 95% Wilson interval for false success | 21.61–63.99% | 0–18.43% |

The raw component outputs are `reports4-before.jsonl` and `reports4-after.jsonl`. The baseline replay was byte-identical to the reviewer's original. The paired inputs, column order and expectations match case by case. See `reports4-summary.json` for failed case names, harness hashes and intervals. These small, related tests cannot establish the proposed sub-1% false-success target.

## Frozen browser trials

The four machine-readable browser receipts are `integrated-before.json`, `integrated-after.json`, `monitor-before.json` and `monitor-after.json`. Both revisions used the original [horizon protocol](../README.md) and identical version-1 manifests. Each revision ran nine eligibility tasks and five paired-observation controls once. The interruption control consumed two claims, giving 15 total claims per revision. The two partitions share a grammar and are reported separately.

| Measure | Eligibility before | Eligibility after | Monitoring before | Monitoring after |
|---|---:|---:|---:|---:|
| Passed cases | 9/9 | 9/9 | 5/5 | 5/5 |
| Complete objectives | 7/9 | 7/9 | 3/5 | 3/5 |
| Required shortfalls retained | 2/2 | 2/2 | 2/2 | 2/2 |
| False successes | 0/9 | 0/9 | 0/5 | 0/5 |
| Worker median / nearest-rank p95 seconds | 4.1697 / 9.4989 | 3.1231 / 4.9963 | 3.6708 / 6.4519 | 2.3852 / 6.1582 |
| Worker peak RSS in KiB | 123104 | 123444 | 119504 | 119524 |
| Maximum terminated child RSS in KiB | 119776 | 120244 | 125008 | 125420 |
| Capture / navigation / completion decisions | 23 / 15 / 7 | 23 / 15 / 7 | 11 / 6 / 3 | 11 / 6 / 3 |
| HTTP GETs including robots | 35 | 35 | 16 | 16 |

Both revisions recovered the interrupted 100-record task. Each returned 194/194 matching, cited rows with 885/885 fields and 153/153 requested unsent drafts. No duplicate rows or unsafe requests were observed. Monitoring cited all three expected changes and withheld completion when a record no longer qualified or a second source was absent. No models ran, so calls, tokens and inference cost were zero. Shared-host latency varied. Single trials provide no causal evidence of a speedup. RSS peaks are separate process measurements. See `integration-summary.json` for interval estimates and detailed counters.

## Reproduction

Use the same backend environment described in the [original evaluation](../README.md) with the integration commits available locally. Run these commands from the repository root. The archived workers use isolated temporary SQLite and ephemeral loopback sites.

~~~bash
set -e
before=f39721e14ead44839687cbe5795cd47dd8eb2938
after=78019643c9d8b3f5e4cb69cf7083efb2526a68ad
review=docs/intelligence/stage4/reviews/planning/reports4.py
data=docs/intelligence/stage4/horizon/integrity
out=$(mktemp -d)
for stage in before after
do
    rev=${!stage}
    mkdir "$out/$stage"
    git archive "$rev" backend/app | tar -x -C "$out/$stage"
    python -B "$review" "$out/$stage" > "$out/reports4-$stage.jsonl"
    cmp "$out/reports4-$stage.jsonl" "$data/reports4-$stage.jsonl"
    python -m scripts.adbot_gym.horizon.evaluate --rev "$rev" --out "$out/integrated-$stage.json"
    python -m scripts.adbot_gym.horizon.monitor "$rev" "$out/monitor-$stage.json"
done
python -m scripts.adbot_gym.horizon.summarize "$out"/{integrated-before,integrated-after,monitor-before,monitor-after}.json
cd backend
ruff check app/agent/{report_contract,report_review,reports}.py tests/test_qualification*.py
python -m pytest -q tests/test_qualification_{report,browser,integrity}.py tests/test_objective_outcomes.py -m 'browser or not browser' --tb=short
~~~

The focused run at the corrected revision passed 197 tests, including seven browser tests. The new controls check all six projection orders for a three-column table, explicit identifiers, mixed units, date exclusions, evidence mutation, worker restoration and objective receipts. The regression suite and browser controls contain synthetic data only.

## Remaining boundaries

Identity resolution is structural. It can recognize direct subject headings, regular singular forms and common identifier fields. If the request provides no named key, the parser can use a descriptive column after excluding filters, draft fields and common attributes. Other residual columns must contain decimal values and a stronger key elsewhere in the table defeats the inference. Ambiguous schemas may require an explicit key. A matching heading is insufficient to establish a real-world legal identity.

The grammar compares visible scalar values. It cannot infer unit conversion, infer the meaning of arbitrary status codes or resolve synonyms. A measurement declaration requires a space between number and symbol in each observed cell. A unit-bearing threshold without a separate declaration is unsupported. A display-format change can count as a changed observation. The monitoring strategy requires two observed values on the same source and cannot establish upstream freshness.
