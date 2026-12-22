# When a different speaker describes a listing

An independent statement about the listing's name can make its description longer without strengthening the evidence of membership. In the [scope study](../README.md), 21 unsupported matches remained in the neutral-copy projection. This additional component withheld seven of them on a targeted replay. It made no new positive claims. Three of the seven withdrawals were the correct response. Four remain errors because the evidence supported a definite exclusion.

**Keep the release gate closed.** All examples in this study are public development records or perturbations of them. The nine cases were selected by applicability and reused for every comparison. The result does not estimate performance on new categories.

## Causal checks

The [plan](PLAN.md) was recorded in `030ace347593cebff509a7268beb69b1684e8abe`. In the [baseline diagnostic](baseline.json), 312 of the 314 full-text positives had paired observations with the original, unpadded word-count signal. Keeping the full model scores and substituting only that original signal changed nine decisions, six of them unsupported. The original text is a diagnostic aid available to the evaluator. The application has access only to the observed listing.

The runtime checks a provisional full-text match only when the identity, function and role probes each lack majority support, and there is no explicit assertion or existing supporting-statement check. The earlier scoped affirmative decisions stay isolated. A relative clause, attachment to the requested activity, multiple references or a title acting as subject prevents the title from being treated as a detached object. Exact category, tag and direct results are unchanged. The proposed veto cannot assert an exclusion, create a new match, or change any authority.

The original calibrated length feature is the logarithm of one plus a count capped at twelve. It averages word count with the number of distinct content terms. The first deterministic experiment considered three ways to ask whether length alone changed the verdict.

| Candidate calculation on published signals | Unsupported matches withdrawn | Correct matches withdrawn |
| --- | ---: | ---: |
| Exclude only the clause containing the name | 0 | 0 |
| Use the most detailed remaining sentence | 5 | 2 |
| Count the connected activity statements | 7 | 2 |

The third variant preserved explicit offers and counted statements that shared content with the request. Without either, it used the strongest remaining statement by length. The same calibrated scores, role, reverse, denial and scope checks remained. This sensitivity analysis only informed which cases to replay. Simulation alone was insufficient.

## Local classifier trials

Every run used the pinned CPU assets, disabled generators and the same nine observations with digest `5a236b5e0a866c1079ea64d2d91985d45333783054ec2beac118e4c6177a4b46`. The baseline receipt was collected once and reused. Each trial includes full model startup. There were 36 measured assessments across nine distinct inputs. No model was unavailable.

| Trial | Correct / 9 | Unsupported matches | True matches retained | Pairs | Encoder tokens | CPU for assessments | Median / p95 wall per input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Scope baseline | 2 | 7 | 2 | 56 | 2,522 | 14.35 s | 1,857 / 43,771 ms |
| [Connected statements](deterministic/summary.json) | 3 | 0 | 0 | 56 | 2,522 | 13.62 s | 907 / 32,138 ms |
| [Additional corroboration](bounded/summary.json) | 3 | 1 | 0 | 72 | 2,888 | 15.57 s | 2,947 / 18,262 ms |
| [Upper bound on information](final/summary.json) | 5 | 0 | 2 | 56 | 2,522 | 14.86 s | 1,671 / 28,339 ms |

The supplemental variant used two spare slots on a complete, unmodified activity statement for eight disputed proposals. A ninth lacked sufficient allowance. It recovered neither lost true positive and reinstated an unsupported match on `neutral/d90b6fada418166b8b20`. The implementation removed that path. Processing every clause together remains important where one statement explains how the activity differs from the requested one.

The final rule was developed after inspecting the failures. Function words and repetitions can carry information in a sentence. The rule gives each word full credit up to the existing cap and asks if a provisional positive would still hold. A decision that survives this generous upper bound remains unchanged. Only the counterfactual feature value is used for reconsideration. There is no new classification threshold or additional model call. Replaying the complete nine-case cohort retained `neutral/68144448791599905948` and `neutral/759c08fc81626df52d83`, which both preceding variants lost.

The [invocation ledger](runs.json) records the harness checkout, measured runtime and peak resident memory. The four measured invocations used 867,264, 918,132, 902,156 and 855,340 KiB peak RSS respectively. The shared four-core allocation was running other work. P95 equals the largest observation with this sample size. These timings cannot establish a speedup.

## Impact and limitations

All 3,176 preparation payloads were byte-equivalent after canonical JSON serialization, with the same aggregate digest `57504244c00c76b3d239a65ec1f67834d1a9bbcc2b0b2eac184b6df9d6d62da1`. The sensitivity check runs after provisional classification. The eligibility scan covered 827 published positives outside the previous 109 scope changes. None of the 1,393 original inputs or 390 long semantic inputs triggered a new veto.

The projection for neutral copies contains 98 earlier scope replays, nine disjoint attribution replays, and 1,286 unchanged published decisions. It yields 1,063/1,393 correct versus 1,060/1,393 for scoped review alone. The neutral-copy macro F1 estimate moved from 0.7718 to 0.7747. The original grader's 95% catalog bootstrap intervals are [0.7443, 0.7999] and [0.7475, 0.8024]. Unsupported matches decreased from 21 to 14. Decidable coverage decreased from 966 to 962 of 1,177 because four wrong assertions became abstentions. The actor check can miss implicit actors and irregular inflections, and the attachment of a title to a statement can be uncertain. Interactions with future calibration, new languages and unknown environments require independent evaluation.

The initial scripted run reproduced 10 unsupported outcomes in 18 cases. Additional confirmation tests exposed the trade-off in the intermediate variant. Five regression assertions failed before the final rule. The final scripted suite passed 645/645, including 31 attribution controls. The 16 receipt and label mutation tests rejected malformed evidence on each replay.

## Reproduce

Use Bash and the Python 3.12 environment and [semantic installation](../../README.md) described in the [scope study](../README.md). The released long panel, layout-transfer perturbations and reproduced baseline receipts must be available in the source tree. The scope study recorded the earlier measured changes. The scripts check source digests, compare to those earlier results, reject missing or mutated receipts and keep the grade manifest out of application calls.

```bash
set -eu
w=$(mktemp -d)
scope=ea935f26d8305fb79a41953ed89af756f8b0af19
deterministic=aab59c0ddb2b8eaa13f649740beab13fcdade656
bounded=5ceb2c082b0f05cff64e2f3eb835d915d98509b8
final=056c54b1e841933bca975fdac4192aeac0cd959e
for leg in scope deterministic bounded final
do
  git worktree add --detach "$w/$leg" "${!leg}"
done
s=$PWD/docs/intelligence/stage4/semantics
d=$s/discourse
a=$d/actor
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_AI_PROVIDER_ORDER='' ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
nice -n 15 python -IB "$a/sensitivity.py" "$s" "$w/scope/backend" | cmp - "$a/baseline.json"
for leg in scope final
do
  nice -n 15 python -IB "$d/paired.py" prepare "$w/$leg/backend" "$s" "$w/$leg-prepare.json"
done
python -c 'import json,sys
x,y = (json.load(open(p)) for p in sys.argv[1:])
assert x["codes"] == y["codes"] and len(x["codes"]) == 3176' "$w/scope-prepare.json" "$w/final-prepare.json"
for leg in deterministic bounded final
do
  options=()
  if [[ $leg == final ]]
  then
    options=(--cohort "$w/deterministic-pair")
  fi
  out=$w/$leg-pair
  nice -n 15 python -IB "$a/project.py" "$s" "$w/$leg/backend" "$out" "${options[@]}"
  cmp "$out/projection.json" "$w/deterministic-pair/projection.json"
  if [[ $leg == deterministic ]]
  then
    nice -n 15 python -IB "$d/paired.py" run "$w/scope/backend" "$out/projection.json" "$out/baseline.jsonl"
  else
    cp "$w/deterministic-pair/baseline.jsonl" "$out/baseline.jsonl"
  fi
  nice -n 15 python -IB "$d/paired.py" run "$w/$leg/backend" "$out/projection.json" "$out/candidate.jsonl"
  nice -n 15 python -IB "$a/reconcile.py" "$s" "$out" > "$out/summary.json"
  nice -n 15 python -IB "$d/check_receipts.py" "$out" --source "$s"
done
```

Use the repository backend test environment without separately installed semantic assets for the scripted tests.

```bash
cd "$w/final/backend"
nice -n 12 python -m pytest -q -m 'not browser' --tb=short \
  tests/test_discourse_actor.py tests/test_discourse_scope.py \
  tests/test_{membership*,record_qualifiers,assertion_withdrawal,identity_evidence,clause_conflicts}.py
```
