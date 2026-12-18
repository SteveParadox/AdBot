# Blind cross-category diagnostic

Freeze the implementation and prediction settings before opening the panel. Run once on all 72 judgments. Use only the objective and catalog card (name, label, description) as classifier input. The subject may be used as the literal parse of the objective. Use the opaque ID to join predictions after inference. Reserve domain, truth and kind for evaluation. Evaluate each request independently. Do not pass the paired request, labels, row positions or panel composition to the classifier.

## Gold judgments

Read each card as a current catalog entry. Count a current first-party offering even if it is secondary or described through an equivalent function. Exclude an offering if there is meaningful contrary evidence or the described business or event clearly offers something else. Assign unknown when evidence is insufficient or unresolved claims conflict. Do not infer availability from a broad label. The kind field describes a feature of the example for review only.

## Scoring

Require exactly one prediction per ID, chosen from match, nonmatch and unknown. Verify IDs and reject duplicates. Report missing rows or invalid values as run errors before interpreting any scores. Unknown is an explicit abstention. Retain all gold unknowns throughout scoring.

Treat the twelve objectives equally. Within each objective compute one-vs-rest scores separately for match and nonmatch. For class C, TP counts predictions of C with truth C, FP counts predictions of C with any other truth, and FN counts truths of C with any other prediction. A prediction of unknown on a known truth therefore counts as a miss. Use zero for any undefined ratio.

- Precision = TP / (TP + FP).
- Recall = TP / (TP + FN).
- F1 = 2 TP / (2 TP + FP + FN).

For each class report the arithmetic mean of each metric across the twelve objectives. Average the individual F1 scores directly. Compare both mean F1 scores separately against 0.90, including the signed differences from 0.90. The panel clears the target only when both are at least 0.90 before rounding. A high score in one class cannot make up a deficit in the other.

Report false matches as a count across the full panel, split by nonmatch and unknown truth. Also report the analogous false nonmatches. Report abstentions as a count and rate over all rows and separately on known truths, with the number of correct abstentions on unknown truths.

Pair rows by domain and name. Count a card as correct under both requests only if both predictions equal their respective gold judgments, including unknown. Report this count out of 36 and the corresponding percentage. Report the same statistic on cards whose truths differ between the two requests, using that subset's own denominator.

These descriptive scores apply to a small synthetic panel. Preserve the frozen results separately from any subsequent tuning runs.
