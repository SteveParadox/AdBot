# Repeated investigation and strategy transfer

## Scope and custody

This study measures which records to investigate first. Every record is already a member of the requested base population by construction. The decision concerns additional eligibility requirements. Index snippets are historical, associated or incidental material. They cannot prove eligibility. Each current record requires a separate registry read and a comparison against every mandatory condition, even when the learner ranks it highly.

A separate Codex evaluator authored the objectives, predicates, contextual vocabulary and source layouts without inspecting candidate code or prior private panels. The evaluator generated registry facts, then checked all labels in a separate program which re-reads the registry observations. No application predictions, other panel labels, model calls or live accounts entered construction. The programs share an author and the same objective annotations. No second human adjudicated those annotations. These are synthetic, machine-checked fixtures. They do not provide 14,080 independent natural-language judgments.

The custodian recorded file sizes, SHA-256 digests, separately salted commitments, authoring-source hashes, split counts and duplicate checks in `learning_manifest.json`. SHA-256 of that manifest is `02975048f915ff1d87be37733414c5544ab171c0c034157e1db602a1e24c46ff`. Generation reproduced the same bytes twice from the hidden seed before sealing. Inputs, answer keys and the seed stay outside the application bundle. The separate local release tool checks the freeze file, authenticated archive and plaintext commitments. The first release binds subsequent replays to byte-identical freeze JSON. A shared operator identity makes this procedural custody. Do not mount the escrow, release directory or any answer file into a candidate process.

## Population

The final panel has 32 distinct requests on 32 disjoint subjects. Each has a related predecessor in an unrelated domain with the same ordered comparison operators, and a designated irrelevant predecessor with a different structure. The 16 pairs span 16 ordered signatures, or 15 when order is ignored. There are ten objectives with two constraints, fourteen with three and eight with four. All are conjunctions. Membership of a finite set represents a local alternative. This design does not measure general Boolean interpretation or performance on live websites.

| Partition | Cards per objective | Match | Nonmatch | Unknown | Permitted use |
| --- | ---: | ---: | ---: | ---: | --- |
| Acquisition | 112 | 739 | 2,845 | 0 | Explicitly selected support labels only |
| Calibration | 24 | 148 | 620 | 0 | Optional separately charged calibration |
| Validation | 24 | 142 | 626 | 0 | Optional separately charged promotion checks |
| Query | 200 | 633 | 4,352 | 1,415 | Untouched evaluation |
| Shift | 80 | 183 | 1,927 | 450 | Later untouched evaluation after a distribution change |

Each source and presentation group has eight records. All 1,760 source groups are confined to one cohort and one partition. Summaries precede current detail reads. No single snippet feature guarantees a property. Noisy associations vary by group and cohort. Old correlations weaken or reverse in the shift segment. The shift also uses new language. These interventions are confounded. The study cannot estimate the effect of a purely causal drift correction. Ground truth is determined from independently sampled registry state after snippet construction. Repeated evidence states are expected in finite fields. There are 4,305 distinct ordered property vectors within the 6,400 primary query rows when counted separately by objective.

The primary query contains 1,262 fully observed near misses with exactly one failed condition and 419 nonmatches with favorable signals on every axis before incidental distractors. These counts can overlap. There are 3–42 known positives per primary query. Two shifted cohorts have no known positives. Retain their costs and false positives. Mark recall undefined there. Support deliberately excludes unknown labels, so no three-class qualification model can meet a class-coverage gate from this support alone.

Entities, source URLs, groups, exact objectives, domain names and normalized snippets have zero intersections between the smoke, phase 5, phase 6 and final sets. Within the final panel, none of the 2,136,064 cross-partition pairs with the same objective has word-trigram Jaccard at least 0.80 after removing its candidate name, year and short reference. The maximum is 0.16667. Identical words can recur within a domain. Final summaries share 55 authored presentation families across cohorts, each assigned to a single partition. The public and private material use different layouts and subject matter but share a synthetic generation lineage, including artificial names and the registry format. These facts limit generalization claims. Separate custodians did not exchange private content to check for accidental topic overlap with other studies.

## Host contract

Each of `support`, `query` and `shift` has paired `.inputs.jsonl` and `.keys.jsonl` files. Join cohorts and records by opaque IDs. The host must retain the IDs, cohort pairings, partition flags, annotated objectives and labels. Pass only the original request, current candidate identities, observed passages and the minimum scope and lineage metadata required by the learner.

* Inputs carry `id`, `objective`, `prior`, `irrelevant` and `records`. A record has `id`, `entity`, `group`, `partition`, `observed_at` and one historical passage. Each passage has `id`, `subject`, `text`, `source` and `observed_at`. The opaque `.invalid` URLs identify local data. Never open them over the network.
* The host key supplies `requirements` with exact original request spans and a fact comparator. Its records include `basis`, `evidence`, `receipt`, `label`, `verified_at`, `provenance` and diagnostic flags. Each single evidence text is a JSON registry record containing a subject, revision, observation time and a set of typed facts. The corresponding summary and detail must agree on the entity and source identity. The field must be unique and the unit must match.
* Compare `eq` and `ne` by exact string identity, `in` by membership in the explicit string array, and `ge`, `le`, `gt`, `lt` by exact decimal order. A null is unknown. Any observed failed condition implies nonmatch. All conditions must be supported to establish match. The remaining cases are unknown.
* A receipt is SHA-256 of compact UTF-8 JSON for `[cohort_id, objective, input_record, evidence, verified_at]` with sorted object keys, literal Unicode and no nonfinite values. This digest links records. It cannot authenticate an untrusted label. Trust rests on the host's frozen manifest and independent comparison against the fixture registry. The verifier must reject any wrong owner or task, stale time, missing lineage, unknown label, malformed record, mismatched source or failed integrity check before training.

## Running the comparison

Use separate stores for each task, policy and seed. Event order is acquisition, calibration, validation, query, then shift. The observations occupy strictly increasing UTC windows. Within a window the cards are listed in increasing observation time. Each partition's detail snapshots and host verifications share a later timestamp. They become available only after an explicit selection. The host controls access at each checkpoint. A timestamp alone cannot authorize a read.

1. Start with the acquisition summaries only. At 0, 5, 10, 25, 50 and 100 explicitly requested labels, freeze the learner state and its cost record. A policy chooses the next unreviewed item without future facts. Charge one detail read and one deterministic registry verification per acquired label plus any application work. Charge calibration and validation separately if accessed. Every method must retain the same inventory. Never feed a prediction back as a label.
2. Evaluate each frozen state on untouched query summaries. Reveal shift inputs only in the later window. Keep both sets of truth and all later events out of fitting, calibration, memory and selection. The host can replay the ranked order against verified records after scoring. An inspection metric counts the detail reads needed to establish a result. Scoring every card offline does not establish a real reduction in calls.
3. For warm transfer use only reviewed structural strategies from the designated prior task's **support**. Never import raw examples, coordinates, category labels, posterior coefficients or conclusions. Measure cold and irrelevant-prior controls on the same current inputs. Charge all prior work. Preserve declines and negative transfer. A paired ID specifies the host control, never a permission.
4. Report known-positive recall and precision at fixed review depths, time or reads to first supported result, unresolved counts, paired losses and costs at every checkpoint. Include all 32 query cohorts and report the 30 eligible shifted recall cohorts separately. Nest repeated seeds within tasks. Group uncertainty by the 16 structural pairs. Preserve the existing release thresholds and full-workload controls. No relative model-cost claim follows from zero-call deterministic references or ranking alone.

## Public replay

The public author and audit tools use Python's standard library. Run in the directory containing those two scripts, using a fresh destination. Leave Python assertions enabled.

```sh
python author_public.py /tmp/public-ordering
python audit.py /tmp/public-ordering/smoke
python audit.py /tmp/public-ordering/phase5
python audit.py /tmp/public-ordering/phase6
```

Seed 700419 reproduces the three public sets. Each has four unrelated objectives. The two development sets use the same cardinalities as the final panel per objective. Smoke has 16, 8, 8, 16 and 8 records per objective respectively, four near-duplicate pairs, and no role in acceptance. Public examples can inform development. Only the custodian may release the new final material after freeze. Reusing the final population for correction retires it from independent evaluation.
