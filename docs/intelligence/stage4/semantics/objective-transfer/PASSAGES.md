# Localizing a capability within a complete listing

The eight-pair full-text diagnostics above did not meet the locked criterion. Balanced F1 ranged from .586 to .689 on previously released material, with the hybrid request-and-topic estimator recognizing 19/50 paraphrases. The strongest full-text scores separated determinate cases with AUC .835, while the actual earlier implementation asserted 19 false matches and correctly recognized 6/50 paraphrases.

## Follow-up, fixed before observing any new model responses

On the same retired material, ask whether the position and polarity of individual statements supply additional signal. Segment into at most four spans along sentence boundaries. Keep the entire tail together, including exclusions. Compare these options independently with the frozen full-text evidence.

1. Use a relevance score per passage to direct the two additional membership and denial readings. Separate high relevance to a topic from actual membership.
2. Use a local entailment estimate per passage to direct the additional readings, including the minimum and maximum denial signals.
3. Evaluate both on full text plus the ranked passage. Compare each diagnostic to its alternative omitting passage localization. For each option also include a no-extra-model lexical choice of passage. Do not truncate or add product knowledge.
4. Keep the original six signals as a comparator. Measure a production-sized alternative using four full-document observations plus at most four short-document observations. Do not pool multiple diagnostic arms as if they fit in one budget. Compare fixed measurement, restricted baseline and grouped generalization.

Use the previous grouped multinomial fit, same 13 validation folds for all methods. Scores do not grant permission to bypass any protective check. Do not propose the new passage method for runtime integration unless it reduces unsupported positives and increases balanced F1 over the prespecified comparable full-text refit. Measure optional signals and resource use separately. A successful development study still requires independent transfer.
