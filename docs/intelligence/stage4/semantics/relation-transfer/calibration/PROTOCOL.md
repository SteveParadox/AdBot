# Selective prediction on saved offline receipts

Freeze this plan and executable before computing the selective results. This follow-up uses **public development data**. The unfiltered role and objective aggregates were known when the study was proposed. Their diagnostic results do not enter the choice of thresholds. Run the identical procedure on augmented and joint receipts as they become available. No fitting of model weights, inference requests, production changes or new acceptance tests occur here.

## Decision rule

Use the epoch chosen by the parent protocol, retaining the parent softmax, tie order and missing-score handling. For each arm, separately choose minimum winning probabilities for match and nonmatch. A decision below its threshold becomes unknown. Unknown stays unknown. No inversion, relabeling, keyword or catalog-specific override is allowed. Softmax is a ranking statistic, not a guarantee that a prediction is correct.

Use only the 567 validation judgments. Consider thresholds 0.00, 0.05, …, 1.00 and an explicit never-assert option. Score each sign separately. Reward a correct assertion by 1, charge 9 for an unsupported match and 3 for an unsupported nonmatch. A definite answer to an unknown case counts as unsupported. Abstention scores zero in this selection rule. This exploratory loss favors avoiding ungrounded inclusions over recall. It leaves the original acceptance targets and all reported metrics unchanged.

Average scores per catalog, giving each catalog equal weight. Select the threshold maximizing the smallest such average after removing any one catalog. Break ties by higher full mean, then fewer errors, more correct assertions and finally higher threshold. This limits the influence of one beneficial catalog. Include an additional validation replay in which each catalog is scored using thresholds chosen on all the other catalogs. It checks threshold sensitivity only. The underlying epoch was already selected on all validation catalogs.

## Evaluation

Keep every case, including all abstentions. Compare the selected checkpoint's unfiltered decisions with this fixed policy on the 390 released long and 232 control judgments. Keep the original per-objective balanced F1, catalog bootstrap, precision, known-case coverage and utility, three-way confusion matrices, accuracy, paraphrase and unknown recalls, negative controls and interval calculations. Report unsupported assertions separately by sign and count correct assertions withheld. The released panels were seen in earlier studies and cannot establish generalization. Do not modify the policy after observing these results. A reduction in errors without adequate coverage cannot establish readiness.
