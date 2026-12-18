# Blind catalog transfer panel S1

This panel contains 120 original, hand-authored English catalog records for 12 inventory objectives. I wrote the records before seeing either classifier's implementation or output. I did not inspect project data, model artifacts or repository files. The assignment described prior failures and useful contrast types. I cannot guarantee that a term has never appeared anywhere in the project or in a model's pretraining. No score on this synthetic panel establishes live-site accuracy.

Each objective has ten distinct items. The descriptions are 37–45 words long and include multiple statements, counterfactual pairs, optional or future features, other actors, missing details and irrelevant context. Rows were sorted by a stable opaque ID. The publisher must freeze the evaluated source code and the settings before opening the data. Do not adjust prompts, thresholds, extraction, fallbacks or model selection after inspecting these records and then claim an independent score on the same panel.

## Interpretation

Judge the advertised item or provider in its current scope. Use the ordinary meaning of each requested category. Classify a present category member or an unambiguous functional equivalent as **match**. A standalone offering that clearly serves a different purpose, a separate accessory or publication, an offering explicitly lacking the requested function, or a promotional reference to another actor is **excluded**. An unimplemented proposal alongside an explicitly different current service does not establish membership. Absence of a conclusive description, with plausible alternative interpretations, is **unknown**. A future change unrelated to current membership does not invalidate an existing match. An unknown prediction is correct only when the available text is insufficient.

For this panel physical venue requests cover the venue or activity itself, not merchandise based on it. A provider must directly supply the requested service. A price estimate, referral, booking page or advertisement for another provider does not qualify. Item-specific words such as names, labels and body copy are all observable fields. A broad, missing or related label is never sufficient evidence of nonmembership on its own.

## Procedure

1. Run the identical candidate and baseline protocol with the same runtime budgets and local assets as applicable. Document the exact revisions, classifier versions, settings, limits and route used. Disclose any route that bypasses normal execution. Report failure counts for missing assets and runtime errors separately.
2. Pass only objective, subject, name, category and description to the classification system. Use id for bookkeeping. Never pass truth or kind. Keep the grader outside the classifier. Do not supply the sampling proportions, scoring rules or reference answers. All items for one objective may be presented in their stored order within one catalog. Keep cross-objective state isolated. Record whether rows were judged individually or by catalog.
3. Supply predictions as a JSON object keyed by the 120 exact id strings. Values must be match, excluded, unknown or error. Use error for any crash or unscored row. Do not change an error to an abstention. Run `python grade.py predictions.json` in the panel directory. A missing, duplicate, foreign or invalid entry aborts grading.
4. Report every trial. Freeze the first full trial as the independent result. Pairwise comparisons on the same data must use revisions fixed before seeing any panel outputs. Retire the panel for future acceptance once it informs further changes.

## Measurements

The primary score is the unweighted average across objectives of their three-class macro F1. Each per-label F1 is 2TP / (2TP + FP + FN), and every label is represented in each objective. Errors count as false negatives for the actual class. Compare this score against the requested 0.90 transfer target. This small panel cannot by itself establish readiness.

Also report per-objective scores, worst objective, pooled exact decision accuracy, match precision and recall, unknown recall, determinate coverage, determinate correct fraction, paraphrase match recall, and true-label by predicted-label counts. Determinate records are all records with match or excluded as the reference. Coverage credits a determinate prediction, and the correct fraction requires the correct prediction. Empty precision denominators are reported as null. Distinct textual variants and contrasts are correlated within an objective. The balanced construction is deliberate and does not estimate prevalence. The task measures row classification, not page traversal, verification, or end-to-end success.
