# Scope of surrounding statements in a directory description

**The long-description release gate remains failed.** These are component-level development checks on previously published data. The independent trial on `36ca649ea54fe175e8b8c36fbed31fa9fb7c8954` scored 0.4948 on the long panel. Replaying just the decisions affected by `ea935f26d8305fb79a41953ed89af756f8b0af19` and retaining the rest projects 0.5298. The target remains 0.90. No new held-out trial or autonomous workflow is represented here.

## Diagnosis and implementation

The [initial inspection](PLAN.md) found 92 decisions on answerable records stopped as conflicts. A repeated word between two claims sometimes combined with an unrelated denial in a third claim. A future notice elsewhere in a description could also prevent the present offer from being evaluated. Conversely a restriction to a component could be dismissed as an extra service.

* Keep title, literal metadata and description distinct. Preserve the field checker, status, withdrawal, scope, authorization and unsafe-input checks upstream. Retain a restriction to a secondary object and plural references back to the withdrawn assertion. Distinguish a limit on the place or time of delivery from a restriction on what is sold.
* For an unresolved case, examine at most eight sentence or semicolon spans within the original 480-character limit. Keep denial scope when it concerns the request or has an unbound reference. A general word stem can retain a veto. It never establishes class membership. Preserve the complete observed premise and check an independent, verbatim statement where the existing evidence budget permits. A description with pending publication can be considered only after separately checking the current statements. The future proposal may appear at either end.
* An independent exclusion can only reject. A possibly affirmative current statement can only confirm. Return unknown when the separate review cannot resolve it. A missing relative clause cannot convert its stated head into an exclusion. These checks create no new direct matches. Disabling the local classifiers leaves reopened decisions unresolved. All browser, network and generative routing restrictions remain in place.
* Six full-premise local checks and at most two supplemental checks use the existing record budget. The original role, reverse, focus, use and scope checks remain. Neither a supporting statement nor the title can create a positive. The offline policy version is owned by the integrating branch and must be updated before a combined replay.

The approach is conservative and specific to English grammar. Splitting on punctuation can mistake an abbreviation for a boundary. Grammatical references and a paraphrased denial with little lexical overlap can still escape these heuristics. An optional co-offer in `long/7d263ee11a431e2fb8973cdc1bca2661` remains unresolved. The model supported a class expressly offered alongside unrelated prose in `long/87587339a918ad6042a98db250fd2242` and rejected an obsolete amenity in `long/9c00b599f1ed282a604da60c4f4ad835`.

## Iteration record

| Candidate | Observations | Response |
| --- | --- | --- |
| [Baseline](baseline.json) | 15 of the first 41 counterfactual assertions failed. The 11 false holds and four disputed positives were reproduced with scripted checks. | Test both positions of a caveat, and both directions of a qualifier. |
| `82b2dc2` | The first 41 passed but proposed future offerings, suspended activity and apparent title evidence needed separate treatment. | Add pending and historical controls. |
| `cbd2cad` | One of 574 checks failed because an activity under discussion was detached. | Keep unresolved availability, antecedents and prerequisites attached. |
| `29bf71e` | 582 checks passed before new controls revealed partial-attribute and exclusive-offer errors. | Require subject terms outside names and distinguish restrictions on identity from restrictions on delivery. |
| [`f9f57e239b82b42e77a6a495f5d335569d821a0f`](interim/summary.json) | 600 scripted checks passed. Of 117 changed preparations, 13 were correct before and 48 after. Five deferred positives became wrong exclusions. | Check the unmodified current statement apart from the surrounding copy. Keep title evidence out of the decision. |
| [`dc204b0cbc574c044e22922c27bd4f66c61bb469`](statement/summary.json) | 607 scripted checks passed. Of 110 changed preparations, 11 were correct before and 50 after. Two wrong exclusions remained. | Reproduce the co-offer and altered recipient wording with seven new failing tests. Preserve uncertainty on both paths. |
| [`ea935f26d8305fb79a41953ed89af756f8b0af19`](scoped/summary.json) | 614 scripted checks passed, including 106 added controls. | Keep this component frozen for separate review. |

Each changed set compares against the original baseline. Different sets have different denominators. The interim results are retained to make the failed experiments auditable. They are repeated measurements on overlapping rows.

## Measured results

No complete preparation changed among 1,393 original semantic decisions. On the retired long data, 10 conflict holds and one insufficient-evidence hold moved to review. Nine of these reviews could confirm and two could exclude. This leaves 82 unaddressed conflict holds on answerable examples. For the existing [neutral-copy experiment](../layout-transfer/README.md), 98 of 1,393 preparations changed. These are perturbations of the earlier examples, with correlated records and labels inherited from the original. They are a sensitivity study. They do not add independent tasks.

[Raw local assessments](scoped/) use the installation `membership-v1-f7a8bc7dd0922b01` (six files, 593,587,720 bytes). The primary descriptive metric is the number of expected three-way decisions recovered. Unknown is correct only when the reference answer is unknown. Withheld decisions on answerable examples count as failures. An unsupported match is a match on a reference nonmatch or unknown.

| Changed-input sample | N | Correct before | Correct after | Unsupported matches before / after | Formerly correct decisions lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Retired long | 11 | 0 | 10 | 0 / 0 | 0 |
| Neutral extensions | 98 | 11 | 40 | 0 / 0 | 0 |
| All changed | 109 | 11 | 50 | 0 / 0 | 0 |

All 39 recovered decisions were previously deferred. The new decisions comprised 23 correct matches and 16 correct exclusions. All 11 ambiguous labels stayed unresolved. There were no model-unavailable outcomes in either pass. The [neutral-copy projection](scoped/neutral-projection.json) carries forward 1,295 unchanged extended assessments. Extended accuracy rises from 1,031 to 1,060 correct out of 1,393. Its macro F1 rises from 0.7526 to 0.7718. All 21 unsupported positive decisions remain in that projection, compared with 10 in the original short copy. The component does not solve false acceptance of unrelated evidence.

The [long projection](scoped/long-projection.json) carries forward the 379 unchanged semantic and 120 literal observations from the original receipt and substitutes the 11 repeated semantic observations. Every repeated baseline observation matched the old receipt. The projection gives 206/390 correct compared with 196/390. The original grader resamples 13 catalogs in 10,000 draws. Its 95% intervals for semantic macro F1 are [0.4225, 0.5660] before and [0.4616, 0.5968] after. Nineteen unsupported matches and 41 wrong exclusions on the full long panel persist in the projection. These results cannot establish independent generalization, a statistically significant improvement or release readiness.

## Resources

| Across 109 changed rows | Baseline | Scoped review |
| --- | ---: | ---: |
| CPU classifier pairs | 42 | 872 |
| Encoder tokens | 2,208 | 39,413 |
| Median wall time per record | 1.9 ms | 2,908.3 ms |
| Nearest-rank p95 per record | 1,254.6 ms | 8,735.3 ms |
| Aggregate record CPU | 20.09 s | 141.82 s |
| Invocation wall time | 38.56 s | 411.20 s |
| Peak RSS per process | 901,620 KiB | 901,956 KiB |

The [local ledger](runs.json) records commands for scripted checks and identifies each model runtime from its own receipt header. The separate harness checkout field records the enclosing repository revision and can differ from the measured runtime. The first reproduction of the new fixture failures used an uncommitted test file before `2845d8e`. To rerun that failure, use that commit with its unchanged runtime.

Local tokens count encoder inputs. No generative calls, completion tokens or paid inference were used. Each group of 16 observations had a 128-pair ceiling and a 180-second deadline. The existing limit of eight checks per record was preserved including cache hits. The reports retain per-record wall and CPU time, costs and maximum RSS of each invocation. Wall times include model initialization and fluctuate with other work on the shared four-core allocation. These are record-level timings. Job latency, fairness under concurrent tasks and end-to-end effects of consuming the extra task budget require separate validation.

## Reproduce the comparison

Use a Git checkout with component history. The source tree must contain the released panel and transformation under `docs/intelligence/stage4/semantics`. The latter came from `ba6522aa44cc6db5719857a311d5aedf5c7183f1`. The loader verifies its digest and the retired panel inputs. Use Python 3.12.14, [backend dependencies and the installed CPU semantic bundle](../README.md), and separate clean worktrees. For the two earlier experiments substitute `f9f57e239b82b42e77a6a495f5d335569d821a0f` or `dc204b0cbc574c044e22922c27bd4f66c61bb469` for `tip`. Neither the experiment nor the application downloads a model.

```bash
set -eu
base=36ca649ea54fe175e8b8c36fbed31fa9fb7c8954
tip=dc204b0cbc574c044e22922c27bd4f66c61bb469
w=$(mktemp -d)
git worktree add --detach "$w/base" "$base"
git worktree add --detach "$w/tip" "$tip"
s=$PWD/docs/intelligence/stage4/semantics
d=$s/discourse
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_AI_PROVIDER_ORDER='' ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for leg in base tip
do
  b=$w/$leg/backend
  nice -n 12 python -IB "$d/inspect_preparation.py" --backend "$b" \
    --out "$w/$leg.jsonl" >"$w/$leg.json"
  nice -n 12 python -IB "$d/surrounding_copy.py" --backend "$b" \
    --out "$w/$leg-copy.jsonl" >"$w/$leg-copy.json"
  nice -n 16 python -IB "$d/paired.py" prepare "$b" "$s" "$w/$leg-codes.json"
done
nice -n 16 python -IB "$d/paired.py" select "$s" "$w/base-codes.json" "$w/tip-codes.json" "$w/pair"
nice -n 16 python -IB "$d/paired.py" run "$w/base/backend" "$w/pair/projection.json" "$w/pair/baseline.jsonl"
nice -n 16 python -IB "$d/paired.py" run "$w/tip/backend" "$w/pair/projection.json" "$w/pair/candidate.jsonl"
python -IB "$d/summarize.py" "$w/pair" >"$w/pair/summary.json"
python -IB "$d/check_receipts.py" "$w/pair"
python -IB "$d/long_projection.py" "$s/released-longcatalog" "$w/pair" >"$w/pair/long-projection.json"
python -IB "$d/neutral_projection.py" "$s" "$w/pair" >"$w/pair/neutral-projection.json"
```

Use the repository's backend test environment for the scripted checks. Run in the tip worktree without installing any semantic assets there.

```bash
cd "$w/tip/backend"
nice -n 12 python -m pytest -q -m 'not browser' --tb=short \
  tests/test_discourse_scope.py tests/test_{membership*,record_qualifiers,assertion_withdrawal,identity_evidence,clause_conflicts}.py
```

The data seal hashes JSON reserialized with sorted keys using Python defaults. Preparation hashes cover the complete decision or review dataclass, including features and any supporting statement. The fixed projection is identical on both runs and includes changed preparations even when the final prediction does not change. Only the offline evaluator sees the grade manifest. Application calls receive opaque record IDs, the user's request and observed fields. Each receipt records the returned decision, digest of the quote and model usage. Every affirmative and negative result on these changed examples must cite the full description. Use the archived `manifest.json` to check the two preparation digests and projected input hash against a replay. These digests support reproducibility. They cannot establish independent evaluation.
