# Catalog membership v4.1 follow-up

**The development gate remains blocked.** The scoped correction fixed four classifications across the seven public panels and introduced no new errors relative to v4. It restored the prior first-blind result. On retired Newdev it still misses the unrounded macro F1, utility and paraphrase requirements. Keep PR #40 open.

| Measured objective-balanced F1 | v3 | v4 | v4.1 | v4.1 held catalog | v4.1 held panel |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial development | .9491 | .9491 | .9491 | .9422 | .9365 |
| Retired first blind | .9479 | .9465 | .9479 | .9422 | .9412 |
| Retired first reserve | .9335 | .9335 | .9335 | .9156 | .9217 |
| Retired Newdev | .7574 | .8918 | .8950 | .8950 | .8950 |
| Companion controls | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Multi-sentence challenge | .9219 | .9219 | .9219 | .9219 | .9219 |
| Additional constraint stress | .7093 | .8003 | .8003 | .8003 | .8003 |
| All 1,393 semantic assessments | .8621 | .9090 | .9101 | .9054 | .9059 |

The [diagnostics](results/diagnostics.json) identify every signal change. Nine semantic rows contained the temporal markers. Six signal records changed. One first-blind and two Newdev deferrals became correct negative decisions. A historical announcement became a correct deferral on a different objective. No scored metric in the correction plan decreased under any evaluated split. The paired macro F1 change over v4 was .00115 with a 95% whole-inventory bootstrap interval of 0–.00269. The subset is small, the comparison is retrospective, and the interval includes zero. Literal metadata remained correct on all 64 labels and 65 tag checks. Companion controls remained 72/72.

### Blockers on the retired Newdev panel

* F1 reached .8950117, 95% catalog interval .8640–.9258. The weakest objective scored .6042. A rounded display value cannot pass the .90 threshold.
* Only 293 of 337 decidable rows received a correct definite result. At least 304 are needed. Of 44 paraphrases, 33 were accepted and at least 36 are needed. Eight missed paraphrases had a stronger different-offering estimate, two failed the joint support floor, and one remained below threshold. The no-shared-content-word subset improved from 18/29 on v3 to 23/29. The earlier reference at `e0d4ba46899748af7e03f64b48e8b8b82b8e7f95` recognized six of the eleven current misses, but had only 105/124 match precision.
* Match precision was 106/111, Wilson 95% interval .8989–.9806. The five unsupported positives are four distinct nonmatches and one unresolved item. Coverage was 307/337 and proper deferral 44/54. Thirty decidable cases were deferred. None of 32 mandatory negatives were admitted. Two were deferred.
* Semantic accuracy was 337/391 across 32 objectives and 18 inventories. Both decisions were correct for 15/18 records qualifying for multiple objectives, up from 10/18 on v3. The full error set remains in the [graded output](results/newdev-score.json). There is no claim of general active-agent competence.
* On 278 records reaching the score estimator in all three revisions, binary Brier error for the positive class fell from .05867 on v3 to .05721 on v4.1. The paired 95% interval on the difference was −.00829 to .00429. This does not establish improved calibration.

### Comparison to the v3 starting point

Across all 82 inventories and 122 semantic objectives, v4.1 corrected 59 previous errors and lost four previously correct decisions, all becoming deferrals. The unsupported-positive count fell from 30 to 15 and no new unsupported positive appeared. The paired increase was .0480, 95% interval .0252–.0736. All 985 initial development, first blind, first reserve, companion and challenge decisions, including literal ones, were unchanged. Retired Newdev had 48 corrections and three losses, paired macro change .1376, 95% interval .0795–.2014. Additional constraint stress had eleven corrections and one loss. The four new deferrals involved a locative constraint, a neighboring service and two inquiries about separate details. They remain visible in the [per-case predictions](results/predictions.jsonl) and earlier [v3 comparison](../results/predictions.jsonl).

The aggregate performance includes the original calibration population. Independent transfer, real-site operation, broader natural-language coverage and calibrated confidence are unverified. More reliable evidence of the task’s intended function and the scope of ancillary details is needed. Blanket changes to the decision threshold would leave the higher competing nonmatch estimates in place.

## Design and validation

The [mixed-availability plan](PLAN.md) at `8f6407e1e0b42fafeadcde1ecbad806b16bf5d43` was written after seven v4 regressions were known. This is a post hoc corrective experiment on public development inputs. The [original promotion requirements](../PROTOCOL.md) remain in force.

The runtime separates a proposal, a historical launch and an active offer. A proposal by itself provides insufficient evidence. If a separate current activity is evident, the full text may support rejection of a different offering. The proposal cannot supply affirmative evidence. A second reference inside a dependent phrase or an inquiry does not establish a new offer. The present-tense test recognizes a bounded set of English structures. It does not establish arbitrary temporal entailment.

Three tests first reproduced the blanket deferral. A first revision then failed three additional checks with a deliberately overconfident substitute classifier. It had treated a second reference or an alternate description as confirmation of the plan. Requiring an independent direct declaration before releasing a proposal from the additional restriction addressed those examples. The new regression tests cover both failure modes and the preservation of explicit active offers.

The fresh replay uses `membership-v4.1` and `paired-v13`, from `0c62150d5c6670c9fd919e4d2a59ce7dc5f21c98`. The predecessor was `c7c2d186632763d93571f9e8a131684a08b02331`. All 1,522 observed inputs went through the installed runtime. [The comparison](check.py) checks module hashes against that replay, checks signal changes for temporal scope, reruns the original grouped scoring and sends projected votes to the retired [independent Newdev grader](results/newdev-score.json). The original baseline, policy, acceptance thresholds, estimators and entire-inventory splits remain as in the [v4 study](../README.md). These are retrospective classifier measurements. Prior access to these panels, shared language and a development process with access to evaluation files preclude independent acceptance claims.

### An additional comparison of inference frames

The [paired frame plan](PAIR_PLAN.md) was committed at `9121bbc094fcc041861eb4cad9a58f72065f7a32`. The [comparison program](paired.py) retains the current decision guards and estimator settings. Only the listed NLI questions change. The reference refit trains on four development panels, while the runtime continues to use the previously fitted v3 coefficients. All conditional features, direct calls and other exclusions remain in place across the alternatives.

The earlier v2.3 assessment at `c3dc45c08acd833f5568681fe735481502ea0978` used the exact same complete observed descriptions, normalized subjects and two installed models for its example and relatedness probes. Where it generated eligible vectors, its [prior measurements](../../calibration-v3/results/baseline/signals.jsonl) supply the clipped log odds. The source program and outputs are pinned in the earlier [receipt](../../calibration-v3/results/baseline/resources.json). Missing pairs are computed directly, keyed by model revision, full premise and full claim. Example uses the primary classifier and relatedness uses all three scores from the smaller countermodel. Each trial uses at most six core and two optional pairs. The frames are evaluated as alternatives. The study never requests all alternate probes in one production assessment.

The control refit must reproduce the hash of all original four-panel predictions, including both kinds of excluded folds. Results and gate failures are recorded in [paired diagnostics](results/paired-diagnostics.json). Each [vote list](results/paired-predictions.jsonl) is in the key order of the `scores` object. The additional [pair receipts](results/additional-pairs.jsonl) are exploratory costs.

### Interpretation of internal scores

The [score analysis](reliability.py) uses the same no-shared-content-token rule as the retired Newdev verifier. Binary Brier error measures the squared difference between the estimated probability mass on match and the indicator of a reference match. Lower is better. The estimator consumes observations from two NLI models plus structural signals. Its positive score is distinct from confidence that a final verdict is correct. The policy can overrule the highest estimated class. Eligibility for this estimator changes between revisions, so the matched comparison uses the intersection of all three sets of eligible records. Its interval resamples whole catalogs 10,000 times with seed 20261217. Per-bin observed proportions, route counts and the distribution of missed paraphrases are in [reliability.json](results/reliability.json). A decision route describes where a verdict was taken. It does not prove a unique cause.

## Results of the frame comparison

The eight variants used the same 996 estimator-eligible records. The previous study supplied paired observations for 643 records and we scored 353 more. That consumed 706 new local pairs, 23,580 input tokens and 58.973 CPU seconds. The four-panel control agreed with the original refit on all 1,393 semantic decisions under each of the three split policies. The table reports Newdev and reserve results when each panel was excluded in its entirety. Companion controls were never used for fitting.

| Variation | Newdev F1 | Precision | Utility | Paraphrase recall | Reserve F1 | Companion errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Four-panel refit | .8964 | .9550 | .8724 | .7500 | .9155 | 1 |
| Omit focus | .8947 | .9464 | .8783 | .7727 | .9056 | 3 |
| Omit reverse | .8908 | .9464 | .8635 | .7727 | .9006 | 2 |
| Example replaces focus | .8986 | .9550 | .8813 | .7727 | .8990 | 2 |
| Relatedness replaces focus | .8920 | .9459 | .8783 | .7727 | .9099 | 1 |
| Example replaces reverse | .8952 | .9554 | .8665 | .7955 | .8995 | 1 |
| Relatedness replaces reverse | .8848 | .9369 | .8635 | .7500 | .8969 | 2 |
| Replace both | .8946 | .9469 | .8783 | .8182 | .8763 | 0 |

Every alternative failed a required transfer criterion. Replacing both frames restored 36/44 paraphrases on Newdev but reduced reserve F1 and degraded the multi-sentence challenge to .9052. No variant reached .90 utility on Newdev. In-sample Newdev F1 above .90 on every variant would have concealed the decline when excluding the entire panel. None of these probes or refits was promoted into application code.

## Runtime costs

The [receipts](results/resources.json) and [per-assessment measurements](results/timings.jsonl) cover one full application replay with 1,522 rows, the two installed classifiers and no generative calls. Of these, 492 rows used no pairs and 722, 153 and 155 used six, seven and eight requests respectively. This required 6,625 evaluated pairs, 18 cache hits and 189,968 classifier input tokens. No call was unavailable. Compared with v4, the net cost was 18 additional evaluated pairs and 559 additional input tokens.

Batch process time totaled 362.980 CPU seconds and elapsed time totaled 608.279 seconds. Per-assessment median and p95 CPU times were 278.6 and 512.7 ms. Median and p95 elapsed times were 428.7 and 891.8 ms. Peak process RSS was 917,232 KiB. Other local work shared CPU capacity and changed elapsed times. Recorded costs exclude the separate exploratory probe comparison, coefficient fitting, grading, tests and any browser activity.

## Reproduction

Use a local checkout containing the source revisions above and the same Linux x86-64 Python 3.12.14 environment and [verified installation](../../calibration-v2/README.md) described in the [v4 study](../README.md). The retired Newdev data must be available locally, either at the path below or at another path supplied to the launcher. The launcher checks its release digest and the archived results. CPU 4 was the single logical CPU selected for this run. Change the affinity slot as needed.

~~~bash
unset ADBOT_GROQ_API_KEY
base=docs/intelligence/stage4/semantics/calibration-v4/temporal
newdev=docs/intelligence/stage4/semantics/released-newdev
taskset -c 4 bash "$base/reproduce.sh" verify "$newdev"
taskset -c 4 bash "$base/reproduce.sh" replay "$newdev"
~~~

The [launcher](reproduce.sh) uses the recorded scores for `verify`. The `replay` command executes the full installed runtime and missing exploratory pairs afresh. It relies on the two hash-checked v2.3 inputs already archived for the reused observations. Each mode checks the resulting decisions. New timings can differ. The primary, fallback and embedding service providers are all disabled. Local classifiers remain explicitly installed. There is no generation or external model use.

Use the same backend test command as in the [v4 report](../README.md#reproduction) at the specified temporal revision. The command excludes browser tests. No browser, security, service-integration or overall release acceptance follows from these focused checks.

At the frozen revision the focused suite passed 518 tests with three dependency warnings and 65 browser tests deselected. Ruff passed for the changed application modules, new tests and study scripts.
