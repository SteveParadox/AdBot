# Newdev v1 findings

Both revisions failed the development target on the prespecified 391 semantic assessments. The candidate lost 0.072072 in objective-balanced macro F1. The paired 95% interval from resampling the 18 complete catalogs was −0.127830 to −0.018148. These are diagnostic results. Neither revision qualifies this panel as acceptance evidence.

| Measurement | Reference e0d4ba46 | Candidate 3853595e |
|---|---:|---:|
| Objective-balanced semantic macro F1 | 0.829448 | 0.757376 |
| Catalog bootstrap 95% interval | 0.767357–0.881119 | 0.695316–0.818595 |
| Positive-class objective mean F1 | 0.8337 | 0.7055 |
| Semantic decisions correct | 310/391 | 292/391 |
| Match precision | 105/124 | 88/107 |
| Positive recall | 105/121 | 88/121 |
| Decidable coverage | 300/337 | 284/337 |
| Decidable utility | 279/337 | 258/337 |
| Positive paraphrases recognized | 36/44 | 27/44 |
| Paraphrases without shared content tokens recognized | 25/29 | 18/29 |
| Unresolved cases correctly left open | 31/54 | 34/54 |
| Unwarranted abstentions on decidable cases | 37 | 53 |
| False positive assertions | 19 | 19 |
| False matches on clearly unrelated controls | 0/32 | 0/32 |
| Contrasting semantic pairs both correct | 51/70 | 39/70 |
| Multi-capability pairs both positive | 14/18 | 10/18 |
| Exact label and tag cases correct | 50/50 | 50/50 |

## What changed

The candidate fixed 13 semantic errors and introduced 31. Both missed 68 and both resolved 279 correctly. The [adverse index](diagnostics/adverse.json) contains all 112 assessments missed by either revision. Original scores preserve 81 reference errors and 99 candidate errors.

Of the 18 previously recognized positives lost in the candidate, 12 became unknown with method `insufficient` and six became a rejection with method `different_offering`. These 18 comprise eight direct descriptions and ten paraphrases. One previous positive miss was fixed. New false positives and persisting errors left 15 clear nonmatches and four unresolved cases asserted as matches. The reference made 16 and three respectively. All ten decisions using the candidate's `scope` method correctly rejected negatives. These observed method changes do not identify a causal code change.

Four objectives improved, 14 fell and 14 tied. Six candidate objectives and three reference objectives scored below 0.60. The minimum for each was 0.125. At the domain level, three improved, nine fell and six tied. The median domain score fell from 0.8558 to 0.7931. Five reference domains and two candidate domains reached 0.90. Domains here are the 18 authored catalogs, each scored by averaging its own objectives.

The two weakest persistent objectives dealt with self-guided bicycle rentals and irrigation controllers. The steepest single decline concerned clinics offering eye exams, from 0.9167 to 0.4167. Three other candidate objectives below 0.60 involved home foundation repair, website design for customers and video dubbing. See [all objective scores](diagnostics/objectives.json) and [domain scores](original/comparison-v1/domains.private.json) for the complete picture.

## Execution and uncertainty

Both isolated workers completed successfully. The scoring failures above were retained. The live Docker observations show a read-only root, no external network, UID 1000, dropped capabilities and exactly the three intended read-only mounts. Both workers reported a single logical CPU in their affinity set and hard per-process limits, including 2 GiB of virtual address space. Nested Docker exposed broader cgroup values of four CPUs and 32 GiB with no PID cap, so Docker's requested resource limits alone do not demonstrate effective cgroup enforcement. The actual peak resident set sizes were 874.2 and 857.1 MiB.

The [original report](original/comparison-v1/SUMMARY.md) includes all proportion intervals, matrix counts and runtime figures. The paired comparison and the 0.90 benchmark were fixed before inference. Analyses of method changes and adverse cases are retrospective. The second reading was by the original author. This development set was authored independently of the implementation, with no check for overlap with separately held material. The sample is finite, has shared records and uses fictional descriptions. No extrapolation to an acceptance split or real-world success rate is warranted.
