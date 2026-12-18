# Offline catalog semantics study

This is a development experiment on the independently authored calibration panel. It covers 96 semantic assessments across eight objectives, with 34 matches, 41 nonmatches and 21 unknowns. Another 25 literal label or tag assessments belong to deterministic field checks and were excluded here. The 13 supplementary category probes receive no weight in these metrics. No acceptance or reserve panel was accessed. No cloud inference, text generation, browser fixture or customer site was used.

## Findings

The best practical pair in this comparison uses ModernBERT-large to score membership and a three-way DeBERTa-xsmall model to flag uncertain evidence. The measured outcome **falls short** of the requested generalization gates. No model here should be a standalone completion verifier.

| Leave-one-development-objective-out predictor | Objective macro F1 | Lowest F1 | Match precision | Coverage | Decidable utility | Unknown recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ModernBERT-large, two entailment scores | .7853 | .6477 | .8286 | .9333 | .8400 | .2381 |
| Plus four DeBERTa-xsmall uncertainty scores | .8261 | .7083 | .8529 | .8933 | .8267 | .6190 |

Both variants compare models on the same projected inputs. The second variant reduced false match assignments from six to five, preserved 29 correct matches, and correctly abstained on 13 of 21 unknowns instead of five. Correct decisions among 75 decidable assessments dropped from 63 to 62. Improved abstention has a coverage cost. These estimates are exploratory because variant selection used this panel.

Use the original observed description as the premise. For a standalone category probe the premise is “This is {article} {category}.” Normalize the objective subject by Unicode case folding and collapsing whitespace. The singularizer in replay.py inflects only the last word. It chooses an article from the initial vowel, which is a rough English heuristic.

| Model | Probe | Hypothesis | Used outputs |
| --- | --- | --- | --- |
| modernlarge | example | This is an example of {subject}. | entailment |
| modernlarge | direct | This offering is {article} {singular}. | entailment |
| debx | role | This listing is for {article} {singular} itself. | neutral and contradiction |
| debx | related | This is related to {subject}. | neutral and contradiction |

The exact scores for every case appear in modernlarge.json and debx.json. Subject text and category names have no coefficients in the calibration model. For each left-out objective, calibrate.py fits a class-balanced multinomial logistic model on the other seven after training-only standardization. Its fixed penalty is .045. Predictions are the highest-scoring class. The scores are model outputs and do not measure calibrated probabilities of real-world correctness.

| DeBERTa probe | Median nonmatch | Median unknown | Median match | AUC for the indicated ordering |
| --- | ---: | ---: | ---: | ---: |
| Role neutral | .037 | .621 | .558 | .790 unknown over nonmatch |
| Related neutral | .104 | .949 | .156 | .791 unknown over nonmatch |
| Role contradiction | .960 | .283 | .181 | .793 nonmatch over unknown |
| Related contradiction | .017 | .012 | .005 | .541 nonmatch over unknown |

Use the uncertainty probes to guide abstention when primary evidence is weak. A specific incompatible offering or an explicit, current exclusion supports nonmatch. Missing qualifying details, inconsistent direct claims and marketing language call for unknown. The neutral role signal is often high on true positives. It reaches .95 on the original category-only positive probe. A hard veto based on that signal alone would be unsound. Separate relationship, scope, denial and contradiction checks remain necessary, particularly on accessories, integrations and products for building a different product.

## Candidate comparison

scores.json contains raw development and category-only probe scores by ID for the completed membership-oriented variants. comparison.json reports diagnostics per score vector. AUC ranks 34 positives against 41 negatives, PU ranks positives against unknowns, and UN ranks unknowns against negatives. Ties receive half credit. The low-overlap positive proxy includes 16 positives sharing fewer than half their case-folded word types with the subject after stripping final s characters. This proxy is separate from human-annotated paraphrase strata. Macro is the mean over objectives of the mean F1 for match and nonmatch. Unknowns can generate false positives and abstentions on decidable cases generate false negatives. Coverage counts definite verdicts on decidable rows. Utility counts correct definite verdicts on those rows. The single-score diagnostics use the same .8 match and .2 nonmatch cutoffs on every model, including uncalibrated cosine and ranking scores. Those cutoffs are arbitrary probes. For calibration use the separate cross-fitted results above.

| Method | Development binary AUC | Standalone peak MiB |
| --- | ---: | ---: |
| Inflected lexical overlap | .401 | 82.8 |
| Open English Wordnet expanded overlap | .458 | 82.8 |
| all-MiniLM-L6-v2 cosine | .530 | 102.4 |
| all-mpnet-base-v2 cosine | .598 | 208.7 |
| GTE ModernBERT reranking | .775 | 289.1 |
| Qwen3-Reranker 0.6B fixed binary graph, offer | .719 | 851.7 |
| ModernBERT-base, is | .844 | 281.1 |
| ModernBERT-large, example | .922 | 550.3 |
| ModernBERT-large, direct | .939 | 550.3 |
| BGE-m3 zero-shot, example | .947 | 1145.3 |
| DeBERTa v3 base zero-shot v2, example | .956 | 1425.9 |

The final row ranks well but leaves little memory for browser and worker execution under a 2 GiB limit. Its two primary signals reached only .7258 macro F1 under the same cross-fit, or .8260 with the four uncertainty probes at .821 precision. ModernBERT-large scored .935 for the observed category against the original objective, at most .012 for four unrelated categories, and at most .061 for the three alternative-objective controls under the example template. However, several related-product labels also scored above .87. A high similarity score cannot resolve those relationships by itself.

Wordnet definition expansion recovered the category equivalence but promoted related accessories equally. The benchmark used the 2026 edition of Open English Wordnet, developed by the Open English Wordnet team from Princeton WordNet under the WordNet license and CC BY 4.0. No lexical data or weights are redistributed here. Qwen used only the two final no/yes logits, with a graph of standard ONNX operations, no external data, and no token generation. The output order agreed with the tied embeddings and official no/yes token IDs 2152 and 9693. Extended Qwen and framing sweeps were stopped after six and eight completed variants respectively. Only completed membership-oriented scores are included.

## Reproduce the retained pair

Use CPython 3.12 on Linux x86-64. Run these commands from the directory containing this file. Replace the development file location as needed. Installation requires network access to the package index and the pinned public model artifacts. The replay and calibration commands use local files only.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python install.py modernlarge --assets ./models
.venv/bin/python install.py debx --assets ./models
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python projection.py ../../calibration/development.json > projection-check.json
cmp inputs.json projection-check.json
.venv/bin/python replay.py modernlarge --assets ./models > fresh-modernlarge.json
.venv/bin/python replay.py debx --assets ./models > fresh-debx.json
.venv/bin/python calibrate.py ../../calibration/development.json > fresh-calibration.json
```

The projection and calibration scripts pin the development SHA-256. Replay sees only the answer-free inputs.json projection. Compare the output arrays in the fresh JSON files with those in modernlarge.json and debx.json. Calibration consumes the saved score files. A separate local replay reproduced all classifier probabilities exactly on this machine. Floating-point differences may occur on other CPUs. The broader sweep is a diagnostic archive. The portable scripts reproduce the two retained variants.

The worker used one ONNX CPU thread, one example per inference, a 160-token cap for the retained pair and no CPU arena or memory pattern reuse. Dynamic quantization can make batched scores depend on neighboring inputs. The timing samples include 109 rows per hypothesis and exclude startup. ModernBERT-large example and direct median wall times were 124.1 and 98.4 ms with p95 204.4 and 186.7 ms. DeBERTa role and related medians were 44.0 and 29.6 ms with p95 226.3 and 104.4 ms. The shared four-core environment had concurrent work. Peak RSS is per standalone process, measured with Linux getrusage. Combined production worker memory, cost under concurrency and absolute latency remain unverified. Use worker-only lazy loading and a bounded task-scoped cache if these resources are integrated. Keep installed asset inference separate from cloud and generative accounting.
