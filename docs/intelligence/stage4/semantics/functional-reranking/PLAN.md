# Functional reranking study

The application reference is `14601773544e1928790d0a20b9065a041706f090`. The seven released panels and the earlier v4 results are known. This plan is frozen before running the new entailment questions or comparing the arms. The baseline application replay has started. This is an exploratory transfer study with no access to an unreleased set and no authority to change acceptance criteria.

## Question

Can evidence that an offering performs the requested work recover functional paraphrases without admitting dependent products or incidental references? Test three claims using only the existing installed classifiers, always with the entire observed description as the premise. The placeholder is the application's existing `_kind` projection of the complete requested subject. The surrounding checks on scope, identity, eligibility and counterevidence stay in force.

| Key | Claim | Existing model |
| --- | --- | --- |
| F | This does the same job as {kind}. | ModernBERT primary |
| I | A customer could use this instead of {kind}. | DeBERTa countermodel |
| E | Users need to obtain {kind} separately. | DeBERTa countermodel |

Test F, I, E, FI, FE and IE. Use clipped log odds as in v3. Retain entailment and contradiction for three-way probes. For each paired arm also test a prespecified interaction model. For FI include the weaker entailment as joint support. For FE and IE include the weaker of positive support and evidence against needing the target separately, plus the weaker of dependency support and a favorable role or suffix score. This latter feature captures an apparent role match limited to a dependency. No branch receives the name of a catalog, category, entity, stratum, source or token as a feature. There is no automatic threshold search.

## Strategies and budget

1. Retain the v3 coefficient policy used by the reference and evaluate its historical three-panel grouped refits. Also train the ordinary classifier on all four development panels for a separate matching control.
2. **Replacement.** For one additional claim replace the focus probe. For a pair replace focus and reverse. Fit the same constrained softmax as the four-panel control. Keep the full role and function floor, suffix evidence, separate scope and clause checks. These alternatives use six routine pairs and up to two optional checks.
3. **Residual reranking.** Retain the six existing signals. Permit the supplemental claims only when the current review has no outstanding scope, separate clause or aligned category check, and uses exactly six base pairs. Fit a regularized three-class correction on the additional features using the pre-existing logits as an offset. Standardize within the eligible portion of the training fold. Use the v3 class weighting, regularization and 220 iterations, with no additional intercept. The original calibrated policy supplies the offset, refitted on its own training inputs within the outer split. Records without spare capacity use the original policy unchanged. This tests added functionality signals within the current limits, at the cost of less reach.

The maximum is eight pairs for every individual strategy. Exploratory batches may collect all alternatives separately. Charge that work explicitly and never label the combined study cost as application runtime. Classifier inputs have a 160-token maximum. No clipping of evidence, generation, network use or provider fallback. Use one CPU thread at niceness 14 with explicitly installed semantics and all service providers disabled.

## Evaluation and stopping rule

Use the [unchanged inputs and thresholds](../calibration-v4/PROTOCOL.md) and the [original metric definitions](../released-v1/PROTOCOL.md). The four fitting panels are initial development, retired first blind, retired first reserve and retired Newdev. Compare full refits, refits excluding the entire evaluated panel and refits excluding the entire evaluated catalog. No repeated record or shared inventory may cross the boundary. Companion, multi-sentence and added constraint stress diagnostics remain outside fitting. Inferred and direct decisions, counterexamples and abstentions stay in the denominators. Literal checks use their original fields. Report all false positives and missed paraphrases by stratum and preserve every vote. Report uncertainty on proportions and paired changes by whole-catalog bootstrap.

Require all original metrics on each fitting panel under all three split policies, 72/72 companion controls, no decrease on challenge F1 or precision and no decrease on additional stress F1 or precision. Require no new unsupported match in accessory, integration, builder, builder input, mention, comparison or reference, tutorial or recruitment strata and no increase in unsupported matches on any panel, relative to the corresponding reference split. Require strictly more correctly recognized paraphrases in total with panels held out. Reject any alternative with an unavailable probe or a budget breach. No relaxed thresholds after observing scores.

If no candidate satisfies these conditions, archive the failures and leave the application unchanged. If a candidate clears them, prefer the best worst-panel F1 with panels held out, then the fewest extra pairs. Reproduce it via the runtime before requesting separate independent validation. Evidence from these development inventories alone cannot justify a PR merge.
