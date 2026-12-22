# Independent English panel results

**No arm met the release targets.** The candidate and baseline each made a decisive prediction on just one of 350 observations. Their perfect paraphrase agreement coincided with only 31 of 100 pairs correct and supported. Each research arm resolved all three conditions correctly on only one of 50 challenge triples. Adding context raised the reduced fit’s combined macro F1 from 48.3% to 51.4%, with 44.4% of its accepted matches still unsupported.

The frozen runtime candidates were evaluated on 200 primary records and 150 additional challenge records. The challenge reuses each observation in paired and directional analyses. The combined scores describe the two panels together. They do not estimate production frequencies.

The baseline used the existing Gym adapter. The candidate used the frozen backend. The other three arms are research classifiers with no execution authority. Full and reduced refer to training sample size. The contextual arm adds a model reading to the reduced fit. The three research arms chose the highest predicted probability.

Entries are percentages unless shown as counts or otherwise marked. Brackets give 95% intervals. Gym resampled whole domains 2,000 times for macro F1 using seed 82483. Wilson intervals for proportions are descriptive because rows share domains and may share profiles. A dash means an empty denominator. The JSON includes all intervals, confusion counts, calibration summaries, risk curves, anonymous domain scores and verification digests.

## Primary

Compared with baseline, the candidate moved 1 from fail to pass and 1 from pass to fail. Of 25 domains, 1 improved, 1 declined and 23 tied.

| Arm | Gym correct | Macro F1 | Match F1 | Nonmatch F1 | Unknown F1 | Match precision | Match recall |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 49/200 | 13.8 [11.8–16.2] | 2.5 | 0.0 | 38.9 | 100.0 [20.7–100.0] | 1.3 [0.2–6.8] |
| Candidate | 49/200 | 13.8 [12.0–15.8] | 2.5 | 0.0 | 38.9 | 100.0 [20.7–100.0] | 1.3 [0.2–6.8] |
| Full pair | 124/200 | 51.2 [44.4–58.6] | 70.8 | 67.9 | 14.8 | 63.6 [53.8–72.4] | 79.7 [69.6–87.1] |
| Reduced pair | 118/200 | 50.6 [43.4–58.3] | 67.8 | 64.3 | 19.7 | 63.0 [52.8–72.2] | 73.4 [62.8–81.9] |
| Reduced + context | 123/200 | 53.2 [45.7–61.1] | 69.3 | 66.7 | 23.7 | 62.9 [53.0–71.8] | 77.2 [66.8–85.1] |

| Arm | Coverage | Decisive accuracy | Unknown recall | Wrong abstention | Unsupported matches | Compound correct | Pair agreement | Both supported |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 0.5 | 100.0 | 100.0 | 99.3 | 0.0 | 19/70 | 25/25 | 6/25 |
| Candidate | 0.5 | 100.0 | 100.0 | 99.3 | 0.0 | 19/70 | 25/25 | 6/25 |
| Full pair | 97.0 | 61.9 | 8.3 | 1.3 | 38.4 | 45/70 | 20/25 | 13/25 |
| Reduced pair | 93.5 | 59.9 | 12.5 | 4.6 | 39.1 | 46/70 | 21/25 | 11/25 |
| Reduced + context | 94.5 | 61.4 | 14.6 | 2.6 | 39.2 | 46/70 | 19/25 | 9/25 |

| Arm | Attribution set | False attribution subset | Negation set | Explicit negatives in negation set | Negation-set nonmatch F1 |
|:---|---:|---:|---:|---:|---:|
| Baseline | 0/15 | 0/15 | 0/12 | 0/12 | 0.0 |
| Candidate | 0/15 | 0/15 | 0/12 | 0/12 | 0.0 |
| Full pair | 8/15 | 8/15 | 11/12 | 11/12 | 95.7 |
| Reduced pair | 6/15 | 6/15 | 8/12 | 8/12 | 80.0 |
| Reduced + context | 9/15 | 9/15 | 8/12 | 8/12 | 80.0 |

## Supplement

Compared with baseline, the candidate moved 0 from fail to pass and 0 from pass to fail. Of 25 domains, 0 improved, 0 declined and 25 tied.

| Arm | Gym correct | Macro F1 | Match F1 | Nonmatch F1 | Unknown F1 | Match precision | Match recall |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 50/150 | 16.7 [16.7–16.7] | 0.0 | 0.0 | 50.0 | — | 0.0 [0.0–7.1] |
| Candidate | 50/150 | 16.7 [16.7–16.7] | 0.0 | 0.0 | 50.0 | — | 0.0 [0.0–7.1] |
| Full pair | 73/150 | 42.4 [34.8–49.7] | 59.5 | 49.5 | 18.2 | 44.9 [35.4–54.8] | 88.0 [76.2–94.4] |
| Reduced pair | 73/150 | 44.4 [37.0–51.2] | 58.2 | 48.5 | 26.7 | 45.1 [35.2–55.3] | 82.0 [69.2–90.2] |
| Reduced + context | 80/150 | 48.2 [41.4–54.1] | 64.8 | 53.1 | 26.7 | 50.0 [40.0–60.0] | 92.0 [81.2–96.8] |

| Arm | Coverage | Decisive accuracy | Unknown recall | Wrong abstention | Unsupported matches | Compound correct | Pair agreement | Both supported |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 0.0 | — | 100.0 | 100.0 | — | 28/84 | 75/75 | 25/75 |
| Candidate | 0.0 | — | 100.0 | 100.0 | — | 28/84 | 75/75 | 25/75 |
| Full pair | 96.7 | 46.9 | 10.0 | 0.0 | 55.1 | 40/84 | 60/75 | 31/75 |
| Reduced pair | 93.3 | 46.4 | 16.0 | 2.0 | 54.9 | 43/84 | 51/75 | 27/75 |
| Reduced + context | 93.3 | 51.4 | 16.0 | 2.0 | 50.0 | 47/84 | 51/75 | 30/75 |

| Arm | Attribution set | False attribution subset | Negation set | Explicit negatives in negation set | Negation-set nonmatch F1 |
|:---|---:|---:|---:|---:|---:|
| Baseline | 6/18 | 0/6 | 6/18 | 0/6 | 0.0 |
| Candidate | 6/18 | 0/6 | 6/18 | 0/6 | 0.0 |
| Full pair | 7/18 | 2/6 | 11/18 | 6/6 | 80.0 |
| Reduced pair | 5/18 | 1/6 | 11/18 | 6/6 | 80.0 |
| Reduced + context | 7/18 | 1/6 | 12/18 | 6/6 | 85.7 |

Each of 50 triples holds the objective fixed while the profile evidence varies. A contrast succeeds only when both endpoints pass Gym. The two phrasings of each of the 25 scenarios share facts. The three contrast columns reuse endpoints.

| Arm | Match ↔ nonmatch | Match ↔ unknown | Nonmatch ↔ unknown | All three |
|:---|---:|---:|---:|---:|
| Baseline | 0/50 | 0/50 | 0/50 | 0/50 |
| Candidate | 0/50 | 0/50 | 0/50 | 0/50 |
| Full pair | 18/50 | 5/50 | 1/50 | 1/50 |
| Reduced pair | 19/50 | 7/50 | 1/50 | 1/50 |
| Reduced + context | 24/50 | 7/50 | 1/50 | 1/50 |

## Combined

Compared with baseline, the candidate moved 1 from fail to pass and 1 from pass to fail. Of 50 domains, 1 improved, 1 declined and 48 tied.

| Arm | Gym correct | Macro F1 | Match F1 | Nonmatch F1 | Unknown F1 | Match precision | Match recall |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 99/350 | 15.1 [13.9–16.7] | 1.5 | 0.0 | 43.8 | 100.0 [20.7–100.0] | 0.8 [0.1–4.3] |
| Candidate | 99/350 | 15.1 [14.0–16.4] | 1.5 | 0.0 | 43.8 | 100.0 [20.7–100.0] | 0.8 [0.1–4.3] |
| Full pair | 197/350 | 47.8 [42.6–53.1] | 65.6 | 61.1 | 16.5 | 54.3 [47.3–61.1] | 82.9 [75.5–88.5] |
| Reduced pair | 191/350 | 48.3 [43.4–53.5] | 63.5 | 58.4 | 23.1 | 54.1 [46.9–61.2] | 76.7 [68.7–83.2] |
| Reduced + context | 203/350 | 51.4 [46.5–56.3] | 67.3 | 61.6 | 25.2 | 56.6 [49.5–63.5] | 82.9 [75.5–88.5] |

| Arm | Coverage | Decisive accuracy | Unknown recall | Wrong abstention | Unsupported matches | Compound correct | Pair agreement | Both supported |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 0.3 | 100.0 | 100.0 | 99.6 | 0.0 | 47/154 | 100/100 | 31/100 |
| Candidate | 0.3 | 100.0 | 100.0 | 99.6 | 0.0 | 47/154 | 100/100 | 31/100 |
| Full pair | 96.9 | 55.5 | 9.2 | 0.8 | 46.7 | 85/154 | 80/100 | 44/100 |
| Reduced pair | 93.4 | 54.1 | 14.3 | 3.6 | 47.0 | 89/154 | 72/100 | 38/100 |
| Reduced + context | 94.0 | 57.1 | 15.3 | 2.4 | 44.4 | 93/154 | 70/100 | 39/100 |

| Arm | Attribution set | False attribution subset | Negation set | Explicit negatives in negation set | Negation-set nonmatch F1 |
|:---|---:|---:|---:|---:|---:|
| Baseline | 6/33 | 0/21 | 6/30 | 0/18 | 0.0 |
| Candidate | 6/33 | 0/21 | 6/30 | 0/18 | 0.0 |
| Full pair | 15/33 | 10/21 | 22/30 | 17/18 | 89.5 |
| Reduced pair | 11/33 | 7/21 | 19/30 | 14/18 | 80.0 |
| Reduced + context | 16/33 | 10/21 | 20/30 | 14/18 | 82.4 |

## Confidence and cost

Combined observations below share CPU resources with other jobs. Pair timings sum model calls and exclude fitting and readout. Baseline and candidate timing covers one adapter call per record. Initialization is excluded. Brier and ECE are decimal values for the three research fits.

| Arm | Median ms | p95 ms | Brier | ECE |
|:---|---:|---:|---:|---:|
| Baseline | 0.029 | 0.113 | — | — |
| Candidate | 0.1485 | 1.224 | — | — |
| Full pair | 226.417 | 795.629 | 0.5467 | 0.0547 |
| Reduced pair | 226.417 | 795.629 | 0.5753 | 0.0682 |
| Reduced + context | 496.9425 | 1226.476 | 0.5550 | 0.0602 |

## Limits and verification

A separate AI author generated the synthetic profiles before seeing the implementations or scores and checked the labels a second time in shuffled order. No second human adjudicated them. Exact and normalized string comparisons found zero shared subjects out of 106 and zero shared domains out of 50 against the 2,829 training and 284 calibration records. Related concepts and shared styles remain possible.

Gym checks the predicted label, method and literal evidence. Unsupported matches also count acceptances missing an annotated span. A long excerpt can contain every span without proving attribution. An alternative valid excerpt can omit a marked span. Pair agreement allows two identical errors. Both supported requires both to pass the stronger check. Compound accuracy uses Gym correctness.

Attribution and negation are original author tags. Primary tagged sets contain only negatives. The supplement tags whole three-condition families including controls. Their marked negative subsets isolate the intended failures. Nonmatch F1 on the negation set is a narrow diagnostic. The primary subset alone cannot test false positives against controls. Broader contradiction F1 and independently adjudicated evidence quality are unavailable. Neither can pass a release gate on this evidence.

The application received visible fields only. Predictions were joined in order with duplicate and identifier checks. The observed processing order was primary first, then supplement. All three research feature arrays were regenerated. The workers bound the ordered payload, protocol and pinned model revision before scoring. The frozen candidate backend at d37a35c2 was verified by tree equality with the scored checkout. Both scored backend trees were clean. The aggregate JSON contains SHA-256 digests for panels, ordered payloads, evaluation code, learned parameters, tokenizer files and model binaries.

No example text, domain names, individual references or per-row predictions are included. Each anonymous domain score in the JSON is a Gym success count with a descriptive interval. Future changes informed by these scores require a new holdout.
