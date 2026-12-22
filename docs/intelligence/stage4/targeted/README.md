# Asset-free membership experiment

**Do not merge this experiment.** It fixes some public abstentions and preserves more exclusions, but over-abstains on new objectives. The separate verified-progress change can be reviewed without it. This branch does not supersede the outstanding #40 work, which has a different membership implementation. Reconciling the two implementations is still required before integration.

| Implementation | Revision |
| --- | --- |
| Review assembly | `548ae065ed0a9be1a24e8e4b38a046db2239014b` |
| Verified progress, independent of classification | `48db733daee16c5678e9797696736f806a458242` |
| Initial role calibration | `907957eecb089e68b45aa3ccdca3a393fd742889` |
| Functional predicates | `c708d323d50bad756314164c219f6204a02924a2` |
| Requested capabilities | `21825b3aba37d871be3580f5d5662de38a56e972` |
| Combined application tested here | `e30dd51f8addc85485c2c9620b8afd645bbf1b08` |

## What changed

The same bounded CPU classifier serves observed directory records and the public membership interface. Exact category and exact tag comparisons preserve punctuation and require the corresponding field. Grammatical roles distinguish direct offers, modified nouns, some requested actions, dependency on a different product, explicit denial, uncertainty and retraction. Unknown scope, partial tags, unresolved contradictions and unproven exclusions can block completion. A separate typed category can corroborate a modified noun. Qualified inventory requests preserve the condition for rechecking after a checkpoint. The worker will not let a generative classification replace these protected decisions. The recognizer is English-only and does not supply general paraphrase knowledge.

Training diagnostics use six previously released panels from #54 and four synthetic training sets. A 95% Wilson precision lower bound of 0.80 is the experimental floor for three learned rule tiers. Direct identity scored 52/52, related role 44/44 and modified noun 33/33 on this material. The fitted lower bounds are 0.9312, 0.9197 and 0.8957. Other explicit checks are deterministic and have no confidence estimates. The bounds summarize selected training observations, are optimistic after rule development and are not calibrated per-record probabilities. The script compares the modifier tier with withholding its predictions. The broader calibration data still has high abstention. No per-domain answer tables, optional model installation, network or generative inference are used by the new rules. Earlier application category-specific logic in the assembly is unchanged.

## Public local Gym

One primary trial per split using the original public keys and a pinned container. All changes in exact pass count came from membership, which includes literal operations. All other primary task types together were unchanged. These are mixed component and workflow checks. They cannot establish an autonomous completion rate. The reported 59/60 protected abstentions are a separate measurement and were not replayed.

| Metric | Assembly | Combined |
| --- | ---: | ---: |
| Development | 99/115 | 108/115 |
| Validation | 123/137 | 129/137 |
| Membership including literal operations | 6/36 | 21/36 |
| Erroneous semantic abstention on determinate cases | 25/25 | 15/25 |
| Appropriately unknown | 6/7 | 7/7 |
| Development semantic macro F1 | 0.100 | 0.598 |
| Validation semantic macro F1 | 0.111 | 0.444 |
| Development median / p95, ms | 0.408 / 207.621 | 0.476 / 223.047 |
| Validation median / p95, ms | 0.325 / 282.682 | 0.466 / 356.813 |

Timings are descriptive and include concurrent local suites. There is no speedup claim. The raw artifacts contain the grader digest, individual predictions, errors, Wilson intervals, bootstrap intervals and resource observations. See [the base and core runs](../verified-progress/README.md) for the pinned harness and commands.

## Three independent synthetic transfer panels

Each panel has 15 objectives, each with a direct product, functional equivalent, incompatible offering, related or excluded product and insufficient case. The writers froze each panel before its first candidate score. Each had access to the format but authored their own tasks. No human inter-rater validation was performed. Accuracy is the original Gym exact evidence grade. Macro F1 is the unweighted mean over match, nonmatch and unknown predictions. Erroneous abstention counts unknown predictions on determinate items. An unsupported match is a positive prediction on a negative or unknown item. Intervals resample whole subjects for F1 and use Wilson for binomial rates. Catalog items sharing a subject are correlated.

| Panel | Assembly | First candidate | Combined replay | F1 before → after | Incorrect abstention before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 30/75 | 27/75 | 29/75 | 0.336 → 0.383 | 35 → 46 of 60 |
| 2 | 30/75 | 16/75 | 21/75 | 0.333 → 0.230 | 30 → 54 of 60 |
| 3 | 27/75 | 17/75 | 17/75 | 0.299 → 0.155 | 30 → 58 of 60 |

The first candidates were respectively the initial role, functional predicate and requested capability revisions above. First scores are in transfer/candidate.json, transfer2/candidate.json and transfer3/final.json. All baseline.json files use the assembly. The intermediate second.json is the functional predicate replay of panel 1. The final.json files all refer to the requested capability revision. The combined application results are published.json. After first scoring, panels became exposed regressions. The combined replay therefore has no fresh held-out status.

Across 225 unique judgments the combined replay reduced unsupported matches from 43 to zero and retained 45/45 unknowns, but exact grading fell from 87 to 67. Of 90 positive examples it recovered just six direct listings and **zero of 45** functional equivalents. A misleading category often caused the old classifier to guess. The replacement often withholds both the correct and misleading categories when an objective is not directly stated. It cannot reliably infer that two differently worded activities are equivalent. The 90% semantic target fails. These controls argue against merely lowering the confidence floor. A richer independent source of meaning, tests of scope and explicit evidence validation remain necessary.

## Reproduction

Use clean checkouts at the listed application revisions and the Python environment in the verified-progress report. From the repository root fetch the published #54 revision `ffda589da8e6f9dc9c1a1e76b635940998506355` for training diagnostics. It is read by git object ID only. BASE and CANDIDATE below must be absolute paths to the assembly and combined application checkouts. The frozen evaluation script lives in transfer. Copy it beside the other panels in a fresh temporary directory for replays.

```bash
d=docs/intelligence/stage4/targeted
PYTHONPATH=backend python "$d/role_calibration.py" > /tmp/recomputed.json
cmp /tmp/recomputed.json "$d/calibration.json"
for panel in transfer transfer2 transfer3
do
  out=$(mktemp -d)
  cp "$d/transfer/evaluate.py" "$d/$panel/"{LOCK,cases.txt,baseline.json,published.json} "$out/"
  (cd "$out" && sha256sum -c LOCK &&
   python -IB evaluate.py "$BASE" "$BASE" > before.json &&
   python -IB evaluate.py "$BASE" "$CANDIDATE" > after.json &&
   cmp baseline.json before.json && cmp published.json after.json)
done
```

The evaluator separates application inputs from grading in local processes. It is not hardened against a malicious application with filesystem access. Scores apply to the indicated revisions only. Environment warnings about optional SOCKS support and deprecated FastAPI interfaces do not count as skips.

## Regression runs

The earlier offline check incorrectly treated an ordinary proposal as uncertainty. It also mistook an introductory preposition for a direct product role. Both original prompt inventory cases and the existing tutor browser flow pass after correction. Independent review found retractions, unsupported constraints, partial tags and misleading topic tags. These have dedicated controls.

The combined run passed 261 tests including browser workflows. A broader non-browser run passed 2,130 with 34 deselected. The two runs overlap. On the same 178 new probes covering membership, boundaries, branches and research, the assembly passed 39 and the combined candidate passed 178. The 139 initial failures include 18 missing-module errors. These are targeted regression checks, with no weighting as independent objectives. The attached runs.json gives commands, application SHAs, return codes, wall time and peak process RSS in KiB. RSS is a process statistic, not aggregate browser or container memory. No new paid or remote inference was used.
