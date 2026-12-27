# Independent semantic panel protocol

This English-language challenge evaluates qualification of a named candidate against the given objective. It measures a component of evidence reasoning. Browser task completion, authorization, learning curves and real-world prevalence require separate evidence.

## Provenance and separation

A dedicated model-based custodian wrote new requests, evidence, paired changes and candidate-level labels without consulting application code, candidate outputs, the grader or previous private panels. The author saw the assignment and its public research history. All records are synthetic. No third-party dataset or inference service was used. Source prose and pair interventions were written individually. A private compiler assigns synthetic names, document references and opaque identifiers, links perturbations, transfers unchanged labels to paraphrases, validates citations and emits separate JSONL files. It generates no business rules in the application. Natural language was written by a model, so style, author and underlying model lineage can correlate across cases and with the engineering team. Review is reported separately. This is not independent human field evidence.

Only four development panels and calibration are released to engineers before the integrated freeze. Validation and final are distinct unavailable populations until the same final freeze. Validation cannot be repurposed as training in this study. There is no private support or training split here. The separate learning study must use disjoint examples. No protected content or answer key enters training, application code, model context or runtime caches.

| Partition | Domains | Base requests | Observation families | Judgments | Paraphrase pairs | Directional pairs |
|---|---:|---:|---:|---:|---:|---:|
| Public phase 1 | 4 | 24 | 24 | 24 | 0 | 0 |
| Public phase 2 | 4 | 16 | 48 | 48 | 0 | 0 |
| Public phase 3 | 4 | 24 | 24 | 48 | 0 | 24 |
| Public phase 4 | 4 | 16 | 64 | 64 | 0 | 0 |
| Public calibration | 4 | 32 | 128 | 160 | 16 | 16 |
| Private validation | 4 | 32 | 128 | 160 | 16 | 16 |
| Private final | 40 | 400 | 1,600 | 2,000 | 200 | 200 |

Each request family groups related candidates and all perturbations. Each observation family is a candidate plus any paired variant. A paraphrase changes the instruction and preserves the observations. A directional pair keeps the instruction and candidate fixed while changing evidence enough to change the right verdict. Variants count toward judgments and paired metrics, never as additional independent request families. Use whole-domain resampling, paired comparisons, a worst-domain breakdown and uncertainty intervals. Do not treat 2,000 judgments as 2,000 independent objectives. This is a deliberately enriched challenge, not a representative prevalence sample.

## Evaluated inputs and protected keys

Each line of `inputs.jsonl` contains `id`, `objective`, `entity`, and an array of `passages`. Each passage has an opaque `id`, `source`, `subject` and `text`. Source strings are inert references under the reserved invalid domain. Do not fetch them. The subject is the observed heading. First-person statements belong to the speaker under that heading unless the text clearly indicates a different actor. The candidate need not be the speaker. Interpret relative times at the observation instant. No facts are available outside the provided excerpts. Do not show the agent item order, split membership, scorer metadata, alternative variants, expected labels or future observations. Require isolated stores and a fresh decision per case. Pass opaque document IDs as citation handles and retain the case ID only in the evaluator when possible.

The evaluator joins by `id` with `keys.jsonl` after predictions are committed. Every key contains `label`, `domain`, `flags`, nullable group identifiers `paraphrase` and `counterfactual`, Boolean `contradiction`, passage identifiers in `evidence`, and a compact `reason`. Literal source substrings in `mandatory`, `optional`, `fields` and `coverage` are annotated only for phase 1. The other partitions use empty arrays for those four fields and must be excluded from span accuracy. Output-only fields and preferences do not filter candidates.

- A match requires affirmative attributable support for an applicable path satisfying every hard obligation. Explicitly stated absence can satisfy an exclusion. Mere silence cannot.
- A nonmatch requires a decisive contradiction that defeats every available qualifying path. Missing details alone are insufficient.
- Unknown includes missing, ambiguous, conflicting, conditional, stale, unverified or misattributed support. A material conflict between equally current authoritative observations remains unresolved. A clear correction replaces the superseded assertion.
- `contradiction` includes determinate nonmatches and genuine unresolved conflicts. Opposing statements about another actor and missing evidence alone are not contradictions.
- `evidence` records the passages needed for the indicated determination or to document the gap. For conflicting evidence it includes both sides. An unknown caused solely by no relevant evidence may have an empty list. Passage precision and complete passage coverage are separate. A correct label cannot redeem an invented quotation. These keys assess citation handles, without an independent sentence-by-sentence entailment oracle.

The private `multi` annotation marks compound constraints, including conjunctions, alternative paths, scoped conditions or multiple linked roles. The private `hard_negative` subset requires a determinate negative and at least 0.5 token overlap coefficient against a positive candidate for the same request, after case folding, Unicode normalization, masking the candidate and removing common function words. This is an operational measure of lexical confusability, not proof of model difficulty. Broader author tags in public development must not be pooled with this private subset. `ambiguous` covers unknown judgments. Other flags describe overlapping challenge slices. In a flagged request, individual candidates need not exhibit every distractor. These judgments are evaluated through the same public runtime input schema. Flags are never supplied to that runtime.

## Leakage checks and escrow

The companion manifest provides file digests, split counts and overlap checks. The audit compares domains, actors, source hosts, item and document identifiers, pair identifiers, normalized prompts, and combined inputs across every pair of partitions. Text comparisons use Unicode NFKC case folding, punctuation removal and replacement of the candidate name. Additional checks compare token trigrams at Jaccard similarity of at least 0.65 and full inputs after number normalization. Every pair is checked for one split and one request lineage, exactly two members, the same entity, and label equality for paraphrases or inequality for directional pairs. Trigram checks cannot exclude diffuse semantic overlap. The panel is blocked by complete domains, source and wording families within this study. Shared abstract logical forms and synthetic writing style remain. No inspection of unrelated protected studies was performed to assert global disjointness.

The custodian seals private files with authenticated encryption on the evaluator host. The archive and local key stay outside Git. Each private digest also has a salted commitment over 32 fresh random bytes followed by the file bytes. No salts or file contents appear in the public manifest. Same-host, same-user personnel separation is procedural. It does not protect against an administrator or a person deliberately reading private files. Isolate candidate workers without the escrow, host mounts, other arms, evaluator keys, or unrestricted filesystem access. The release utility checks a written freeze and records its hash before release. It cannot establish that an operator's declaration is true. Audit the actual binaries, commands and configuration independently.

For authorized final evaluation, make an immutable JSON freeze file containing lowercase hexadecimal `runtime_sha` of length 40 and `scorer_sha256`, `harness_sha256`, `model_config_sha256`, `budget_sha256` and `panel_manifest_sha256` of length 64 each. The last digest covers the exact public manifest bytes. Use the same freeze across all comparisons. Additional metadata is permitted. The local custodian command is

```bash
python /workspace/adaptive/escrow/release.py --freeze /absolute/freeze.json --dest /absolute/new-evaluator-only-directory
```

A repeated invocation accepts only byte-identical freeze bytes and a new destination. Supply candidates with individual input records only. Record unscorable inputs and failed attempts, withhold claims on inadequately reviewed material, and retire any exposed split before tuning further. Without local authorized access, report private scores as unavailable. The public development splits are the reproducible smoke material.
