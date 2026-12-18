# Catalog relationship training data v1

This is public, synthetic English **training material**. It provides supervision for determining whether a particular listing offers what a user requested. It has no role as an unseen test or as evidence of production accuracy.

An independent authoring agent wrote the listings, competing requests and reasons in this directory as original examples. The author saw the task specification and a summary of earlier capabilities, but did not inspect evaluation examples, answer keys, application code or predictions to prepare them. The exercise involved no website visits, scraped descriptions or inference calls against application providers. Names, offers and anecdotes are fictional. Any resemblance to existing entities is coincidental.

## What to count

| Unit | Count |
| --- | ---: |
| Catalogs | 30 |
| Distinct requests | 61 |
| Distinct listings | 447 |
| Listing and request pairs | 909 |
| Match | 377 |
| Nonmatch | 384 |
| Unknown | 148 |
| Listings with different judgments under different requests | 223 |
| Listings with both a match and a nonmatch | 149 |

The [manifest](manifest.json) gives every subject's counts and the totals for all 21 primary relationship types. Each catalog has 13 to 16 listings and either two or three questions about **the same** listings. Each question has all three verdicts. A listing may qualify for more than one request, particularly when a supplier offers a choice, a bundle or distinct services. Each decision should stand on its own. Forcing one winner for every pair of subjects would create errors.

Descriptions have 2 to 6 sentences and 9 to 83 whitespace-delimited words, with a median of 35 words. There are 67 descriptions of at least 50 words. For 148 judgments the first cited sentence is the third or later. Sometimes an update clarifies when a service ceased, sometimes it concerns an unrelated desk, feature or event. Evaluate the relevant subject of each statement before applying its date or polarity.

In 347 of the 377 matches, a case-insensitive substring search for the whole subject fails in the description. The subject occurs verbatim in 30 matches, 43 nonmatches and seven unknowns. Absence of the whole string does not imply a complete paraphrase. Singulars, reordered words and shared roots can remain.

## Annotation protocol

Read the objective, subject, listing name and complete description together. Assess current availability according to that listing, including any restrictions in the request. Use ordinary English meanings and common functional equivalents. A listing is a single offer, which can include multiple options. No external investigation of these fictional offers is warranted.

| Judgment | Evidence rule |
| --- | --- |
| `match` | The listing affirmatively makes the requested item or service available. A suitable component of an offered package or a selectable variant counts. For an instrument or program, a useful rental or direct access counts when the request permits it. |
| `nonmatch` | The material identifies a different offer, an incompatible qualifier, an exclusion, or a future or withdrawn product. A part, lesson, guide, unrelated customer, compatible third-party product, finished output or internal tool can identify a different relationship to the requested item. |
| `unknown` | Evidence is genuinely incomplete, including unspecified but relevant functionality, unclear current availability, unresolved ownership of a purported service or directly conflicting current claims. |

Several distinctions matter when using these labels.

* **Offer versus use.** A customer who buys a report from a studio using an instrument has no implied ability to operate that instrument. The same report can establish a service if that service was requested.
* **Mismatch versus gap.** A named cutting mechanism incompatible with the request can disprove membership. A tool sold for that operation without a specified mechanism may need abstention. A vague invitation to inquire cannot establish availability.
* **Time and attribution.** Prefer explicit updates over clearly obsolete wording. Treat two incompatible current assertions about the same product and term as unresolved when no priority is given. Another vendor's offer is distinct unless access is actually provided as part of this listing.
* **Corroboration.** The label describes what this text supports. It makes no claim about the real world, quality of a service or safety of a product.

## Data boundaries

[training.jsonl](training.jsonl) is UTF-8 JSON Lines. Its SHA-256 is `32bd6176fb8254fc59f52867009b998b077ae59f4a1a2cd3e0c2564414df3ff3`. The file is ordered by random, opaque judgment identifier. Treat it as a single supervised source.

| Field | Use |
| --- | --- |
| `objective`, `subject` | Full request and separately identified category phrase. The full request can add constraints. |
| `name`, `description` | Complete listing text. |
| `operation` | Always `semantic`. There are no exact-label or tag judgments. |
| `id` | Opaque judgment identifier for joining results only. |
| `record_id`, `catalog` | Opaque listing identifier and group name, for grouping and reporting only. |
| `truth` | Supervised target. |
| `stratum`, `evidence_sentences`, `rationale` | Explanatory annotations. These reveal information about the target and must be withheld from a predicting system. Sentence references are one-based indices into the description, split on spaces after sentence-final punctuation. The concise rationale records the support or gap. |

A **trusted preparation process** can run the following commands with Python 3.12 and the standard library from this directory. The projection contains just `id`, `operation`, `objective`, `subject`, `name` and `description`.

```sh
python -B verify.py
python -B integrity_checks.py -v
python -B verify.py --summarize | cmp - manifest.json
python -B verify.py --project | sha256sum
```

The final digest is `75f7fa674fde9a77c5a5a8597feea76913442d5af25255d67547dd97785e8303` on Linux with UTF-8 output. Pass only the projection to an isolated predictor. Keep this directory outside its readable files. Use identifiers only to rejoin responses in the trusted process. The manifest and labels are public. A digest protects reproducibility when checked against a pinned revision, and cannot establish that an agent has never seen the data.

For development comparisons, hold out entire catalogs before fitting any transforms or choosing thresholds. Do not split different questions about the same listing across folds. Keep training data separate from independently frozen acceptance tasks. Never install this corpus as a lookup table in an agent. Check vocabulary and domain overlap separately before claiming transfer to any other dataset.

## Quality checks and limitations

All eight local data integrity tests passed on Python 3.12. The tests verify the digest, complete listing groups and projection, reject duplicate judgments, altered text, mismatched relations and invalid references, and check description overlap. Across 99,681 distinct listing pairs the highest Jaccard similarity between sets of case-folded word trigrams was 0.074627. This checks for close textual copies only.

A single author prepared and labeled the examples. The descriptions have a shared style, with 328 of 447 having exactly three sentences. Many use short commercial descriptions, and the competing requests are designed to yield informative contrasts. The word overlap check does not measure structural or semantic diversity. There has been no independent second annotation, corpus-wide disjointness audit against private material, interoperability test on application code or model performance evaluation here.

## License

SPDX-License-Identifier `CC0-1.0` for the original synthetic data and annotations in `training.jsonl` and the derived data in `manifest.json`. The [CC0 1.0 Universal dedication](https://creativecommons.org/publicdomain/zero/1.0/legalcode) applies only to those files. No rights in third-party names, marks or other repository materials are asserted or granted.
