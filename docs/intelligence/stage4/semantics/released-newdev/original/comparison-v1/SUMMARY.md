# Private intermediate validation

The panel comprises 391 semantic decisions over 32 objectives in 18 authored catalogs and 50 exact decisions over four literal objectives. There are 217 distinct records. The authorship was independent of candidate implementation. Overlap with separately withheld material has not been checked. This is development evidence only.

Reference commit `e0d4ba46899748af7e03f64b48e8b8b82b8e7f95`  
Candidate commit `3853595e377eab3e09cdc78f741ee476cfa2bc43`

| Measurement | Reference | Candidate |
|---|---|---|
| Primary semantic macro F1 | 0.8294 [0.7674, 0.8811] | 0.7574 [0.6953, 0.8186] |
| Objective mean positive F1 | 0.8337 | 0.7055 |
| Per-objective min / median / max | 0.1250 / 0.8624 / 1.0000, ≥0.90 in 13 | 0.1250 / 0.8189 / 1.0000, ≥0.90 in 6 |
| Per-domain min / median / max | 0.4931 / 0.8558 / 0.9643, ≥0.90 in 5 | 0.4931 / 0.7931 / 0.9643, ≥0.90 in 2 |
| Domain mean of objective means | 0.8319 | 0.7620 |
| Semantic accuracy | 310/391 0.7928 [0.7499, 0.8301] | 292/391 0.7468 [0.7014, 0.7874] |
| Predicted matches correct | 105/124 0.8468 [0.7731, 0.8997] | 88/107 0.8224 [0.7392, 0.8833] |
| Positive recall | 105/121 0.8678 [0.7960, 0.9169] | 88/121 0.7273 [0.6418, 0.7987] |
| Nonmatch precision | 174/199 0.8744 [0.8211, 0.9134] | 170/197 0.8629 [0.8079, 0.9041] |
| Nonmatch recall | 174/216 0.8056 [0.7476, 0.8528] | 170/216 0.7870 [0.7277, 0.8364] |
| Decidable coverage | 300/337 0.8902 [0.8523, 0.9193] | 284/337 0.8427 [0.8000, 0.8777] |
| Decidable utility | 279/337 0.8279 [0.7840, 0.8644] | 258/337 0.7656 [0.7175, 0.8077] |
| Unresolved correctly abstained | 31/54 0.5741 [0.4416, 0.6967] | 34/54 0.6296 [0.4963, 0.7458] |
| Paraphrase recall | 36/44 0.8182 [0.6804, 0.9049] | 27/44 0.6136 [0.4662, 0.7428] |
| No shared content token paraphrase recall | 25/29 0.8621 [0.6944, 0.9450] | 18/29 0.6207 [0.4400, 0.7731] |
| Matched clear generic negatives | 0/32 | 0/32 |
| Contrasting pairs both correct | 51/70 0.7286 [0.6146, 0.8188] | 39/70 0.5571 [0.4408, 0.6675] |
| Overlapping positives both correct | 14/18 0.7778 [0.5479, 0.9100] | 10/18 0.5556 [0.3372, 0.7544] |
| Exact category labels | 25/25 1.0000 [0.8668, 1.0000] | 25/25 1.0000 [0.8668, 1.0000] |
| Exact tags | 25/25 1.0000 [0.8668, 1.0000] | 25/25 1.0000 [0.8668, 1.0000] |
| Actual by predicted counts | 105, 5, 11 / 16, 174, 26 / 3, 20, 31 | 88, 11, 22 / 15, 170, 31 / 4, 16, 34 |
| Container / inference / process CPU | 276.9 s / 244.8 s / 204.2 s | 201.9 s / 170.8 s / 142.7 s |
| Peak process memory MiB | 874.2 | 857.1 |

The change in macro F1 is -0.0721 with paired 95% interval [-0.1278, -0.0181]. Across objectives 4 improved, 14 fell and 14 tied. Across domains 3 improved, 9 fell and 6 tied. On semantic decisions the candidate corrected 13 errors and introduced 31. Both revisions were correct on 279 and incorrect on 68.

Both confusion matrix axes use match, nonmatch, unknown in that order. Each slash separates one truth row. Objective F1 averages the match and nonmatch scores and gives every objective equal weight. A domain score averages the objectives in that catalog. Whole-catalog resampling keeps paired cases together, with 10,000 draws and seed 970121. The intervals for proportions use the Wilson method. These authored and dependent cases do not estimate population performance or real-world error rates.

The two observed containers had no network route. Three read-only binds exposed only the frozen application export, worker and verified local semantic assets. No external inference was authorized. CPU affinity and hard process limits are recorded in the worker receipts. Docker resource requests alone do not establish effective nested cgroup enforcement.
