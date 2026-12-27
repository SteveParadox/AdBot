# Signed citations improved paired accuracy but produced many false acceptances

The compact arm gave a valid decision for all 298 public cases. It supplied the right label and exactly the required references in **24 of 48 phase2 cases** and **97 of 250 language cases**. It accepted many unsupported candidates. The results do not justify deploying this decision rule.

## All compact decisions

| Public sample | Correct label | Correct label and exact evidence | Macro F1 | Contradiction F1 | Citation precision | Unsupported acceptances |
|---|---:|---:|---:|---:|---:|---:|
| phase2 | 33/48 | 24/48 | 0.677444 | 0.777778 | 40/62 | 11/23 |
| language | 130/250 | 97/250 | 0.482270 | 0.549451 | 171/347 | 103/157 |

The language errors include 40 contradicted cases and 43 unknown cases called matches. Another 20 accepted candidates had the right class but incorrect or incomplete references. Of 78 unknown cases, only 17 were classified as unknown and only 9 also had exact references. The model flagged a conflict and cited the exact reference set in 3 of 9 conflicts. The public annotations cannot validate which sign belongs to each reference.

The language sample contained 50 counterfactual and 50 paraphrase groups. Only 9 and 8 groups respectively had every decision correct with exact evidence. On the same sample, the model achieved 24/69 for attribution and 91/240 for multi-passage evidence. A valid output format left substantial semantic and citation errors.

## Paired comparison

The time limit allowed 116 attempts with the existing direct JSON control in a seeded random order. Only matching positions are compared below. A gain means the compact answer alone had the correct class and exact references. A loss means the direct answer alone did.

| Paired sample | Direct | Compact | Gained / lost | Net change | 95% domain bootstrap interval | Macro F1 change |
|---|---:|---:|---:|---:|---:|---:|
| phase2, 4 domains | 11/25 | 16/25 | 7 / 2 | +20.00 pp | 0.00 to +50.00 pp | +0.452838 |
| language, 27 domains | 24/91 | 38/91 | 24 / 10 | +15.38 pp | +3.61 to +26.74 pp | +0.228709 |

The final language control call hit the overall time limit. It remains in the denominator as an error. Even granting it full credit would leave the observed language difference at 13/91, or +14.29 percentage points. The intervals use 2,000 paired domain resamples and are descriptive. The phase2 comparison covers just four domains, and the timed prefix may be unrepresentative.

The main change was the model's tendency to accept. On the 91 paired language cases, direct returned 11 matches and compact returned 56. Correctly supported matches rose from 4/30 to 21/30, but correctly evidenced nonmatches fell from 18/26 to 11/26. The score on annotated hard negatives fell from 17/24 to 10/24. Unsupported acceptances rose in count from 7 to 35. Improving the average score did not resolve this risk.

The direct helper already requests a strict JSON schema. The compact arm changes the output grammar, four-way decision instruction, organization of input and available passage metadata together. It distinguishes a conflict from missing proof. The paired effect cannot be attributed to decoding alone or used as evidence about internal reasoning.

## Run record

* The initial process stopped on a shared memory controller OOM event after 187 primary rows. It yielded 33 correct labels and 24 exact evidence decisions on 48 phase2 cases, plus 75 and 61 on 139 language cases. The separate follow-up yielded 55 correct labels and 36 exact evidence decisions on the remaining 111 language cases. These file-order segments have different cases. The follow-up started with 2,173 MiB used out of 32,768 MiB and recorded no further OOM increase. Every initial result was preserved. No failed call was retried.
* The two one-thread launches used the same pinned Qwen3-4B-Instruct-2507 Q4_K_M, seed 700419, CPU-only llama.cpp build a7309679f and nice 15. Cold starts took 26.707 and 29.224 seconds. The follow-up child used 5,052.910 CPU seconds and peaked at 5,466,652 KiB RSS. The memory stop prevented collection of first-process CPU and peak RSS. Wall time including the pause was 12,046.018 seconds.
* Compact took 6,778.449 seconds across 298 calls, with 124,024 prompt and 1,644 completion tokens. Median and 95th percentile latency were 17.20 and 27.16 seconds on phase2 and 22.01 and 37.01 seconds on language. Direct took 2,967.803 seconds across 116 attempts. The 115 completed controls reported 22,297 prompt and 2,588 completion tokens. The two arms ran under different loads.
* Across both arms the maxima per input were two calls and 107.901 seconds. Fully reported cases used at most 813 tokens. Charging the entire 8,192-token context to the timed-out call gives a conservative overall bound of 8,632 tokens per case.
* The combined prediction SHA-256 was `99a1c9381d69fdcc6d4dd72f51699aaef1895cfce5ad55cfd66a892a95bae4a3` before key access. The frozen replay reproduced all host scores. An independent count of the exact label and reference sets agreed on both full samples and both paired subsets. See [scores.json](complete/scores.json) for the complete metrics and [README.md](README.md) for commands and limitations.
