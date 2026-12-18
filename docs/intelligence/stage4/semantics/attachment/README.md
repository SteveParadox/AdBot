# Evidence attachment in catalog membership

**Keep PR #40 open at these revisions.** On the retired Newdev catalog, 33 of 44 paraphrases were recognized. The fixed requirement is at least 36. Correcting the role of a reference improved precision and the proportion of useful decisions. It did not establish unseen semantic transfer. No site, generator, live model API or private acceptance panel participated.

## Frozen comparisons

The [plan](PLAN.md) dates from `a2451a7415eee85c40ffe111d9ede1b469f31738`. The baseline was `14601773544e1928790d0a20b9065a041706f090`. Its [complete recorded application replay](../functional-reranking/results/baseline/) is pinned by digest in [the comparison program](check.py). The candidate was `11015f2ed3d9f0a63a1f1e7f185f7372a018a094`, membership-v4.2 and paired-v14. Its [complete fresh replay](results/candidate/) is preserved at `4d9ebb9fd1229f4a0b34ec268df505858f4a6743`. The signals digest is `7542e96037efb0f09467c7687ba9f282c40c8967076c399cc407ef5925358a5e`.

The [original acceptance thresholds](../calibration-v4/PROTOCOL.md), panel projections, model identities, fitted coefficients and verdict thresholds were unchanged. Counts below are unique record–objective assessments. A record can be tested with several objectives. All seven panels were previously released for development. The original coefficient training population overlaps this comparison. Catalog and panel refits re-estimate coefficients using the original eligible training observations after removing the relevant group. They do not undo prior developer exposure to these catalogs.

| Mean balanced F1 across objectives | Semantic cases | Baseline | Candidate | Candidate held catalog | Candidate held panel |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 96 | .9491 | .9491 | .9422 | .9365 |
| Retired first blind | 390 | .9479 | .9505 | .9447 | .9412 |
| Retired reserve | 284 | .9309 | .9335 | .9156 | .9217 |
| Retired Newdev | 391 | .8920 | .9251 | .9251 | .9251 |
| Companion controls | 72 | 1 | 1 | 1 | 1 |
| Multi-sentence challenge | 64 | .9219 | .9219 | .9219 | .9219 |
| Constraint stress | 96 | .8003 | .8003 | .8003 | .8003 |
| Pooled | 1,393 | .9089 | .9186 | .9138 | .9137 |

Correct semantic decisions rose from 1,260 to 1,279. Five false positives were removed and none added. No correct verdict was lost. Eighteen of the nineteen corrections also held under the panel refit. The 129 separate literal category and tag operations remained correct. The paired pooled change was .00966 with a descriptive 95% whole-catalog bootstrap interval of .00375–.01669. The same fixed seed and 10,000 catalog draws as the earlier comparison were used. For the additional stress diagnostics, the lowest objective remained .375. The 21 errors there are an unresolved weakness.

| Retired Newdev | Baseline | Candidate | Candidate 95% interval |
| --- | ---: | ---: | ---: |
| Objective-balanced F1 | .8920 | .9251 | .8989–.9489 |
| Precision of asserted matches | 106/111 | 107/108 | .9494–.9984 |
| Definite coverage of decidable cases | 305/337 | 318/337 | .9136–.9636 |
| Correct definite decisions on decidable cases | 291/337 | 308/337 | .8791–.9394 |
| Recall on labeled paraphrases | 33/44 | 33/44 | .6056–.8543 |
| Correct deferrals on unresolved cases | 44/54 | 44/54 | .6916–.8962 |

The F1 interval resamples catalogs. The remaining intervals are descriptive Wilson intervals and do not adjust for clustering. The paired Newdev F1 gain was .03302 with interval .01384–.05623. The weakest Newdev objective stayed at .6042. Both the frozen model and both grouped scoring modes fail the paraphrase gate. The previous held-catalog reserve utility shortfall recovered from .8979 to .9021. The [detached retired grader](results/newdev-score.json) agreed on all Newdev objectives and retained all 39 errors, including one positive on unresolved evidence. The [full diagnostics](results/diagnostics.json) use `scope` for the immediate baseline and `candidate` for the measured revision. The [paired decisions](results/predictions.jsonl) retain unchanged rows and all three sets of decisions for each revision.

## Implementation and rejected alternatives

* Host ownership, the object of a separate action and audience-as-topic evidence are distinguished from a primary offer. Direct contradictions remain unresolved. A repeated modifier is insufficient to equate a withdrawn item with a separately asserted current activity. English plural handling now preserves heads ending in doubled s and related suffixes.
* On a constrained pair of clauses, a separate asserted activity can support rejection of an unresolved item. Full-description probes remain unchanged. The two optional questions challenge the first judgment using the original activity in isolation. The uncertain clause continues to block a positive verdict even under an overconfident substitute model. This route corrected 13 of 13 applicable public cases. The subset contained only nonmembers, so it provides no estimate of sensitivity.
* When complete identity or usage support is weak, the classifier can check an explicitly described provider or principal item without its dependent object. A fragment cannot create a positive. This challenge ran on 13 cases and corrected five unsupported positives. The remaining correction involved the distinct current offer. Cases overlap development decisions and were inspected during refinement.
* An unrestricted challenge of every ambiguous multiclause item was rejected. Of 174 items from the released panels and first authored controls, 30 prior deferrals would have been corrected but 69 unresolved items would have been incorrectly rejected. The [exploratory records](results/exploration/broad.jsonl) and [pair receipts](results/exploration/broad-usage.json) preserve 1,388 evaluated pairs, four cache hits and 38,051 input tokens. These calls are separate from the application replay.
* The [intermediate votes](results/exploration/changed-votes.jsonl) retain all deviations from baseline during differential development. The first narrower variant `v2var` still ignored relevant details in two follow-up inquiries. The next version `v3a` removed support from one real second offer on Newdev. Preserving a separate offer and the entire qualification inquiry resolved the observed losses. Those two intermediate versions were local experiments. Their votes are diagnostics, with no complete runtime cost comparison. The final `v4f` differential agreed with every fresh semantic signal, including the 116 authored cases.
* The first 60 [authored contrasts](contrasts.json) improved from 54 to 59 correct. The [56 follow-up variations](variations.json), prepared after the first errors were known, improved from 28 to 44 correct. Neither set was included in the main metrics. These are highly correlated author checks. Remaining errors include unrelated exclusions blocking a real primary offer, incomplete paraphrase recognition and declines to decide on past availability. A transaction such as a sale cannot be independently verified from mere listing presence. This study did not remove that objective constraint.

## Operational cost

| Measure across 1,522 assessments | Baseline | Candidate |
| --- | ---: | ---: |
| Evaluated pairs | 6,606 | 6,740 |
| Cache hits | 18 | 18 |
| Classifier input tokens | 189,424 | 193,124 |
| Unavailable assessments | 0 | 0 |
| Batch process CPU seconds | 384.889 | 583.401 |
| Elapsed batch seconds | 717.196 | 1,082.261 |
| Median and p95 elapsed milliseconds | 402.3 / 1,253.6 | 618.6 / 1,982.9 |
| Peak process RSS in KiB | 902,920 | 902,484 |

The candidate used 134 more evaluated pairs and 3,700 more input tokens. No row exceeded eight requests. Runtime overhead cannot be isolated from these separate runs on a shared machine. In particular, 1,493 rows had identical signal records and equal pair counts. Those rows alone consumed 378.70 versus 560.08 CPU seconds in the per-assessment timers. Model-thread time across all rows rose from 377.698 to 574.095 seconds. No speed improvement is claimed. Generator calls, output tokens, browser actions and paid inference were all zero for this offline classifier study.

## Focused follow-up

At `24ffd3e2453aaa8f4ad75e83d64160f6e3f9ade0`, membership-v4.2.1 and paired-v15, additional checks separated an owner's host object, mounted parts, coordinated bundles, expired offers, purely historical descriptions and contingent availability. A deliberately optimistic model exposed stale direct positives and plural possessive hosts. Ten of eighteen initial probes failed before the follow-up. A first bundle interpretation also admitted an importer used in conjunction with another item, which led to a narrower grammatical test. The supplemental tests cover this failure and both possessive spellings.

The [per-panel preparation digests](results/prepared.jsonl) were identical across the two candidate commits for all 1,522 public inputs. These compare every fixed decision and the full prepared inference inputs using two isolated processes. The complete application timing table above refers solely to `11015f2`. The follow-up preparation comparison did not invoke NLI. The fresh [60-case](results/followup-contrast/) and [56-case](results/followup-variations/) installed-model replays preserved all 116 decisions, with 59 and 44 correct respectively. One explicit current offer became a direct verdict. The two follow-up panels consumed 238 local pairs, 5,427 tokens and 30.248 CPU seconds, with zero unavailable assessments. Combined-branch replay and unseen evaluation remain separate requirements.

## Reproduction

Use the repository with the source commits above on Linux x86-64 with Python 3.12.14, NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. Install the two [integrity-checked offline assets](../calibration-v2/) for `membership-v1-596d35055680d64f` before going offline. The default paths use only the previously released development data tracked here. Select an available CPU slot on a different host.

~~~bash
set -euo pipefail
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
d=docs/intelligence/stage4/semantics/attachment
work=$(mktemp -d)
reference=14601773544e1928790d0a20b9065a041706f090
candidate=11015f2ed3d9f0a63a1f1e7f185f7372a018a094
followup=24ffd3e2453aaa8f4ad75e83d64160f6e3f9ade0
for stage in reference candidate followup
do
  mkdir -p "$work/$stage"
  git archive "${!stage}" backend scripts | tar -xf - -C "$work/$stage"
done
run_local() { nice -n 12 taskset -c 3 python "$@"; }
run_local "$d/check.py" --backend "$work/candidate/backend" --out "$work/graded"
cmp "$work/graded/diagnostics.json" "$d/results/diagnostics.json"
for stage in candidate followup
do
  run_local "$d/prepared.py" --backend "$work/$stage/backend" > "$work/$stage-inputs.jsonl"
  cmp "$work/$stage-inputs.jsonl" "$d/results/prepared.jsonl"
done
for stage in reference candidate followup
do
  prefix=$stage
  if [[ "$stage" == reference ]]
  then
    prefix=baseline
  fi
  args=(--backend "$work/$stage/backend" --revision "${!stage}")
  if [[ "$stage" != followup ]]
  then
    run_local "$d/../calibration-v4/transfer.py" "${args[@]}" --out "$work/$prefix-runtime"
  fi
  run_local "$d/contrast.py" "${args[@]}" --out "$work/$prefix-contrast"
  run_local "$d/contrast.py" "${args[@]}" --dataset variations --out "$work/$prefix-variations"
  cmp "$work/$prefix-contrast/signals.jsonl" "$d/results/$prefix-contrast/signals.jsonl"
  cmp "$work/$prefix-variations/signals.jsonl" "$d/results/$prefix-variations/signals.jsonl"
done
cmp "$work/baseline-runtime/signals.jsonl" "$d/../functional-reranking/results/baseline/signals.jsonl"
cmp "$work/candidate-runtime/signals.jsonl" "$d/results/candidate/signals.jsonl"
run_local "$d/broad.py" --backend "$work/reference/backend" --out "$work/rejected"
cmp "$work/rejected/broad.jsonl" "$d/results/exploration/broad.jsonl"
~~~

The candidate's 381 focused backend tests passed, with 30 browser tests deselected. The follow-up expanded the suite and passed 623 tests, with 65 browser tests deselected and three dependency warnings. Ruff passed on changed runtime, test and evaluation scripts. These results exclude browser, service-dependent and independent acceptance gates.

~~~bash
cd "$work/followup/backend"
nice -n 12 taskset -c 3 python -m pytest tests/test_membership*.py tests/test_clause_conflicts.py \
  tests/test_offline*.py tests/test_directory*.py tests/test_classification*.py \
  tests/test_{category_enumeration,inventory_conditions,inventory_permissions,structure_discovery,structured_categories,structured_grounding,structured_source_generation,unseen_category_transfer,xavkit_benchmark}.py \
  -q -m 'not browser' --tb=short
~~~
