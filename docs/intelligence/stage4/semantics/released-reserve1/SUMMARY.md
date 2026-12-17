# First reserve classification comparison

The installed v2.3 candidate missed the locked semantic gate of 0.90. Its objective-balanced macro F1 was 0.8263 with a catalog bootstrap interval of 0.7868–0.8681.

All five configurations evaluated the same 309 assessments across 236 distinct records, 23 user objectives and 18 domains. A repeated record under a different request is a contrast. The 1,545 decisions represent five trials of one panel. Each trial contains 284 semantic assessments and 25 explicit metadata checks. The caller supplied the requested subject and applicable constraints. This is a component test.

## Primary scores

| Arm | Macro F1 | Bootstrap 95% | Positive F1 | Semantic correct | Exact correct | Semantic contrasts | All contrasts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 0.0000 | 0.0000–0.0000 | 0.0000 | 49/284 (0.1725) | 7/25 (0.2800) | 0/24 (0.0000) | 0/34 (0.0000) |
| Original PR 40 | 0.0000 | 0.0000–0.0000 | 0.0000 | 49/284 (0.1725) | 7/25 (0.2800) | 0/24 (0.0000) | 0/34 (0.0000) |
| Predecessor installed | 0.7154 | 0.6595–0.7675 | 0.7770 | 186/284 (0.6549) | 25/25 (1.0000) | 10/24 (0.4167) | 14/34 (0.4118) |
| v2.3 disabled | 0.1988 | 0.1510–0.2482 | 0.0000 | 81/284 (0.2852) | 25/25 (1.0000) | 0/24 (0.0000) | 1/34 (0.0294) |
| v2.3 installed | 0.8263 | 0.7868–0.8681 | 0.8365 | 227/284 (0.7993) | 25/25 (1.0000) | 13/24 (0.5417) | 23/34 (0.6765) |

## Preregistered diagnostics

| Reviewer diagnostic | Minimum | Main | Original PR 40 | Predecessor installed | v2.3 disabled | v2.3 installed |
| --- | --- | --- | --- | --- | --- | --- |
| Worst objective F1 | 0.6000 | 0.0000 (miss) | 0.0000 (miss) | 0.3333 (miss) | 0.0000 (miss) | 0.6190 |
| Precision of matches | 0.9500 | 0.0000 (miss) | 0.0000 (miss) | 0.8636 (miss) | n/a | 0.8318 (miss) |
| Decidable coverage | 0.9000 | 0.0128 (miss) | 0.0085 (miss) | 0.6809 (miss) | 0.1362 (miss) | 0.8979 (miss) |
| Decidable utility | 0.9000 | 0.0000 (miss) | 0.0000 (miss) | 0.6298 (miss) | 0.1362 (miss) | 0.8085 (miss) |
| Paraphrase recall | 0.8000 | 0.0000 (miss) | 0.0000 (miss) | 0.4762 (miss) | 0.0000 (miss) | 0.7143 (miss) |
| Appropriate abstention | 0.7500 | 1.0000 | 1.0000 | 0.7755 | 1.0000 | 0.7551 |
| Designated negatives avoiding match | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Exact-mode accuracy | 1.0000 | 0.2800 (miss) | 0.2800 (miss) | 1.0000 | 1.0000 | 1.0000 |

Counts below the two thresholds refer to individual semantic objectives. No credit is awarded for abstaining on a decidable generic control. The separate false-match check counts only unjustified positive decisions.

| Arm | Worst < .60 | Below .90 | Generic rejected | Generic abstentions | Generic matched | Legacy fallback |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 21 | 21 | 0 | 4 | 0 | 271 |
| Original PR 40 | 21 | 21 | 0 | 4 | 0 | 0 |
| Predecessor installed | 3 | 20 | 4 | 0 | 0 | n/a |
| v2.3 disabled | 21 | 21 | 0 | 4 | 0 | n/a |
| v2.3 installed | 0 | 14 | 4 | 0 | 0 | n/a |

## Precision, coverage and abstention

| v2.3 installed | Count and rate | Wilson 95% |
| --- | --- | --- |
| Semantic accuracy | 227/284 (0.7993) | 0.7489–0.8417 |
| Match precision | 89/107 (0.8318) | 0.7497–0.8909 |
| Match recall | 89/105 (0.8476) | 0.7667–0.9040 |
| Coverage | 211/235 (0.8979) | 0.8525–0.9304 |
| Utility | 190/235 (0.8085) | 0.7534–0.8537 |
| Paraphrase recall | 30/42 (0.7143) | 0.5643–0.8283 |
| Correct abstention | 37/49 (0.7551) | 0.6191–0.8540 |
| Designated negatives avoiding a match | 4/4 (1.0000) | 0.5101–1.0000 |
| Exact operations | 25/25 (1.0000) | 0.8668–1.0000 |
| Semantic contrasts | 13/24 (0.5417) | 0.3507–0.7211 |

| Predecessor installed | Count and rate | Wilson 95% |
| --- | --- | --- |
| Semantic accuracy | 186/284 (0.6549) | 0.5979–0.7078 |
| Match precision | 76/88 (0.8636) | 0.7766–0.9202 |
| Match recall | 76/105 (0.7238) | 0.6315–0.8003 |
| Coverage | 160/235 (0.6809) | 0.6188–0.7371 |
| Utility | 148/235 (0.6298) | 0.5664–0.6890 |
| Paraphrase recall | 20/42 (0.4762) | 0.3336–0.6228 |
| Correct abstention | 38/49 (0.7755) | 0.6412–0.8698 |
| Designated negatives avoiding a match | 4/4 (1.0000) | 0.5101–1.0000 |
| Exact operations | 25/25 (1.0000) | 0.8668–1.0000 |
| Semantic contrasts | 10/24 (0.4167) | 0.2447–0.6117 |

## Semantic error profile

Missed examples are decidable records left unanswered. False decisions reverse the intended class. Unsupported decisions assert either answer despite unresolved evidence.

| Arm | Missed positive | Missed negative | False positive | False negative | Unsupported positive | Unsupported negative |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 105 | 127 | 3 | 0 | 0 | 0 |
| Original PR 40 | 105 | 128 | 2 | 0 | 0 | 0 |
| Predecessor installed | 27 | 48 | 10 | 2 | 2 | 9 |
| v2.3 disabled | 105 | 98 | 0 | 0 | 0 | 0 |
| v2.3 installed | 10 | 14 | 15 | 6 | 3 | 9 |

## Installed candidate against each comparator

| Comparator | F1 change | Paired bootstrap 95% | Corrected | Regressed | Both wrong | New wrong matches | Earlier wrong matches no longer issued |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 0.8263 | 0.7868–0.8681 | 190 | 12 | 45 | 18 | 3 |
| Original PR 40 | 0.8263 | 0.7868–0.8681 | 190 | 12 | 45 | 18 | 2 |
| Predecessor installed | 0.1108 | 0.0578–0.1706 | 56 | 15 | 42 | 10 | 4 |
| v2.3 disabled | 0.6275 | 0.5767–0.6759 | 158 | 12 | 45 | 18 | 0 |

## Verbatim evidence

These counts include exact operations. Copying source language can still lead to a wrong decision. A wrong positive includes both a false match and a match asserted despite insufficient evidence.

| Arm | Definite | Source field | Joined only | No quote | All positive | Wrong positive |
| --- | --- | --- | --- | --- | --- | --- |
| Main | 11 | 11 | 0 | 0 | 11 | 4 |
| Original PR 40 | 10 | 10 | 0 | 0 | 10 | 3 |
| Predecessor installed | 196 | 196 | 0 | 0 | 103 | 12 |
| v2.3 disabled | 57 | 57 | 0 | 0 | 15 | 0 |
| v2.3 installed | 248 | 248 | 0 | 0 | 122 | 18 |

## Resource measurements

Every arm used a separate network-isolated container, one logical CPU and a hard 2 GiB per-process virtual address-space limit. The local Docker daemon does not enforce aggregate cgroup quotas. Elapsed time includes Docker VFS overhead. Single trials and short final batches limit timing comparisons. No remote generation or cloud token use occurred.

| Arm | Load s | Classification s | Batch median s | Batch p95 s | Process CPU s | Elapsed s | Peak RSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 2.6408 | 0.0530 | 0.0097 | 0.0159 | 2.4457 | 17.7525 | 70.52 |
| Original PR 40 | 3.7410 | 0.0627 | 0.0121 | 0.0178 | 2.9296 | 21.2485 | 70.53 |
| Predecessor installed | 1.8980 | 144.9274 | 28.3042 | 40.0535 | 90.8619 | 174.8317 | 889.43 |
| v2.3 disabled | 1.3725 | 0.4630 | 0.0930 | 0.1497 | 1.2198 | 33.1410 | 42.29 |
| v2.3 installed | 1.4737 | 180.2420 | 38.5134 | 45.4331 | 136.5642 | 218.2117 | 889.55 |

## Statistical limits

The catalog bootstrap resamples full catalogs with replacement for 10,000 draws at seed 970121. Wilson intervals describe proportions for these authored English examples. One panel cannot establish the probability of errors on the open web. This exercise does not measure navigation, extraction or verified objective completion. The same panel cannot support a new unseen claim after disclosure or tuning.
