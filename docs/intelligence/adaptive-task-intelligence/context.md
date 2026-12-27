# What did additional interpretation buy?

## Application measurements

Three new diagnostic panels commissioned for this phase were inaccessible to the implementer before freezing the corresponding prediction path. The material is now public development data, permanently ineligible for independent release claims or fitting. The [examples](../../../scripts/adbot_gym4/adaptive/public/) are synthetic, English and model-authored. Authors did not see application judgments. A different reader received only the original request, subject and attributed passages, with opaque IDs in a separate shuffle. The [projection and agreement checks](results/adjudication/agreement.json) also verify full input equality. On the first panel these readers agreed on 321/324 labels and 286/324 exact evidence sets with label. Both later panels had 120/120 agreement on both measures. They share model lineage and conventions. Agreement is no substitute for human ground truth. The first author's keys stand without changes.

| Panel and snapshot | Domains | Correct labels, D / E / F | Correct and evidenced, D / E / F | Wrong abstentions F | Errors F | Macro F1 F, 95% domain bootstrap |
|---|---:|---:|---:|---:|---:|---|
| [Initial challenge](results/adjudication/p3-frozen/report.json) | 27 | 108 / 108 / 108 of 324 | 12 / 12 / 12 | 212/216 | 4 | .1732 [.1667, .1859] |
| [Same challenge after changes](results/adjudication/p3-revisit/report.json) | same | 109 / 109 / 109 of 324 | 5 / 45 / 45 | 215/216 | 0 | .1732 [.1667, .1859] |
| [New multiple-premise questions](results/adjudication/p3-new/report.json) | 12 | 40 / 40 / 40 of 120 | 4 / 10 / 10 | 80/80 | 0 | .1667 [.1505, .1818] |
| [New directory objectives](results/adjudication/p3-catalog/report.json) | 15 | 39 / 39 / 39 of 120 | 1 / 1 / 1 | 79/80 | 2 | .1646 [.1396, .1905] |

All panels have equal class totals. The first measurement prompted direct question handling and contextual evidence analysis. Its repeat is a development comparison only. For the new directory set, the other error was on an unknown reference. The 39 correct labels were all abstentions. Zero candidate matches means precision and unsupported acceptance are **unverified** there. Across the four rows both readers were wrong on 312/324, 279/324, 110/120 and 119/120 strict judgments. The same wrong label occurred 212, 215, 80 and 79 times. Including the critic corrected 0, 40, 6 and 0 exact evidence decisions, lost none, and changed no labels. Additional counterfactual computation produced no further improvement. The 538, 475, 179 and 306 logic checks generated just 1, 1, 0 and 0 text or boundary controls because decisive witnesses were scarce. No false objection to a correct positive was recorded. With so few positives this cannot establish a low false objection rate.

Zero of the 108, 42 and 45 directional pairs passed, including the repeat of the first set. Of 54 invariant pairs, 1 then 6 passed. Zero of 18 and 15 passed on the later sets. Both sides need the exact citation indices. On the directory set every domain failed to produce an evidenced positive, even though all available passages were supplied. The limitation concerns interpretation of predicates, attribution and bridging inferences. The experiment bypasses website discovery and cannot measure it. More sampling of the same text cannot fix those failures. Subject, passage and source boundaries must survive any new interpretation method.

## Local inference controls

The first [method](../../../scripts/adbot_gym4/adaptive/studies/context/protocol.md) and the [directory extension](../../../scripts/adbot_gym4/adaptive/studies/context/catalog.md) keep the app runs separate from three CPU cross-encoders. Each receives the request and directly attributed evidence. The next view reformulates the query as a declarative hypothesis. The marginal view checks individual passages and leave-one-out variants, suppresses explicit disagreement and identifies citations whose removal changes the interpretation. These are diagnostic classification proposals. No component can authorize a browser action or publication from a class probability.

| Set | Model | Original, exact evidence | Statement, exact evidence | Marginal, exact evidence | Marginal label F1 | Unsupported marginal matches |
|---|---|---:|---:|---:|---:|---:|
| Public 48 | xsmall | 25 | 32 | 33 | .703 | 3/24 |
| | base | 25 | 32 | 33 | .716 | 5/25 |
| | large | 21 | 26 | 25 | .537 | 14/33 |
| Development 324 | xsmall | 122 | 136 | 144 | .525 | 25/65 |
| | base | 138 | 148 | 154 | .565 | 37/84 |
| | large | 105 | 105 | 103 | .342 | 56/85 |
| New questions 120 | xsmall | 33 | 30 | 34 | .371 | 9/13 |
| | base | 34 | 32 | 35 | .419 | 15/21 |
| | large | 31 | 27 | 27 | .221 | 10/12 |
| New directory 120 | xsmall | 44 | 51 | 51 | .545 | 5/19 |
| | base | 54 | 50 | 47 | .545 | 30/47 |
| | large | 40 | 43 | 41 | .361 | 22/38 |

The three joint views are charged to every comparison. Equal scores can hide transitions in both directions. On directory objectives the base encoder with the original request had 70/120 labels correct but just 54/120 with exact citations, 27 unsupported acceptances among 47, and 9/45 correctly evidenced directional pairs. Its extra context reduced exact recognition on this panel. On the xsmall encoder the changes helped evidence selection but still left 5/19 acceptances unsupported, 33 wrong abstentions and 8/45 directional pairs. No single configuration dominates. No threshold chosen on these panels, no fitting on application examples and no automatic model promotion.

Temperature scaling used a distinct public calibration set of 160. Only complete statement distributions entered the confidence analysis. Ten equal-width ECE bins, multiclass sum-of-squares Brier score, and a 41-point grid for minimum calibration log loss. Top-label accuracy is unchanged. On the new directory set the ECEs fell from .298, .381, .343 to .102, .145, .188. Brier fell from .706, .774, .863 to .590, .565, .669. **None** retained any of the 120 statement predictions at .97 after rescaling. This is not a viable filter. On the new factual questions the base encoder's ECE remained .225 after rescaling. Distributions from missing contexts are excluded from reliability estimates but all items remain in the accuracy denominator. [Results](results/adjudication/models/) include per-domain confusion, risk by retained fraction, coverage, changes and exact metadata. Source files and predictions replayed byte-for-byte through the host joins.

## Costs and licences

| Model | Pinned revision | Graph bytes | Load s | CPU / wall s | p50 / p95 ms | Peak KiB |
|---|---|---:|---:|---:|---:|---:|
| [xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall) | `a150876415327c80daeff35ca6f68f5ed8cf5c24` | 87,377,068 | 5.4 | 27.2 / 35.1 | 191 / 626 | 475,220 |
| [base](https://huggingface.co/cross-encoder/nli-deberta-v3-base) | `6c749ce3425cd33b46d187e45b92bbf96ee12ec7` | 244,422,412 | 6.4 | 61.3 / 82.0 | 547 / 1,486 | 843,452 |
| [large](https://huggingface.co/MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli) | `b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7` | 642,587,601 | 18.5 | 187.4 / 242.1 | 1,631 / 4,191 | 1,425,148 |

These are the complete directory runs, one CPU thread each under concurrent work. Load measures session creation after the asset check. Process time includes loading. Wall measurements include local CPU contention. Each saw 506 premise–hypothesis pairs, 122 batches, 23,744 input tokens before padding and 29,058 padded. No generated tokens. The isolated process enforces a 4 GB address space, a 180 s per-item alarm and bounded batches. The AVX2 checkpoint cards for xsmall and base indicate Apache-2.0, using the same 8,656,624-byte tokenizer. The large model card indicates MIT and uses an 8,648,889-byte tokenizer. Its training mix includes ANLI with noncommercial data terms. Keep this research comparison out of production pending independent licence and provenance review. These model tags are not legal clearance of training corpora. Model and tokenizer hashes are [pinned together](../../../scripts/adbot_gym4/adaptive/studies/context/assets.py). There are no new mandatory model dependencies. No remote or billable inference took place. Electricity and host amortization were not measured.

## Independent local language control

For the second panel only, we also ran the same one-pass direct task as the baseline on [Qwen3 4B Instruct 2507](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) Q4_K_M through llama.cpp on two CPU threads. No earlier verdict, demonstrations or tools. The recorded [decision log](results/adjudication/models/qwen-renewal.jsonl) and [grading](results/adjudication/models/qwen-renewal.json) include 120 calls with usage, 21,434 prompt tokens and 2,299 completion tokens. Cold start 31.0 s, median 12.10 s, p95 26.60 s and 1,695.69 s for the process under contention. There was no billed inference. The Apache-2.0 checkpoint remains outside the repository.

The model got 62/120 classes right with macro F1 .4876, domain bootstrap [.4235, .5546]. Forty-six had exact citations and label. It correctly addressed both sides of 5/42 directional and 3/18 invariant pairs. It incorrectly abstained on 5/80 determinate items, misclassified 23/40 positives as negative and treated 26/40 insufficient cases as negative. It accepted 18 and failed the exact evidence standard on five of those. The model filled many gaps with unsupported exclusions. A decrease in abstention would mask this error if measured alone.
