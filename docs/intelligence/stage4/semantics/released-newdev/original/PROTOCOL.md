# Blind directory membership evaluation v1

## Purpose and scope

This independent panel tests whether a provider-disabled classifier can ground catalog membership in unfamiliar evidence. Records and objectives were drafted without reading AdBot's classifier, its test implementation, named fixtures, labels or model predictions. The brief supplied the domain breadth, deployment constraints and mandatory negative controls. Product names, descriptions and labels in this panel are fictional. The examples represent catalog-style language. They are not endorsements, clinical guidance or claims about actual services.

The unit is one assessment of a record against one objective. A repeated record under a different objective is an intentional contrast. Count both assessments, count the record once, report distinct objectives and never describe assessments as independent task categories. A catalog identifier groups encounters with the same inventory. A domain may have multiple tasks. All reported generalization scores identify their split.

## Truth policy

- **match** requires positive evidence that this offering, job, award or service itself meets every stated requirement. A record can match several objectives if it provides several capabilities. Direct descriptions, clear functional equivalents and paraphrases are valid. No external knowledge about an invented vendor or title may supply a missing fact.
- **nonmatch** requires evidence of a different product class, scope or function, or an explicit exclusion. An accessory, tutorial, SDK, integration, recruiting service or source used to build the requested product is a different offering. A comparison, aspirational statement, word overlap or quotation about another product does not establish membership. For a bounded listing, an incompatible role, location, schedule or eligibility condition is contrary evidence.
- **unknown** means the relevant evidence is ambiguous, insufficient or internally inconsistent. Generic names, promotional claims, stale announcements and broad tags cannot fill in missing capabilities or constraints. Two incompatible direct claims in the same entry are unresolved. One noisy tag categorizing a clearly different product cannot override a specific description of what is being sold.
- Explicit exact label and exact tag objectives use their respective inventory metadata fields. A label match does not require functionality. A mention in descriptive text or a match in the wrong field does not count. Each such row supplies the requested field. These checks are graded separately from semantic membership.
- A current explicit exclusion takes precedence over an incidental mention, a future roadmap or a past feature that has been retired. A multi-capability offering may be a positive despite having neighboring functions. A conjunction requires both conditions. The inability to establish a necessary condition does not justify a positive claim.

The retained private annotation file associates each assessment with one primary phenomenon. Assignment is by evidence and user objective rather than the style or order of a record. A nonmatch can illustrate several pitfalls. Mandatory generic negative controls are marked for a dedicated gate.

## Inputs and security

The unredacted JSON array contains id, domain, operation, objective, subject, name, description, truth and any supplied label, tags, requested_label, record_type and target_type. Operation is semantic, exact_label or exact_tag. Subject is an exact contiguous span of the user objective to support component classification independently of intent extraction. requested_label is the literal value requested for either exact operation. Type-constrained rows carry both explicit record_type and target_type. Other metadata is absent when not observed or requested. A separate grader file maps each opaque id to catalog, task, stratum and mode. The only admissible agent input is the blind projection of id, operation, objective, subject, name, description, explicit user constraints and observed metadata. No answers, strata, domain names, scores, test source or grader files are passed to the candidate. Candidate processes should run from a frozen application export, without evaluator directory access, inherited service credentials or a network route. Use a provider-disabled configuration. Attest any separately installed local semantic resource, hash and version independently. A generative call, unavailable asset or unisolated run must be recorded as such.

Before any blind inference, freeze the acceptance rules, candidate revision, inputs, private annotations, grader, model and configuration. Keep the reserve panel separate until another candidate revision has been fixed. A revealed panel can still serve as a regression set, but loses its status as unseen evidence for anyone who received its contents or tuned to its results. Evaluation outputs never calibrate the thresholds reported against the same panel. Use a development or validation panel for calibration.

The prediction contract is a JSON array of objects with id and prediction, optionally accompanied by confidence in [0, 1]. Prediction is one of match, nonmatch or unknown. Confidence describes the probability that the returned verdict is correct. Every input needs exactly one verdict. The grader rejects missing, duplicated, unintended, malformed or extra assessments, repeated JSON keys, nonfinite values, unrecognized fields and mixed availability of confidence. A rejected run cannot pass. Store raw outputs and timing for any attempted configuration. Do not retain queries containing credentials or hidden reasoning. Repeats count as attempts and must remain distinguishable.

## Locked metrics and gate

For each semantic objective compute F1 separately for match and nonmatch as 2TP / (2TP + FP + FN). Unknown predictions on a decidable case contribute an FN to the true class. Affirmative or negative predictions on a truly unknown case contribute an FP to the predicted class. Correct abstention earns no easy true negatives. Compute the arithmetic mean of both class F1 scores per objective and then the arithmetic mean across objectives. Each objective has positives and negatives. This is the primary macro F1. Also report unweighted positive-class F1 across objectives, pooled three-class scores, overall accuracy including abstention, counts and group-specific scores. Exact-mode rows do not enter semantic metrics.

The primary independent semantic gate is macro F1 ≥0.90 before rounding, per the user’s target. Original frozen workflow compatibility and independent review for material defects remain mandatory. All additional rows are preregistered reviewer diagnostics. A successful overall score cannot conceal a diagnostic miss. Report and investigate every miss for false positives, overfitting, poor coverage or other material defects before recommending a merge.

| Semantic evaluation | Required |
| --- | ---: |
| Objective-balanced macro F1 | ≥0.90 |
| Lowest per-objective balanced F1 | ≥0.60 |
| Precision of asserted matches including unsupported assertions | ≥0.95 |
| Coverage, fraction of decidable rows receiving a definite verdict | ≥0.90 |
| Utility, fraction of decidable rows receiving the correct definite verdict | ≥0.90 |
| Recall of positives expressed as functional equivalents or paraphrases | ≥0.80 |
| Fraction of truly unresolved cases receiving unknown | ≥0.75 |
| Clearly excluded generic negative controls classified as matches | 0 |
| Exact label and tag operation accuracy including mode distinctions | 1.00 |

An undefined primary metric fails the gate. An undefined diagnostic is unverified. This operational generalization gate is separate from original frozen workflow compatibility, independent review, safety, authorization and the system-wide Stage 4 targets. Passing it does not establish Stage 4 or real-world generality. Exact-mode checks contribute no credit to semantic scores. Classifier match precision is not a factual or citation precision estimate. Classification success also cannot establish browser completion.

Report Wilson 95% intervals for binomial proportions and a seeded percentile interval from resampling whole catalogs for the objective-balanced F1. Use 10,000 draws with catalog replacement. This preserves dependence among objectives using the same catalog and avoids counting each rendered record as an independent operational experiment. Intervals describe variability in this finite authored panel, not guaranteed population performance. Small samples, adversarial selection, shared language, fictional descriptions and prior knowledge of the domain requirements limit external validity. Zero observed errors cannot establish a zero real-world rate.

## Release rules

A designated independent evaluator may run both baseline and frozen candidate before discussing outcomes. Share aggregate metrics and failure counts first. Publish exact prompts, annotations, predictions, revisions, settings and original checksums when the split is retired or approved for reproducibility. Preserve unsatisfactory outcomes. Preserve independently withheld reserve data until evaluation on the relevant candidate. This panel cannot be used to tune a rule and then be presented as evidence that the rule generalizes.
