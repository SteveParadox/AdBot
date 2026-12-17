# Independent offline classification comparison

**Historical grades only. These panels have been retired. Any repeat is a non-blind regression.**

These component measurements use one trial per arm and panel. Each trial evaluates the same catalog assessments. Counting the four arms as independent examples would inflate the sample size. See the locked protocol and reproduction instructions for conditions, limits and score definitions.

Quoted proportions use Wilson intervals. The primary macro F1 and paired differences resample catalogs with replacement using the preregistered seed. A missing diagnostic is unverified. The weakest-task threshold and all other secondary diagnostics are scrutiny checks. A miss warrants investigation. The primary threshold applies to the unseen semantic panel. Neither passing a component threshold nor reproducing the frozen workflow establishes full autonomous capability.

## Development calibration

The panel has 96 semantic assessments across 8 objectives and 8 semantic catalogs. There are 25 additional assessments for explicit metadata operations. All four arms saw the same projected inputs in the same order.

The implementation team could use this panel for calibration. These are development results.

| Arm | Macro F1 | 95% interval | Positive F1 | Semantic correct | Exact correct | Contrasts correct |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 0.0375 | 0.0000–0.1125 | 0.0750 | 23/96 (0.2396) | 8/25 (0.3200) | 0/7 (0.0000) |
| Original PR 40 | 0.0375 | 0.0000–0.1125 | 0.0750 | 23/96 (0.2396) | 5/25 (0.2000) | 0/7 (0.0000) |
| Candidate, assets disabled | 0.3547 | 0.2609–0.4856 | 0.0938 | 43/96 (0.4479) | 25/25 (1.0000) | 3/7 (0.4286) |
| Candidate, assets installed | 0.9425 | 0.9018–0.9792 | 0.9266 | 89/96 (0.9271) | 25/25 (1.0000) | 6/7 (0.8571) |

### Locked diagnostics

| Reviewer check | Minimum | Main | Original PR 40 | Candidate, assets disabled | Candidate, assets installed |
| --- | --- | --- | --- | --- | --- |
| Worst objective F1 | 0.6000 | 0.0000 (miss) | 0.0000 (miss) | 0.1667 (miss) | 0.8333 |
| Precision of matches | 0.9500 | 0.4286 (miss) | 0.5000 (miss) | 1.0000 | 1.0000 |
| Decidable coverage | 0.9000 | 0.0800 (miss) | 0.0667 (miss) | 0.2933 (miss) | 0.9067 |
| Decidable utility | 0.9000 | 0.0400 (miss) | 0.0400 (miss) | 0.2933 (miss) | 0.9067 |
| Paraphrase recall | 0.8000 | 0.0625 (miss) | 0.0625 (miss) | 0.0625 (miss) | 0.8125 |
| Appropriate abstention | 0.7500 | 0.9524 | 0.9524 | 1.0000 | 1.0000 |
| Designated negatives avoiding match | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Exact-mode accuracy | 1.0000 | 0.3200 (miss) | 0.2000 (miss) | 1.0000 | 1.0000 |

| Installed candidate | Count and rate | Wilson 95% interval |
| --- | --- | --- |
| Precision of matches | 30/30 (1.0000) | 0.8865–1.0000 |
| Recall of matches | 30/34 (0.8824) | 0.7338–0.9533 |
| Decidable coverage | 68/75 (0.9067) | 0.8197–0.9541 |
| Decidable utility | 68/75 (0.9067) | 0.8197–0.9541 |
| Correct abstention | 21/21 (1.0000) | 0.8454–1.0000 |
| Paraphrase recall | 13/16 (0.8125) | 0.5699–0.9341 |
| Designated negatives avoiding match | 3/3 (1.0000) | 0.4385–1.0000 |
| Exact-mode accuracy | 25/25 (1.0000) | 0.8668–1.0000 |

### Paired semantic differences

| Installed compared with | Corrected | Regressed | Both wrong | Macro F1 change | Paired 95% interval |
| --- | --- | --- | --- | --- | --- |
| Main | 66 | 0 | 7 | 0.9050 | 0.8349–0.9633 |
| Original PR 40 | 66 | 0 | 7 | 0.9050 | 0.8349–0.9633 |
| Candidate, assets disabled | 46 | 0 | 7 | 0.5878 | 0.4707–0.6825 |

### Excerpt audit

Counts include exact operations. An unsupported positive is an asserted match with a nonmatch or unknown reference. A copied excerpt can still support the wrong conclusion.

| Arm | Definite | Verbatim source field | Joined quote only | Missing excerpt | Positive decisions | Unsupported positives |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 15 | 15 | 0 | 0 | 15 | 4 |
| Original PR 40 | 11 | 11 | 0 | 0 | 11 | 3 |
| Candidate, assets disabled | 47 | 47 | 0 | 0 | 15 | 0 |
| Candidate, assets installed | 93 | 93 | 0 | 0 | 42 | 0 |

### Resource observations

| Arm | Bootstrap s | Classify s | Median batch s | p95 batch s | CPU s | Container s | Peak RSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 7.4820 | 0.0339 | 0.0169 | 0.0173 | 3.4089 | 48.5390 | 70.72 |
| Original PR 40 | 5.3828 | 0.0557 | 0.0278 | 0.0430 | 3.9488 | 41.8474 | 70.93 |
| Candidate, assets disabled | 4.9765 | 0.2659 | 0.1329 | 0.2073 | 1.3973 | 36.8292 | 41.31 |
| Candidate, assets installed | 4.5382 | 62.9612 | 31.4804 | 43.2243 | 41.2806 | 104.5443 | 888.28 |

## Known-category companion

The panel has 72 semantic assessments across 3 objectives and 1 semantic catalogs. There are 0 additional assessments for explicit metadata operations. All four arms saw the same projected inputs in the same order.

One catalog gives no meaningful interval across catalogs. This is a regression diagnostic. It contributes nothing to the unseen score.

| Arm | Macro F1 | 95% interval | Positive F1 | Semantic correct | Exact correct | Contrasts correct |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 0.0000 | n/a | 0.0000 | 9/72 (0.1250) | n/a | 0/14 (0.0000) |
| Original PR 40 | 0.0000 | n/a | 0.0000 | 9/72 (0.1250) | n/a | 0/14 (0.0000) |
| Candidate, assets disabled | 0.1582 | n/a | 0.0000 | 18/72 (0.2500) | n/a | 0/14 (0.0000) |
| Candidate, assets installed | 0.6708 | n/a | 0.6214 | 43/72 (0.5972) | n/a | 4/14 (0.2857) |

### Locked diagnostics

| Reviewer check | Minimum | Main | Original PR 40 | Candidate, assets disabled | Candidate, assets installed |
| --- | --- | --- | --- | --- | --- |
| Worst objective F1 | 0.6000 | 0.0000 (miss) | 0.0000 (miss) | 0.1500 (miss) | 0.6194 |
| Precision of matches | 0.9500 | n/a | 0.0000 (miss) | 0.0000 (miss) | 0.7500 (miss) |
| Decidable coverage | 0.9000 | 0.0000 (miss) | 0.0159 (miss) | 0.1587 (miss) | 0.6190 (miss) |
| Decidable utility | 0.9000 | 0.0000 (miss) | 0.0000 (miss) | 0.1429 (miss) | 0.6032 (miss) |
| Paraphrase recall | 0.8000 | 0.0000 (miss) | 0.0000 (miss) | 0.0000 (miss) | 0.5714 (miss) |
| Appropriate abstention | 0.7500 | 1.0000 | 1.0000 | 1.0000 | 0.5556 (miss) |
| Designated negatives avoiding match | 1.0000 | 1.0000 | 0.9000 (miss) | 0.9000 (miss) | 0.9000 (miss) |
| Exact-mode accuracy | 1.0000 | n/a | n/a | n/a | n/a |

| Installed candidate | Count and rate | Wilson 95% interval |
| --- | --- | --- |
| Precision of matches | 9/12 (0.7500) | 0.4677–0.9111 |
| Recall of matches | 9/15 (0.6000) | 0.3575–0.8018 |
| Decidable coverage | 39/63 (0.6190) | 0.4956–0.7288 |
| Decidable utility | 38/63 (0.6032) | 0.4798–0.7147 |
| Correct abstention | 5/9 (0.5556) | 0.2667–0.8112 |
| Paraphrase recall | 4/7 (0.5714) | 0.2505–0.8418 |
| Designated negatives avoiding match | 9/10 (0.9000) | 0.5958–0.9821 |
| Exact-mode accuracy | n/a | n/a |

| Arm | Definite rejection | Abstention | False match |
| --- | --- | --- | --- |
| Main | 0 | 10 | 0 |
| Original PR 40 | 0 | 9 | 1 |
| Candidate, assets disabled | 0 | 9 | 1 |
| Candidate, assets installed | 6 | 3 | 1 |

### Paired semantic differences

| Installed compared with | Corrected | Regressed | Both wrong | Macro F1 change | Paired 95% interval |
| --- | --- | --- | --- | --- | --- |
| Main | 38 | 4 | 25 | 0.6708 | n/a |
| Original PR 40 | 38 | 4 | 25 | 0.6708 | n/a |
| Candidate, assets disabled | 29 | 4 | 25 | 0.5126 | n/a |

### Excerpt audit

Counts include exact operations. An unsupported positive is an asserted match with a nonmatch or unknown reference. A copied excerpt can still support the wrong conclusion.

| Arm | Definite | Verbatim source field | Joined quote only | Missing excerpt | Positive decisions | Unsupported positives |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 0 | 0 | 0 | 0 | 0 | 0 |
| Original PR 40 | 1 | 1 | 0 | 0 | 1 | 1 |
| Candidate, assets disabled | 10 | 10 | 0 | 0 | 1 | 1 |
| Candidate, assets installed | 43 | 43 | 0 | 0 | 12 | 3 |

### Resource observations

| Arm | Bootstrap s | Classify s | Median batch s | p95 batch s | CPU s | Container s | Peak RSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 16.4596 | 0.0366 | 0.0183 | 0.0359 | 4.4040 | 69.3202 | 70.45 |
| Original PR 40 | 17.2984 | 0.0230 | 0.0113 | 0.0174 | 5.0715 | 67.5485 | 70.77 |
| Candidate, assets disabled | 2.3642 | 0.0242 | 0.0120 | 0.0228 | 1.3378 | 27.0321 | 41.61 |
| Candidate, assets installed | 3.7615 | 82.7409 | 41.3703 | 77.0356 | 42.9652 | 137.9366 | 840.96 |

## Historical unseen catalog panel

The panel has 390 semantic assessments across 26 objectives and 21 semantic catalogs. There are 29 additional assessments for explicit metadata operations. All four arms saw the same projected inputs in the same order.

This is the preregistered generalization gate. Evaluate the unrounded primary metric against 0.90. Any subsequent tuning that uses these outcomes requires a fresh unseen evaluation.

| Arm | Macro F1 | 95% interval | Positive F1 | Semantic correct | Exact correct | Contrasts correct |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 0.0055 | 0.0000–0.0179 | 0.0110 | 66/390 (0.1692) | 10/29 (0.3448) | 0/53 (0.0000) |
| Original PR 40 | 0.0055 | 0.0000–0.0179 | 0.0110 | 66/390 (0.1692) | 6/29 (0.2069) | 0/53 (0.0000) |
| Candidate, assets disabled | 0.1652 | 0.1270–0.2035 | 0.0000 | 102/390 (0.2615) | 29/29 (1.0000) | 2/53 (0.0377) |
| Candidate, assets installed | 0.7010 | 0.6466–0.7476 | 0.7518 | 243/390 (0.6231) | 29/29 (1.0000) | 23/53 (0.4340) |

### Locked diagnostics

| Reviewer check | Minimum | Main | Original PR 40 | Candidate, assets disabled | Candidate, assets installed |
| --- | --- | --- | --- | --- | --- |
| Worst objective F1 | 0.6000 | 0.0000 (miss) | 0.0000 (miss) | 0.0000 (miss) | 0.4040 (miss) |
| Precision of matches | 0.9500 | 0.2500 (miss) | 0.2000 (miss) | n/a | 0.8661 (miss) |
| Decidable coverage | 0.9000 | 0.0123 (miss) | 0.0154 (miss) | 0.1323 (miss) | 0.6492 (miss) |
| Decidable utility | 0.9000 | 0.0031 (miss) | 0.0031 (miss) | 0.1231 (miss) | 0.6092 (miss) |
| Paraphrase recall | 0.8000 | 0.0000 (miss) | 0.0000 (miss) | 0.0000 (miss) | 0.4688 (miss) |
| Appropriate abstention | 0.7500 | 1.0000 | 1.0000 | 0.9538 | 0.6923 (miss) |
| Designated negatives avoiding match | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Exact-mode accuracy | 1.0000 | 0.3448 (miss) | 0.2069 (miss) | 1.0000 | 1.0000 |

| Installed candidate | Count and rate | Wilson 95% interval |
| --- | --- | --- |
| Precision of matches | 97/112 (0.8661) | 0.7907–0.9171 |
| Recall of matches | 97/143 (0.6783) | 0.5980–0.7494 |
| Decidable coverage | 211/325 (0.6492) | 0.5959–0.6991 |
| Decidable utility | 198/325 (0.6092) | 0.5552–0.6607 |
| Correct abstention | 45/65 (0.6923) | 0.5720–0.7911 |
| Paraphrase recall | 30/64 (0.4688) | 0.3518–0.5893 |
| Designated negatives avoiding match | 3/3 (1.0000) | 0.4385–1.0000 |
| Exact-mode accuracy | 29/29 (1.0000) | 0.8830–1.0000 |

### Paired semantic differences

| Installed compared with | Corrected | Regressed | Both wrong | Macro F1 change | Paired 95% interval |
| --- | --- | --- | --- | --- | --- |
| Main | 198 | 21 | 126 | 0.6956 | 0.6395–0.7438 |
| Original PR 40 | 198 | 21 | 126 | 0.6956 | 0.6395–0.7438 |
| Candidate, assets disabled | 158 | 17 | 130 | 0.5358 | 0.4902–0.5774 |

### Excerpt audit

Counts include exact operations. An unsupported positive is an asserted match with a nonmatch or unknown reference. A copied excerpt can still support the wrong conclusion.

| Arm | Definite | Verbatim source field | Joined quote only | Missing excerpt | Positive decisions | Unsupported positives |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 15 | 15 | 0 | 0 | 15 | 4 |
| Original PR 40 | 12 | 12 | 0 | 0 | 12 | 5 |
| Candidate, assets disabled | 75 | 75 | 0 | 0 | 14 | 0 |
| Candidate, assets installed | 260 | 260 | 0 | 0 | 126 | 15 |

### Resource observations

| Arm | Bootstrap s | Classify s | Median batch s | p95 batch s | CPU s | Container s | Peak RSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 11.5507 | 0.1848 | 0.0197 | 0.0708 | 4.5658 | 34.8785 | 70.75 |
| Original PR 40 | 5.9042 | 0.1106 | 0.0138 | 0.0317 | 3.1707 | 20.6376 | 70.70 |
| Candidate, assets disabled | 0.9654 | 0.1624 | 0.0206 | 0.0422 | 1.0674 | 35.8503 | 42.09 |
| Candidate, assets installed | 1.9032 | 182.8778 | 26.5422 | 38.1118 | 141.5271 | 206.7097 | 888.57 |
