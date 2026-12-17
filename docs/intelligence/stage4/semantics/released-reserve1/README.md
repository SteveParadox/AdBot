# First reserve catalog evaluation

**Retired evaluation data.** The five historical trials were run against an independently frozen panel. Every subsequent use of these examples is a non-blind regression or a development experiment. The historical filename `reserve` remains unchanged to preserve its digest.

**Membership v2.3 failed the 0.90 semantic gate.** The installed candidate achieved objective-balanced macro F1 of 0.8263 with a 95% catalog bootstrap interval of 0.7868–0.8681. The installed predecessor achieved 0.7154. Their paired difference was +0.1108 with a 95% interval of +0.0578 to +0.1706. The stronger overall score coincided with lower precision and six more unjustified matches.

- [Full comparison](SUMMARY.md) includes the locked primary gate, all reviewer checks, uncertainty, paired changes, resource observations, denominators and contrast outcomes.
- [Independent findings](FINDINGS.md) examines errors and limits with direct references to the public records.
- [Methods and replay](METHODS.md) explains the isolated worker and instructions for optional new non-blind comparisons.
- [Original protocol](PROTOCOL.md) and [frozen panel manifest](reserve.manifest.json) preserve the acceptance policy and file identities.
- [Run metadata](metadata.json) identifies all five revisions and application trees. [The trial ledger](results/attempts.tsv) records one start and one completion for each arm.

## Verify without inference

Use Python 3.12 on Linux. Regrading uses only the standard library and stored data. It needs no Docker service, repository checkout, external provider, model download or access credential. Verify the digest of `SHA256SUMS` against its independently recorded value before executing code from a copy. From this directory run

```sh
sha256sum SHA256SUMS
sha256sum --check --quiet SHA256SUMS
python3 -B verify.py --tests
```

A reviewer can also pass the externally recorded digest with `--manifest-sha256 "$expected_digest"`. The verifier checks relative paths and integrity, reconstructs the original runner in temporary storage, reproduces all five grades, checks the exact worker bytes and reruns the statistical analysis. The extra tests use fabricated inputs or the retired labels, with no application inference.

To regrade just the installed candidate from its answers, supply a fresh external path for the result and run

```sh
python3 -B grade.py score reserve \
  84898ad8164aadbc80298134be6fdd7abcf682b85f08b42db8aa4ef19c30d286 \
  --candidate e0d4ba46899748af7e03f64b48e8b8b82b8e7f95 \
  --predictions results/installed/answers.json --out "$new_score"
```

## Inputs and retained output

The [source catalog](reserve.txt), [rendered items and truth](reserve.json) and [grader annotations](reserve.annotations.json) are included. Only [the projected input](results/worker_input.json) was supplied to the classifier. It was identical in all five arms. Each results directory contains the following files.

| Filename | Contents |
| --- | --- |
| `worker_output.json` | Original stdout bytes reconstructed from ordered receipts and verified against the hash recorded at execution |
| `answers.json` | Exact ID and decision pairs supplied to the grader |
| `receipts.json` | Source excerpts, method identifiers, batch timing, resource use and runtime limits |
| `score.json` | Application provenance, score tables by objective, domain, mode and phenomenon, diagnostic checks and error IDs |

The [paired comparisons](results/comparison.json) and [independent audit](results/secondary.json) keep the raw aggregate results. All five workers produced empty stderr. The analysis scripts never require a new external call.

## Denominators

Each trial has 309 assessments on 236 different entries, grouped into 23 objectives across 18 domains. Of the 309 assessments, 284 are semantic decisions on 21 objectives and 25 explicitly request exact metadata on two other objectives. There are 105 positive, 130 negative and 49 unresolved semantic judgments. Only 235 are decidable. Coverage and utility both use 235 as the denominator. Match precision uses asserted semantic positives. Paraphrase recall uses 42 independently marked positive paraphrases. Correct abstention uses the 49 unresolved items. The error profile contains no exact-mode rows.

All five trials together produced 1,545 judgments on the **same** 309 assessments. Distinct objectives stay distinct when they refer to the same inventory. Contrast success requires correct answers under every qualifying objective for a record. Its denominator is 24 records for semantic-only contrasts and 34 when exact operations are included.

The model is supplied with the subject span and observed metadata. These results cover a classification component. They cannot establish end-to-end browser completion, extraction coverage, external citation precision or broader autonomous readiness.
