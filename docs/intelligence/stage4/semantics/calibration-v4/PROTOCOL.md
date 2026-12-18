# Development transfer study 4

This plan precedes inspection of individual failures in the newly retired panel. The v3 aggregate decline and the public v3 results are already known. All accessible panels are development data. A subsequent, separately sealed test by an independent evaluator would still be necessary for acceptance. This plan cannot convert development scores into blind evidence.

## Decision rule

The [original scoring contract](../released-v1/PROTOCOL.md) remains fixed. Compare the installed offline v3 reference at `9090835678053718a2ca9fbc4aa1cf203fe48cc7` against a generic alternative on the original development, retired blind, retired reserve and retired new development panels. Preserve their questions, projections, outcomes, strata, catalog boundaries and denominators. The alternative is eligible for separate blind review only when **each** of the four panels meets all defined thresholds below for the frozen policy, for refits leaving out each entire panel and for refits leaving out each entire catalog. Remove all occurrences of any shared catalog across objectives and eliminate exact duplicate record signatures from training across the boundary. Report duplicates and undefined diagnostics. Undefined primary scores fail. Unavailable strata remain unverified.

| Requirement | Threshold |
| --- | ---: |
| Mean within-objective balanced match and nonmatch F1, across objectives | ≥ .90 |
| Lowest per-objective balanced F1 | ≥ .60 |
| Pooled precision of asserted matches | ≥ .95 |
| Definite coverage of decidable rows | ≥ .90 |
| Correct definite verdicts among decidable rows | ≥ .90 |
| Functional equivalent and paraphrase recall | ≥ .80 |
| Correct deferral on unresolved cases | ≥ .75 |
| Affirmative verdicts on mandatory negative controls | 0 |
| Literal field accuracy | 1 |

All 72 companion controls must remain correct. Keep the 64 multi-sentence challenge assessments out of fitting, require no decrease in their macro F1 or precision, and record the lowest objective score. All failures remain reportable. No retuning thresholds to certify a candidate after seeing failures. Original browser workflows, independent review and safety gates remain required for PR promotion even if pointwise criteria pass.

## Methods and accounting

Explore general evidence-role representations, semantic model frames, uncertainty and consistency checks, abstention, and regularized estimators. Evaluate ablations on the same rows and split units. Any extra authored calibration examples are development only. No lexical category lists, entity or token identities, source IDs, assessment IDs, formatting cues or benchmark detection as model features. No manual outcome overrides. Literal metadata operations remain separate from semantic membership. No incomplete projections to save compute, and no use of claims from other records to fill gaps.

Use only the two pinned CPU NLI assets, a single CPU worker and disabled service providers. Runtime paths may use at most eight pairs per assessment under the current token and time limits. Offline experiments can evaluate multiple alternative paths and should record the work separately. Preserve aggregate and per-row outputs, mode and version, timing, resource use and instructions for repeat assessment. Rerun the strongest alternative via the live application interface locally and compare to signal replay. Report performance and limitations even if the decision rule fails. No changes to official tests or benchmark inputs.
