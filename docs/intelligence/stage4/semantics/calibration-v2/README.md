# Offline membership calibration v2.1

This records the component revision at *107dfbeb23d1cf65cb33f023adfdab9ed896bb7c*. It includes the identity checks of *f031eefbd7428652ca4b270a02bd592fa3378230* and builds on *75390112ddde9ca982549b0446af6b74f536f20d*. The executable policy is **membership-v2.1**. Its separately installed assets still have revision **membership-v1-596d35055680d64f**.

**These are development measurements.** All three [v1 panels](../released-v1/PROTOCOL.md) were released before this work. The historical filename *blind.json* refers to a retired set. I inspected examples, failure patterns and aggregate scores when choosing the policy. Coefficients exclude the complete catalog under evaluation, including other objectives on the same inventory. That separation applies to fitting the numeric parameters. It cannot undo design choices made after inspecting the panels. The companion inventory never contributes rows to the fit. A fresh independent test is required to assess transfer.

## Changes and boundaries

The previous installed approach often abstained when the category appeared only through what a product did. It also treated some references as the item for sale and could let a typed label outweigh conflicting functional evidence. The replacement preserves the single directory lifecycle and the separate literal category and tag operations.

1. Check field integrity, explicit record type, conflicting assertions, unbound references, counterevidence and role. A requested object inside a phrase about an accessory, review or builder can have a different role from the thing offered. An independent direct offer can establish both roles. Explicit audience exclusions override a matching product name.
2. Keep verified catalog type separate from guessed type. An aligned category can corroborate a short description only when the description supports the full requested offering, the countermodel has low contradiction, and an independent category hypothesis is also supported. A bare typed label has its own two-frame check. Names and tags never become functional descriptions.
3. For substantive evidence use the observed description as the premise for category, offering and functional-use hypotheses. Reverse the offering and description once to measure directional asymmetry. Separately test the role of the offering and general relatedness with a three-way entailment model. The reverse score and general relatedness can help calibrate uncertainty. Neither is a standalone membership decision.
4. Apply a frozen, regularized, three-class softmax to bounded signals. Its vocabulary consists of six structural measurements and ten entailment outputs. No feature names a category, site, supplier, user, domain, benchmark or example. The local fit has 51 scalars including the intercepts. It learns no token weights and performs no runtime updates.
5. Abstain on unresolved scores of at least 0.45 unless the separately checked typed category is corroborated and the competing class is below 0.10. Otherwise an affirmative judgment needs a member score of at least 0.55. In the absence of a direct assertion, functional support or joint role and relationship support must clear the 0.015 floor. Missing audience evidence requires a separate eligibility check. The logits and softmax scores are internal decision signals. The API makes no calibrated probability-of-correctness claim.

The checks consume at most eight classifier pairs per unresolved description. There are six routine probes, with up to two condition-specific checks. Individual inputs are bounded to 160 model tokens. Descriptions exceeding the 480-character reverse-comparison limit are deferred to preserve all qualifiers and denials. Unavailable models cannot silently turn into lexical scores or remote provider calls. Deterministic typed checks remain available without the optional assets. Exact label and tag operations bypass this classifier.

## Development measurements

The comparison uses the unchanged semantic rows and [original scoring policy](../released-v1/PROTOCOL.md). Exact operations are excluded here. The predecessor is the installed run at *e708812abf6cf1393eac58b0d316d991ead17bce*. The candidate column uses one entire catalog left out per fit, and a single fixed fit for the companion. *Deployed* scores use all the permitted calibration rows and therefore include in-sample performance.

| Panel | Assessments | Catalogs | Objectives | Predecessor macro F1 | Candidate macro F1 | Deployed macro F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Retired | 390 | 21 | 26 | .7010 | .9458 | .9519 |
| Development | 96 | 8 | 8 | .9425 | .9542 | .9611 |
| Known companion | 72 | 1 | 3 | .6708 | 1.0000 | 1.0000 |

| Panel | Lowest objective F1 | Match precision | Definite coverage | Correct definite utility | Paraphrase recall | Correct abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Retired | .7222 | 134/139 | 314/325 | 303/325 | 55/64 | 62/65 |
| Development | .9000 | 33/33 | 71/75 | 71/75 | 15/16 | 18/21 |
| Known companion | 1.0000 | 15/15 | 63/63 | 63/63 | 7/7 | 9/9 |

The retired-panel catalog bootstrap interval for macro F1 was .916–.972. The Wilson interval for match precision was .919–.985. Five incorrect matches remain on this panel, including confusion between related industrial functions. Six positives were rejected, three positives were unresolved and eight negatives were unresolved. Three truly unresolved records were classified as different offerings. All 10 explicitly designated companion negatives were excluded. One companion inventory cannot support between-catalog uncertainty estimates. On the development panel the earlier 21/21 correct abstentions fell to 18/21 even as definite utility increased. A high observed score on this small collection of authored English examples cannot establish release readiness.

The 558 assessments span 427 distinct records, counted once per catalog and name. This includes 307 retired-panel, 96 development and 24 companion records. Reassessing a record under a different objective adds an assessment without adding a record.

The primary metric averages positive and negative F1 within each objective, then weights objectives equally. The [diagnostics](results/diagnostics.json) give per-objective scores, pooled confusion matrices, denominators, Wilson intervals and percentile intervals from 10,000 resamples of whole catalogs with seed 20261217. These intervals describe variability within the released inventories. They exclude model-selection uncertainty.

## Model and feature comparisons

The controlled ablations refit the same folds using the same data, decision checks and resources. Omitting the reverse feature reduced retired macro F1 to .9390 and paraphrase recall to .8281. Removing the bounded count of words and distinct content terms reduced them to .9274 and .7656. The latter sensitivity is a transfer risk on terser and more promotional descriptions. The count is capped at 12 and cannot supply a positive verdict on its own. Choosing the functional threshold traded off unsupported acceptances against overly aggressive rejection of genuine paraphrases. The threshold was selected during development and remains fixed for subsequent evaluation.

The [optional probe study](results/probe_diagnostics.json) compares one signal per model on the retired panel. AUC counts the fraction of positive–negative pairs correctly ordered and gives half credit for ties. There are 143 matches, 182 nonmatches and 65 unresolved cases. The hard comparison ranks 64 paraphrases against 86 neighboring nonmatches. CPU seconds span all 558 assessments including the other two panels. Embedding reuse produces 464 unique model inputs. Each cross-encoder uses 558.

| Probe | Match vs nonmatch AUC | Match vs unresolved AUC | Paraphrase vs neighbor AUC | CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| ModernBERT-large offering | .9227 | .8676 | .9451 | 66.8 |
| GTE reranker | .8096 | .7485 | .9119 | 20.8 |
| BGE-small cosine | .6819 | .6774 | .6539 | 7.7 |
| MPNet cosine | .7093 | .7250 | .8121 | 10.2 |
| BGE-M3 zero-shot offering | .9051 | .8609 | .9110 | 73.8 |
| DeBERTa-v3-base zero-shot offering | .9522 | .8976 | .9878 | 67.8 |

A [second comparison](results/additional_probe.json) adds one model score at a time to the same offline fitting procedure. Retired-panel macro F1 moved from .9458 to .9503 with GTE, .9458 with BGE-small, .9422 with MPNet, .9346 with BGE-M3 and .9544 with DeBERTa-v3-base. The two improvements came with lower companion F1 of .9762 and .9714 respectively. These fitted alternatives do not run in production. They use already measured signals and cannot establish end-to-end costs or generalization.

The larger DeBERTa discriminated most strongly on these rankings. Its pinned graph alone is 738,563,249 bytes, exceeding the existing two-model installation, and high ranking accuracy leaves abstention and source-role errors unresolved. The deployed configuration retains the two existing Apache-2.0 assets and adds no installation dependency. The [study manifest](../model-study/manifest.json) records all optional comparison models, licenses, revisions and digests. None of these five alternatives runs during normal membership assessment.

## Resources and reproduction

The local run used CPython 3.12.14 on Linux x86-64 with NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. The CPU provider ran one inference thread, no generation and no cloud inference. The two classifier assets and tokenizers occupy 497,692,779 bytes. The worker verifies exact sizes and SHA-256 digests using [offline_nli.py](../../../../../backend/app/agent/offline_nli.py). Each component batch has at most 64 records, 512 pairs and 180 seconds. The application enforces its own job budget. A catalog with many distinct unresolved descriptions can exhaust it and must then remain partial.

Across 558 assessments in 11 fresh job-local batches, 149 needed no model and 409 used the local classifiers. This consumed 2,511 pair evaluations and 66,941 input tokens, with zero unavailable assets, cache hits or generated tokens. There was no inference bill. Total wall time was 289.079 seconds and process CPU time was 230.608 seconds. Peak resident memory for the extraction process was 881.4 MiB. End-to-end signal extraction took a median of 521.3 ms per assessment with nearest-rank p95 of 1,104.3 ms. For the 409 assessments using a model those figures were 614.7 ms and 1,138.8 ms. One cold-start assessment took 13.88 seconds. These [per-record timings](results/timings.jsonl) include checks and local inference on a shared worker. They exclude browser operation, document traversal, fitting and grading. The [batch log](results/resources.json) records actual resources independently from the optional comparison process, whose RSS is a cumulative high-water mark.

A complete replay of v2.1 reproduced the earlier v2 signal file byte for byte on this panel, including the 153 fixed outcomes. Four fixed outcomes involved an explicit audience check by a model. Re-estimating from the released signals recovered all 51 deployed values exactly after rounding. Two separate model runs also agreed on all 3,348 single-probe scores. The eligibility and co-offer guards added in v2.1 are covered by separate tests because the retired panel alone did not expose those cases.

From the repository root use an isolated Python 3.12 environment. The installer is an explicit operator step. It can use a local mirror with the --source option. The remaining commands need no network.

~~~sh
python3.12 -m venv /tmp/adbot-membership
. /tmp/adbot-membership/bin/activate
python -m pip install -r backend/requirements.txt -r backend/requirements-semantic.txt
python backend/install_semantics.py
export ADBOT_AI_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
base=docs/intelligence/stage4/semantics/calibration-v2
(cd "$base" && sha256sum --check SHA256SUMS)
run=$(mktemp -d)
python -I "$base/extract.py" --out "$run"
python -I "$base/calibrate.py" --signals "$run/signals.jsonl" --out "$run"
cmp "$base/results/predictions.jsonl" "$run/predictions.jsonl"
cmp "$base/results/diagnostics.json" "$run/diagnostics.json"
~~~

For score-only replay omit installation of the classifier files and use the recorded signals. Each script checks the hashes of the relevant released inputs. The optional --data argument can point to a copy of the retired directory. No candidate sees labels, strata or grading code in its input. The development commands share a process with the calibration data. Independent acceptance evaluations require separate isolation.

~~~sh
check=$(mktemp -d)
python -I "$base/calibrate.py" --out "$check"
python -I "$base/probes.py" --out "$check"
cmp "$base/results/probe_diagnostics.json" "$check/probe_diagnostics.json"
cmp "$base/results/additional_probe.json" "$check/additional_probe.json"
~~~

To regenerate optional probe scores, place the six models from the study manifest in a separate trusted study directory. For each of modernlarge, gte, bge, mp, bgem and debv2, store each file under its repository name followed by the file basename. The [model study](../model-study/) uses this layout. Every consumed asset is size-checked and verified against its SHA-256 before scoring. Probe extraction has no download code.

~~~sh
study_assets=/path/to/staged-study-models
study_run=$(mktemp -d)
python -I "$base/probes.py" --assets "$study_assets" --out "$study_run"
cmp "$base/results/probe_diagnostics.json" "$study_run/probe_diagnostics.json"
~~~

The fitting script estimates scaling and class weights inside each training fold. It standardizes inputs with a minimum standard deviation of .12, applies square-root class weighting, runs 220 full-batch gradient steps with L2 penalty .025 on slopes, then absorbs scaling into the intercepts and slopes. The final fit includes 353 qualifying rows from 29 catalogs. The other semantic records either have a fixed outcome or belong to the companion. The production worker never loads this data or runs the estimator. Hardware and library changes can alter floating-point results. The reproducer rejects a maximum coefficient difference greater than 1e-8.

The focused application check used the optional installation, the default isolated SQLite test database and no Redis service. It passed 267 tests. The 13 browser tests omitted from this command require separate integration evidence.

~~~sh
python -m pip install -r backend/requirements-dev.txt
(
  cd backend
  python -m pytest -q -m "not browser" tests/test_membership_calibration.py \
    tests/test_identity_evidence.py tests/test_offline_membership.py \
    tests/test_unseen_category_transfer.py tests/test_directory_strategy.py \
    tests/test_category_enumeration.py tests/test_structured_categories.py --tb=short
)
~~~
