# Data and fitting record

No external training corpus, weights, gradients, prompts, examples from live users or private panel files were added to the application. The evaluation branch contains the small learned readout coefficients as JSON. There is no inference client or skill registry entry pointing to these coefficients. The ONNX encoders remain frozen. Fine-tuning a transformer on these label distributions is deferred. Full descriptions can be about several entities, and a stronger sentence classifier cannot recover a missing role or property. The independent results argue for adjudicated relation and span labels first.

## Public material

`scripts/adbot_gym4/generalisation/material.py` resolves explicit published historical files by git object `ffda589da8e6f9dc9c1a1e76b635940998506355`. It never enumerates reserves or opens sealed Gym material. Only semantic operations enter this comparison. Raw descriptions from the earlier PR are not bundled as a new training corpus. See [observable counts and checksums](results/inventory.json).

| Partition | Provenance | Records | Distinct catalog or domain IDs | Match / nonmatch / insufficient |
| --- | --- | ---: | ---: | --- |
| Fit | relations-training + relations-training2 | 2829 | 69 | 1063 / 1327 / 439 |
| Development | released-v1 development + controls | 168 | 9 | 49 / 89 / 30 |
| Temperature | released-reserve1 | 284 | 18 | 105 / 130 / 49 |
| Retrospective validation | released-newdev + released-longcatalog | 781 | 31 | 271 / 404 / 106 |

All 4,062 rows have distinct model inputs within their partitions. There are zero normalized cross-partition description or objective duplicates. One normalized subject overlaps between fit and calibration, two between fit and validation. Shared vocabularies, related domains and prior exposure remain possible. Catalog IDs are not necessarily different industries. For a conservative accounting of designed hard negatives, 142 partial, 43 overlap and 64 different-product records are labelled nonmatch in training, 249 in total. These are author-defined strata. Their actual difficulty for an unseen deployment is unknown. Unlabelled retrieval results were never used as negatives.

The development supplement has 40 authored rows. The [frozen independent panel](panels/MANIFEST.md) has 200 primary records plus 150 challenge observations, across 50 domains, with 100 paired groups and 154 multi-requirement cases. Six observations in a challenge family can represent just one business, three descriptions and two wordings. The later [ranking evaluation](panels/ranking.md) uses 120 further records with 12 objectives and 70 compound cases. Scores for these cohorts must stay separate. No independent ground truth is claimed for all 4,062 historical labels. The independent author was an AI reviewer. Human verification, new websites and another writing style are still needed.

## Procedure

1. The observable payload permits only name, objective, subject, operation, description, label, tags and a requested literal label. Exclude identity keys, domain codes, strata, rationale and graded answers. Run the encoders in separate offline CPU processes. Require the pinned model revision and a digest of ordered inputs before consuming outputs.
2. Score description as premise against a subject assertion, a minimally reframed objective assertion and an uncertainty proposition using the three-way NLI encoder. Score the original objective and description with the reranker. Include probabilities and clipped log-odds, the relevance logit, objective and subject token overlap, general scope flags and their interactions with the NLI readings. No domain or token identity columns. Coarse lexical cues are features, not sufficient qualification rules.
3. Standardize on training only with a .01 scale floor. Fit a three-output softmax linear readout using 1,200 full-batch updates from zero, learning rate .07, L2 coefficient .01 on weights excluding intercept. The calibration partition selects one scalar temperature by minimum log loss over .50 to 3.00 in .01 increments. The class rule is argmax. Temperature preserves that ordering. No label thresholds were chosen from validation or private outcomes.
4. Compare a full fit, a deterministic reduced fit taking every fourth training record from index zero (708), and the same reduced fit adding one ModernBERT objective reading and its log-odds. All three use the full development, calibration and validation sets. A full three-reading ModernBERT run was stopped due to CPU cost. The reduced comparison isolates the extra reading on equal data, subject to order bias. No optimizer randomness. Domain bootstrap uses seed 82483.
5. A later review experiment sorts by the first class score of the full pair or contextual readout. It exposes indices only. Every candidate stays in the queue. Initial decisions about this new application were informed by the 350-row diagnostic, which is now historical. The ranking comparison used a freshly frozen catalog panel. Do not reuse either as a new blind gate.

Early exploratory matrices were produced before the order binding check existed. Their use required explicit opt-in and cannot establish row provenance retrospectively. The published replication uses bound arrays. The checks reject missing files, wrong content hashes, invalid labels or probability shape, and reordered matrices. There is no global cache. Rebuilding the experiment requires access to the published git object and the pinned models.
