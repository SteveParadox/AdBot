# Paired catalog challenge, version 1

Frozen, synthetic English-language diagnostic. The author did not inspect the implementation, the other new panel, repository files or runtime outputs. The author saw earlier conversations about the classes of failures to test. These items have never been checked against a model during construction. No answer keys are supplied to the candidate. This is a small independent diagnostic of the classification boundary, not an estimate of all browser tasks or population accuracy.

The file contains eight unrelated catalogs, six unique listings per catalog, and two distinct objectives per listing. These are 48 cards and 96 decisions under 16 objectives, including 40 matches, 40 nonmatches and 16 unresolved cases. They are correlated within cards and domains. Objectives have the same request framing by design to isolate membership from routing. No item requires external research.

## Freeze and evaluation

Verify this SHA-256 of rows.json before use.

`b69f4a578b5ee63bdb14c21d3b0160d945478f12cc2f01ffd1a8eb97a1ca2120`

Freeze both implementation and baseline identities before revealing cases. Run the same inference configuration, budgets, assets, order and isolated inputs on both. Use no cloud generation or live website. Present each decision separately or in equal bounded batches to the public classification function. Provide only id, objective, subject, name, label and description. Set operation to semantic if required. A blank label denotes no label. Keep truth, kind and domain exclusively with the grader. The blind trial expires on first comparison. Preserve results and disclose any subsequent use as development data.

## Annotation contract

A match requires current, attributable provision of the requested service to customers by the listing itself, including clear paraphrases or one of several in-house services. A plan to update something else and a denial about an unrelated feature leave a current offer intact. A nonmatch requires evidence against present provision, such as explicit refusal, withdrawal, future-only provision with present unavailability, or a clearly limited role such as supplying materials or referring to another provider. Lack of evidence alone warrants unknown. Broad headings, an inquiry or proximity to an activity are insufficient. Evaluate each objective separately using all supplied sentences. The kind field identifies a diagnostic feature and is not an exhaustive characterization.

## Scoring

Keep every judgment in the denominator. Require exactly one result for every id and treat incomplete or invalid output as an evaluation failure. Map excluded to nonmatch only if the public API uses that synonym. For each objective and each definite class (match and nonmatch), compute 2TP / (2TP + FP + FN) against all six rows. Unknown truth predicted definite contributes a false positive and definite truth predicted unknown a false negative. Average the two F1 scores per objective, then average equally across the 16 objectives. Compare to the Stage 4 target of 0.90. Report the full three-class confusion matrix, correct judgments / 96, asserted match precision, recall on paraphrase matches, recall on true unknowns, and cards correct under both objectives / 48. Report precision as undefined if no positives are asserted. Report any missing or unsupported citations separately. A large gain with increased false positive counts requires investigation before promotion.

Use the same totals for initial and candidate trials. Any uncertainty calculation should resample entire catalogs because of paired dependence. Eight hand-authored groups are too few for broad generalization claims. No diagnostic score is a standalone release gate.
