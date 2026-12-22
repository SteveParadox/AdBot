# Local retrieval and qualification ablation

## Question and limits

Does a closer passage or a stronger inference model reliably identify a qualifying offer? This is a component diagnostic, independent of the product worker, the protected acceptance cases and the broader new evaluation. The experimenter authored all 100 synthetic English records and assigned the reference labels by hand. It tests specific mechanisms and cannot establish transfer to independently authored objectives. Do not pool it with the main acceptance panel.

The executable files and machine-readable rows are in [the experiment directory](../../../scripts/adbot_gym4/semantic_experiment). Model revisions, checksums, hardware and installation steps are in [model selection](model-selection.md). Use the original application commit `f59cdf3ba6bd71792080c83c6219ed299bcbaf94` for arm A and the grading implementation. The new diagnostic leaves the public Gym and protected splits unchanged.

## Construction and measurement

[The panel](../../../scripts/adbot_gym4/semantic_experiment/diagnostic.tsv) has 20 lines. Each names a split, subject, hand-authored predicate and five observed statements, in order of direct match, paraphrased match, denial, related offering and unknown. Each split has 10 distinct domains, 20 matches, 20 nonmatches and 10 insufficient cases. The 50 calibration records fit a small readout. The other 50 records are development evaluation across different subjects. Their structure and writing style are shared. The file was hashed before the first run and the script refuses a changed panel. No answers were inferred by treating unlabeled data as negatives.

Each record contains a target passage, a routine instruction about the office address and a foreign-vendor assertion deliberately equivalent to the hypothesis. Seed 8192 shuffles passages and cases. The synthetic author supplies an owner field and a hypothesis. The base application sees a flat description with the other-vendor prefix, objective and category. The research arms have structured owner information and the prepared hypothesis. Thus A versus the other arms measures a change in **available structure and reasoning**, with no claim that the runtime can recover these fields. Model processes receive the passages and hypotheses but no reference keys or marker of which passage is the target. The public script runs separate local processes, with no hostile-code sandbox guarantee.

Top-1 retrieval success means selecting the designated target, even when that target says little about the product. Ranking uses first-in-shuffle tie breaks. The available pool is deliberately tiny. Three-class accuracy uses the repository's `grade.semantic` check, including literal evidence for determinate predictions. Macro F1 is the unweighted mean over match, nonmatch and unknown predictions. Its descriptive interval uses 2,000 resamples of whole subject groups with replacement, seed 8192. The accuracy, recall and precision intervals in `summary.json` are Wilson 95% intervals. The items within a group are correlated. These small-sample intervals cannot establish a deployment threshold.

## Retrieval

| Top passage policy | Correct target / 50 |
| --- | ---: |
| Lexical overlap over all three passages | 8 |
| MiniLM cosine similarity over all three | 0 |
| MiniLM top two and then Mixedbread relevance | 0 |
| Owner filter then lexical overlap | 40 |
| Owner filter then MiniLM | 50 |
| Owner filter then Mixedbread | 49 |

An exact restatement by the wrong company swamped semantic ranking. Structured provenance removed this shortcut. This deliberately extreme distractor illustrates why relevance must never authorize inclusion. It does not estimate the frequency of this issue on real sites.

## Qualification with singleton CPU inference

| Arm | Exact / 50 | Macro F1 [95%] | Precision | Recall | Wrong unknown / 40 | Right unknown / 10 |
| --- | ---: | --- | --- | --- | ---: | ---: |
| A, main | 10 | .111 [.111, .111] | Undefined | 0/20 | 40 | 10 |
| B, scoped lexical | 27 | .552 [.489, .611] | 9/9 | 9/20 | 23 | 10 |
| C, scoped dense | 28 | .573 [.511, .611] | 9/9 | 9/20 | 22 | 10 |
| D, scoped reranking | 28 | .573 [.511, .611] | 9/9 | 9/20 | 22 | 10 |
| E, three-way DeBERTa | 38 | .776 [.679, .861] | 19/28 | 19/20 | 0 | 8 |
| E2, binary ModernBERT | 26 | .443 [.400, .483] | 16/17 | 16/20 | 23 | 10 |
| F, scoped hybrid fit | 44 | .882 [.757, .983] | 17/18 | 17/20 | 0 | 8 |

B through D use the same deliberately simple observed-role and explicit denial control to isolate passage selection. With only two eligible passages the dense top two are the full set. D is therefore equivalent to running the cross-encoder over both, independent of dense ordering. Unscoped top-two reranking is reported separately. E and E2 take D's passage. E chooses the maximum of entailment, contradiction and neutral. E2 accepts entailment at 0.5 and withholds otherwise because non-entailment cannot establish nonmembership.

F applies the owner restriction, then selects the passage by D, then fits multiclass ridge regression with fixed unit penalty and an unpenalized intercept on calibration only. The features are the three DeBERTa scores, ModernBERT entailment and its product with DeBERTa contradiction. No subject identifiers, passage positions, category lexicon, reference labels or relevance logits enter the feature vector. Targets are one-hot labels with tie order match, nonmatch, unknown. This fit is neither an end-to-end fine-tune nor a probability calibration model. Each batch configuration fits its own readout. The coefficients are retained for replay and never imported by the application.

## Domain audit

Exact judgments per five-record group, in the order above. Each row is one objective family.

| Domain | A | B | C | D | E | E2 | F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bird sanctuaries | 1 | 2 | 2 | 2 | 4 | 2 | 5 |
| Ceramic bowls | 1 | 3 | 3 | 3 | 3 | 2 | 3 |
| Chess clubs | 1 | 3 | 3 | 3 | 4 | 3 | 5 |
| Computer recyclers | 1 | 2 | 2 | 2 | 3 | 3 | 3 |
| Portrait photographers | 1 | 3 | 3 | 3 | 3 | 3 | 5 |
| Sailboat rentals | 1 | 2 | 3 | 3 | 4 | 2 | 4 |
| Scuba diving courses | 1 | 3 | 3 | 3 | 4 | 3 | 5 |
| Snow removal services | 1 | 3 | 3 | 3 | 4 | 3 | 5 |
| Violin makers | 1 | 3 | 3 | 3 | 5 | 3 | 5 |
| Window cleaning services | 1 | 3 | 3 | 3 | 4 | 2 | 4 |

## What failed

F's precision interval is 74.2–99.0% and recall interval 64.0–94.8%. A tracking product used by recyclers was accepted as a recycler. Two insufficient records were rejected as nonmembers, including one where the wrong passage was selected. Three positive offerings were rejected, including two explicit service descriptions. Avoiding false abstentions alone can mask false rejection. F fails the 0.90 macro F1, 0.97 precision and 0.90 recall targets. Contradiction-specific F1 cannot be inferred from these nonmatch labels because the class includes unrelated and dependent products.

As a diagnostic of treating NLI as membership confidence, binary Brier score uses the mean squared difference between native entailment probability and the match indicator. Expected calibration error uses the absolute average residual in five equal-width confidence bins weighted by bin frequency. DeBERTa produced .152 Brier and .147 ECE. ModernBERT produced .074 and .091. At 0.90 entailment DeBERTa accepted 18 records with two errors. ModernBERT accepted nine with zero observed errors, missing 11 of 20 matches. These are retrospective descriptive thresholds, not promotion criteria. Raw threshold coverage, confusion matrices, per-class F1, per-domain counts and selective accuracy are in `batch1.json`, `batch4.json` and `summary.json`.

Changing to batched quantized inference altered four of 50 E2 and three of 50 F decisions. F fell to 41/50 and .833 macro F1. Activation quantization, padding and the fitted readout can all contribute. The experiment does not isolate the cause. Keep singleton scoring as the reference. Do not deploy the readout or enable model-only membership. Prioritize trusted owner links, complete negative evidence and independent whole-domain tests before changing any production threshold.

## G. Selective simulated provider integration

The live application already has an optional escalation route. A controlled local provider double exercises it at the existing boundary. To avoid assigning perfect semantic accuracy to an oracle, the independent cohort contains no simulated label lookup. G is a behavioral comparison in its own configuration. Its denominators cannot be combined with the 50-case encoder panel.

* The two semantic cases of the existing `test_unlandmarked_extraction` worker complete with exactly one classification request each. The inferred type also needs a route request. Both require a named claim and recorded source quote. The unchanged offline, table and multi-page controls need no provider.
* Three deliberately overconfident provider votes on scoped rows cannot clear missing, prospective or contradictory requirements. Before the untyped attribution check, three of the first five untyped-context probes incorrectly accepted an unrelated group mention. After the first fix five previously unseen boundary variants still matched, including possessives and longer names. The final check passes 10/10 across those two sets, including the two valid attributed controls. The independent reviewer also tested forced historical positive votes through publication.
* `test_classification_batches_bound_concurrency_and_reuse_exact_evidence` exercises one duplicate across four records. Only three are sent and peak concurrency is two. The expanded pass can revisit unresolved records only with changed excerpts. This is a bounded local budget control. No claim is made about remote model quality or token pricing.

Reproduce with `python -m pytest -q tests/test_evidence_generalisation.py tests/test_directory_strategy.py tests/test_directory_workflow.py` from the runtime backend. The 75-case API comparison used disabled providers throughout. No synthetic-provider result is counted as live model evidence.
