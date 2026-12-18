# Do local models understand compound requests in long descriptions?

The independently prepared long-listing trial has been graded once and retired. All measurements here are **development only**. Read the [retired protocol](../released-longcatalog/PROTOCOL.md) and the [frozen observations](../released-longcatalog/RESULTS.md). Record the effect of interpretive rules separately from the information available in the local classifiers.

## Inputs and decision boundary

The 390 semantic judgments cover 195 listings. Each listing has two different requests. Lock both judgments and the entire surrounding catalog together during any validation. The 120 metadata comparisons are outside the estimator. Block site evidence, names, category or catalog identifiers, words, annotations, relationships between records, category-specific rules, generator outputs, instruction following, hidden evaluations and external data from the model fit. Use the original subject, objective and text, fixed offline models and numeric response features alone. Full text must fit. No partial evidence, truncated embeddings or inference on the label key.

First, measure the six original probes on each complete listing before gating. Collect independent relevance scores for a direct subject request and the original user objective, staying at eight pairs per assessment. This is a measurement intervention. Bypassing vetoes is **never** a runtime choice. Preserve truth separately and rejoin observations on opaque identifiers only after the measurement. Report resource failures.

## Comparisons

* Reconstruct the actual application result from the frozen trial. Use the original accuracy, precision, paraphrase recognition, deferral and objective-balanced F1 metrics.
* On the full texts compare the frozen coefficient scores to a grouped refit using the same six probes. Compare the role of document relevance by adding either subject or objective, then both. Include a cheap lexical baseline. Fit using the earlier regularized multinomial estimator leaving one whole catalog out. No adaptive cutoff tuning. Measure separability on determinate cases independently of unknown handling. These scores are diagnostics before permission to act.
* Evaluate a second localized-reading study if these approaches leave a substantial deficit. Preserve the unchanged trial and unsuccessful experiments. No candidate may use a wider scope, extra provider, more than eight model pairs per judgment or a weakened refusal to accept contradictions.
* Required before release are new independent transfer and the original regression gates. No public diagnostic alone suffices.
