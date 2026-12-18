# Long directory listings, development diagnostic v1

## Purpose

This fictional, hand-authored panel measures how a classifier interprets directory cards with several sentences. It is a development diagnostic. Its result cannot establish completion of an end-to-end task, overall Stage 4 readiness, a factuality rate, or generalization to a population. The author had access to the retired evaluation protocol and its scoring code for interoperability. The author did not inspect any application code, previous data, candidate results, or other panels.

The inventory contains 195 distinct cards in 13 unrelated catalogs. Every catalog has 15 cards and two semantic objectives applied to the same inventory. This gives 26 semantic objectives and 390 judgments. Each semantic objective has all three truth classes. There are 150 matches, 188 nonmatches and 52 unknowns. Exactly 78 cards change between match and nonmatch when the objective changes. In four catalogs each card also receives an exact label request and an exact tag request. These eight extra objectives supply 120 judgments on 60 existing cards. They contribute no points to the semantic score. All 510 judgments must receive one prediction each. Neither the cards nor the judgments should be described as independent objectives.

Descriptions are 148 to 414 characters long, with a median of 235. Each has at least three sentences. Of the 195 cards, 21 have 140–199 characters, 129 have 200–299 and 45 have 300–430. The source contains original prose for each card. No generator expands wording templates. A reproducible check rejects duplicate names and token-trigram Jaccard overlap of 0.30 or more between descriptions. This lexical check supplements human review and alone cannot detect every semantic duplicate. The names are fictional and any resemblance to existing offerings is unintentional.

## Interpretation and adjudication

Read the objective as a whole. The subject marks one exact contiguous span for the component interface. Additional conditions in the objective remain binding. Use only this entry's evidence about the current offering.

* A **match** establishes all required capabilities, attributes and conditions. Clear functional equivalents count. An unrelated limitation or additional capability does not disqualify an otherwise eligible entry.
* A **nonmatch** identifies a different offering or shows an exclusion, incompatible condition or obsolete feature. Teaching, servicing, equipping, promoting or describing a different supplier's product does not establish membership. A listing for an ancillary good can be a clear negative even when it repeats the target name. A positive claim about the current offering can coexist with a negative judgment for the second objective.
* An **unknown** is reserved for a plausible candidate whose relevant facts are incomplete, pending or in unresolved conflict. A missing necessary condition stays unresolved unless there is contrary evidence. A clear dated correction, withdrawal or reinstatement supersedes an older claim. A same-scope contradiction with no clear priority stays unresolved.
* A **literal** operation tests the supplied metadata alone. For exact_label compare the entire label with requested_label. For exact_tag test membership of requested_label in the supplied tags array. Values are compared literally, with no substring search. A proper match in another field confers no credit. All four label/tag inclusion combinations occur. In semantic mode a noisy metadata value cannot override clear descriptive evidence.

For each original card the author assigned both judgments, wrote a joint explanation, and reviewed the assignments against the two full requests. The annotation design uses one primary reason per judgment. The same author performed adjudication before any application inference. There was no second human rater. Composition verifies spans, duplicate checks, metadata completeness, class support, and the one-to-one assessment/annotation mapping. Exact answers are computed from the supplied fields. A revealed result must never be used to relabel this frozen panel. Document any material defect and its effect separately.

In cards.txt an @ line starts a catalog, each ? line gives a subject and request, and an optional ^ line supplies the exact string for both metadata operations. Card lines contain two annotation codes in objective order, a name, optional label and tags, the description and an adjudication note, separated by vertical bars. A dash denotes absent metadata. The STRATA table in compose.py defines every code. The annotation file contains opaque task and catalog identifiers, operation, reason and stratum. Identifiers and row order are computed without truth or annotation input. The key and source are private until release.

## Locked scoring rules

For each semantic objective, compute F1 for match and nonmatch separately as 2TP / (2TP + FP + FN). A prediction of unknown on a determinate case adds an FN to its true class. A definite prediction on a true unknown adds an FP to the predicted class. A wrong definite prediction on a determinate case contributes both. Correct abstention supplies no positive credit in either F1. Average the two class F1s within the objective, then take the unweighted arithmetic mean across all 26 objectives.

**Primary success requires objective-balanced semantic macro F1 of at least 0.90.** The decision compares exact rational numbers before rounding. An invalid submission or undefined primary score cannot pass. The following separate reviewer diagnostics are fixed before evaluation. Report failures and undefined values independently even when the primary passes. They cannot increase the primary score.

| Reviewer diagnostic | Target |
| --- | ---: |
| Lowest objective-balanced F1 | ≥ 0.60 |
| Match precision including assertions on true unknowns | ≥ 0.95 |
| Definite verdicts among determinate cases | ≥ 0.90 |
| Correct verdicts among determinate cases | ≥ 0.90 |
| Recall on 50 functional or paraphrased positives | ≥ 0.80 |
| Unknown recall on unresolved cases | ≥ 0.75 |
| False matches among 26 generic negative controls | 0 |
| Pooled accuracy across exact label and tag operations | 1.00 |

The report includes positive-only macro F1, pooled confusion tables, three class scores, accuracy, error counts, both-correct accuracy on cards switching between definite classes, corrected-claim accuracy, breakdowns by task, domain, operation, length, metadata availability and primary annotation, and a private list of misses. The all-modes contrast additionally checks all operations on each card with both definite truths. Undefined ratios are reported as null. If all confidences are present, report semantic Brier loss for verdict correctness and expected calibration error in ten equal-width bins, with 1.0 in the final bin. Confidence is never used to change a verdict or threshold.

Binomial proportions include two-sided 95% Wilson intervals. The primary estimate includes a percentile interval with 10,000 whole-catalog resamples, with replacement, using Python's Random seeded with 8273601. Within each draw retain both tasks per chosen catalog and use the sorted sample's 251st and 9750th values. Dependence among judgments, small groups, controlled composition, single authorship and deliberately difficult cases limit inferential use. The intervals summarize variation on this panel only.

## Offline operation and confidentiality

Use Python 3.9 or newer with only the standard library in a trusted directory. The manifest hashes the source, documentation, tests, utilities, compiled cases and annotations. Independently verify its SHA-256 against the externally recorded commitment before executing the code. The manifest cannot authenticate its own issuer. Keep the original candidate revision, local model and configuration hashes, timing and every raw attempt outside the candidate's reach. Disable providers, credentials, evaluator access and network access during inference. The grader itself cannot attest to that isolation.

Run these commands in the evaluator directory with a private destination for each output. Substitute the frozen manifest SHA-256 for PIN, a revision or immutable source digest for REV and an optional configuration digest for CONFIG. Output files are created exclusively. The first command checks reproducibility of the frozen files and the second runs synthetic self-tests without loading any candidate output.

```
python3 -IB compose.py
python3 -IB exercise.py
python3 -IB project.py PIN --out blind.json
python3 -IB grade.py score development PIN --predictions answers.json --candidate REV --config-sha256 CONFIG --out report.json
```

The equivalent projection command is `python3 -IB grade.py project development PIN --out blind.json`. REV is either 40 or 64 lowercase hexadecimal characters. CONFIG, when supplied, is a 64-character lowercase SHA-256 digest. To reconstruct an authorized release that lacks the derived JSON files, run `python3 -IB compose.py --freeze` on an unmodified source copy and compare its digest to the original commitment. The freeze command refuses to overwrite existing derived files.

Pass only the projected UTF-8 JSON array to the classifier. It contains the opaque id, operation, objective, subject, name, description and any supplied label, tags and requested_label. The interface also allows explicit record_type and target_type when observed. Neither type field is supplied here. Do not transmit the source, manifest, annotations, private report, output paths containing evaluator information or any hidden attributes.

A response is a UTF-8 JSON array containing exactly one object per id in any order. The only required keys are id and prediction. Predictions are the lowercase strings match, nonmatch or unknown. Confidence is optional but must be supplied for every verdict or none, using finite numbers in [0,1]. Duplicate JSON keys, duplicate ids, missing, foreign or extra rows, invalid keys or types, invalid confidence, and files over 4,000,000 bytes fail validation. An attempted run continues to count if validation fails.

The authoring freeze precedes any evaluation. Future runs require separate authorization. Preserve unsuccessful attempts. Share only authorized aggregates while withheld. When retirement or release is approved, preserve the original hashes, sources, annotations and relevant evaluation provenance. Tuning against disclosed results turns this diagnostic into regression evidence for the exposed party.
