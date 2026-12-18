# Results from one frozen development trial

Semantic objective-balanced macro F1 was **0.4948**, which missed the preregistered 0.90 target. The 95% interval from 10,000 catalog resamples is [0.4225, 0.5660]. The exact decision value was 157622659/318558240.

Of 26 semantic objectives, 0 reached 0.90 and 22 fell below 0.60. The positive-class macro F1 was 0.3256. The pooled balanced F1 was 0.5127. Metadata operations contributed no semantic credit.

## Prespecified reviewer diagnostics

Fractions include two-sided Wilson 95% intervals. Decisions use unrounded values.

| Metric | Target | Observed | Status |
| --- | ---: | ---: | --- |
| Weakest semantic objective | ≥ 0.60 | 0.0909 | miss |
| Asserted match precision | ≥ 0.95 | 36/55 = 0.6545 [0.5225, 0.7664] | miss |
| Determinate coverage | ≥ 0.90 | 211/338 = 0.6243 [0.5715, 0.6742] | miss |
| Determinate utility | ≥ 0.90 | 156/338 = 0.4615 [0.4091, 0.5148] | miss |
| Paraphrase recall | ≥ 0.80 | 6/50 = 0.1200 [0.0562, 0.2380] | miss |
| Unknown recall | ≥ 0.75 | 40/52 = 0.7692 [0.6387, 0.8628] | pass |
| Generic controls avoiding false matches | ≥ 1.00 | 24/26 = 0.9231 [0.7586, 0.9786] | miss |
| Literal metadata accuracy | ≥ 1.00 | 120/120 = 1.0000 [0.9690, 1.0000] | pass |

## Confusion and coverage

| Semantic truth | Predicted match | Predicted nonmatch | Predicted unknown |
| --- | ---: | ---: | ---: |
| match | 36 | 41 | 73 |
| nonmatch | 14 | 120 | 54 |
| unknown | 5 | 7 | 40 |

| Semantic class | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| match | 36/55 = 0.6545 [0.5225, 0.7664] | 36/150 = 0.2400 [0.1787, 0.3143] | 0.3512 |
| nonmatch | 120/168 = 0.7143 [0.6418, 0.7772] | 120/188 = 0.6383 [0.5675, 0.7036] | 0.6742 |
| unknown | 40/167 = 0.2395 [0.1811, 0.3096] | 40/52 = 0.7692 [0.6387, 0.8628] | 0.3653 |

| Additional diagnostic | Observed |
| --- | ---: |
| Semantic accuracy including abstention | 196/390 = 0.5026 [0.4532, 0.5519] |
| Both objectives correct on opposite definite pairs | 13/78 = 0.1667 [0.1001, 0.2646] |
| All operations correct on contrasting cards | 18/102 = 0.1765 [0.1146, 0.2618] |
| Corrected claims | 11/25 = 0.4400 [0.2667, 0.6293] |
| Exact label | 60/60 = 1.0000 [0.9398, 1.0000] |
| Exact tag | 60/60 = 1.0000 [0.9398, 1.0000] |

No confidence field was supplied. Calibration metrics are undefined.

## Breakdowns

| Semantic subgroup | Accuracy | Pooled balanced F1 |
| --- | ---: | ---: |
| Characters 140–199 | 24/42 = 0.5714 [0.4221, 0.7088] | 0.4471 |
| Characters 200–299 | 140/258 = 0.5426 [0.4817, 0.6024] | 0.5409 |
| Characters 300–430 | 32/90 = 0.3556 [0.2644, 0.4585] | 0.4098 |
| Metadata absent | 148/270 = 0.5481 [0.4885, 0.6064] | 0.5559 |
| Metadata present | 48/120 = 0.4000 [0.3168, 0.4894] | 0.4056 |

| Primary annotation | Accuracy |
| --- | ---: |
| adjacent offering | 7/10 = 0.7000 [0.3968, 0.8922] |
| conflict | 8/12 = 0.6667 [0.3906, 0.8619] |
| corrected negative | 7/11 = 0.6364 [0.3538, 0.8483] |
| corrected positive | 4/14 = 0.2857 [0.1172, 0.5465] |
| different offering | 32/43 = 0.7442 [0.5976, 0.8507] |
| direct | 23/69 = 0.3333 [0.2335, 0.4507] |
| exact label | 60/60 = 1.0000 [0.9398, 1.0000] |
| exact tag | 60/60 = 1.0000 [0.9398, 1.0000] |
| excluded | 23/45 = 0.5111 [0.3700, 0.6504] |
| future only | 0/1 = 0.0000 [0.0000, 0.7935] |
| generic control | 23/26 = 0.8846 [0.7102, 0.9600] |
| incompatible condition | 12/24 = 0.5000 [0.3143, 0.6857] |
| missing condition | 11/17 = 0.6471 [0.4130, 0.8269] |
| paraphrase | 6/50 = 0.1200 [0.0562, 0.2380] |
| pending | 1/1 = 1.0000 [0.2065, 1.0000] |
| retired | 4/6 = 0.6667 [0.3000, 0.9032] |
| third party | 12/22 = 0.5455 [0.3466, 0.7308] |
| unrelated caveat | 3/17 = 0.1765 [0.0619, 0.4103] |
| unspecified | 20/22 = 0.9091 [0.7219, 0.9747] |

Per-task and domain scores, confusion tables, every missed judgment and support counts appear in the [original grading report](worker-r11/receipts/trial-001/report.json).

## Runtime and evidence

A single worker processed 510 assessments in 8 batches. It used 1320 model pairs, 2 pair cache hits and 81171 model tokens. The worker recorded 0 unavailable assessments. It used one logical CPU at niceness 12 with no external network route or generative provider.

Wall time was 315.436 s, including container startup and cleanup. The classification phase took 278.845 s. Worker CPU time was 172.192 s. Nearest-rank batch p95 was 58.055 s. Peak process resident memory was 1048.5 MiB.

The independent audit found a literal source excerpt for 343 of 343 definite judgments. Of 223 definite semantic verdicts with an excerpt, 67 were wrong. See the [stage and evidence analysis](ATTRIBUTION.md) for the distribution of errors. An excerpt may be insufficient to support the verdict. The original response, including method and evidence, is preserved.

## Interpretation

This panel measures classification of supplied observations against supplied subjects. It cannot establish browser completion, extraction quality on live pages, or overall Stage 4 readiness. The study was authored and adjudicated by a single evaluator. The intervals describe variation within this fictional panel. Repeated assessments of one card are dependent.

## SHA-256 commitments

| Artifact | Digest |
| --- | --- |
| Manifest | `c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205` |
| Protocol | `2f0c69c63d605bf5fd7710e33a592cf8618ccee725684f384ebc748cfa8feb96` |
| Worker | `4589fa57ce14a5bff1b3961b3f2f626a3c2268ab49c710c1f589aa0538736b7a` |
| Projection | `450750c031237d297d291d19478d8991b58ae36ec1882e55df46d117a696cce1` |
| Trial start | `303b04cddf281e0bc7061386bcd444d8ad9859b0b429ae331a394e8c42c45364` |
| Trial finish | `2011a7aec742d1df9a5224465ba4d5e17c38eb021cb554a7ee707947c8daed46` |
| Raw result | `082121defd98ffd2b6253ad44309e9d484e0765dc95f7de6612947d273c16a62` |
| Predictions | `e83e067faa5c452ca8c2d740d88e36f8f16dd3854def5e854006ead26f261dea` |
| Grade | `f6e7c888bc2159e5d9faeaf7fe81395d8e233c7e33d4e72246fe08da6f0a7a0e` |
