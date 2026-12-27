# Independent Phase 4 reading diagnostic

## Purpose and custody

This is a synthetic development comparison of reasoning effort against evidence quality. Retire it from independent use after the first review of candidate results. It cannot establish release readiness, external action safety or business performance.

A separate author wrote the language and annotated all decisions and citation sets before seeing any predictions on this population. The author inherited the assignment and engineering conversation, including descriptions of earlier issues and portions of the design. On the filesystem the author inspected the assignment, public phase 4 schema and the grader and trial code. The author did not open the candidate, other panels, model weights, prior results or external sources during authoring. The author and reviewer share model lineage. Their separation from candidate development and outcome access cannot establish true domain novelty against training data or all prior tasks.

The author wrote 21 sets of six cases and kept 20 to meet the requested sample size. The set with the lexicographically smallest SHA-256 digest of the UTF-8 string `reserve/` followed by its domain name was removed before scoring. The omission was `oral-history`. No application decisions, measurements or expected performance were used to choose the excluded domain. All source addresses are inert `.invalid` identifiers. No internet retrieval is part of an example.

## What is counted

* 120 candidate judgments, 80 distinct objective strings and 60 fictional candidate entities across 20 domains. Every domain contributes one two-member pair in each effort stratum.
* **Simple** uses one short passage with direct category identity or a single item feature. Several examples deliberately share a plain sentence form with a small change to its truth conditions. They test the cost and risk of straightforward recognition. A few include missing information or a related object.
* **Context** uses one passage where the reader needs to resolve a contextual detail such as who has the requested property, whether an offer is current, or the scope of a denial. It allows either easy or difficult wording.
* **Compound** uses two or three passages. These cases require checking multiple statements, often a condition, disjunction, exclusion, calculation, identity link, conflict or distracting source. A single passage may be decisive and shortcuts can be appropriate.
* Difficulty was assigned by the author from task structure before evaluation. It does not prescribe a routing level. The system never receives the stratum, group, flags or references.
* Forty directional pairs have the same instruction and candidate on both sides and the evidence changes the verdict. Some are small edits, others replace a whole passage or change several words. Twenty invariance pairs preserve verdicts while paraphrasing the instruction and evidence together. Several also reorder passages. They measure joint changes and do not isolate instruction paraphrase from evidence rewording.
* The distribution is 48 matches, 38 nonmatches and 34 unknowns, including five unresolved conflicts. The units are related. Do not present the two members of each pair as independent trials. Inference is limited by 20 groups and shared phrasing. Each domain has six examples. Report per-domain counts, group by domain for uncertainty and avoid inferring safety from a small subgroup without observed errors.

## Scoring

Use the existing trial projection and semantic grader. It sees 172 passages and 150 requested reference edges. Gold references are case-local passage IDs. Model outputs refer to zero-based passage positions. References are sets. A decision with correct label but missing or extraneous references fails strict accuracy. Both members must have correct labels and correct reference sets to earn strict pair credit. Contradiction is measured separately. A mere change of output is insufficient.

See [review guidance](review.md) for the annotation standard. OR branches are inclusive unless otherwise specified. An independently decisive exclusion should be cited without irrelevant favorable details. In unresolved cases retain available facts relevant to the objective, including competing or partial evidence. Explicit denial of a disallowed property may support the objective. The flags are descriptive, overlap and do not affect verdicts. The hard-negative tag covers explicit nonmatches involving attribution, time, scope, alternative branches, quantitative reasoning or item versus related object. It excludes the plain negative controls. As in the original phase 4 schema, the four role-span arrays are empty. No decomposition score follows from this panel.

## Independent reading

A separate reader received a reordered, independently keyed projection containing the objective, entity, passages and an opaque token per case. The packet omitted domains, labels, difficulty, group annotations, original identifiers and author reasons. The blind read and review instructions were completed before candidate evaluation. The submitted review SHA-256 was `2292b3b2c806959bb7869a27af5986ae94b65e5094afa5e4e552e6fe71e29182`.

All 120 decisions agreed separately on label, exact passage set and contradiction. The join needed no adjudication or edits. The two readers used one written convention, and the same entity may have helped the reviewer notice related cases. Agreement is a check for annotation errors. It cannot eliminate common interpretation errors. No independent human reviewed these synthetic judgments.

## Reproduction

From a copy of the full public panel directory run the following.

```sh
sha256sum -c SHA256SUMS
python -B audit.py
python -B audit.py --review review.jsonl | cmp agreement.json -
```

The validator checks identifiers, case-local references, label structure, source format, paired strata and manifest digests. With a review file it also verifies the masked projection against every input, then replays agreement. It uses only the standard library. It does not adjudicate natural language. The trial manifest key is `routing_pairs`.

The generator and key files belong only on the evaluation host. Keep panel keys, pair identifiers, the reviewer protocol, reviewer judgments and result files out of the candidate's filesystem and context. Use the standard trial projection without case IDs and freeze both runtime and evaluator before any key join. Running `python -B author.py` in a disposable copy regenerates the paired files, blind projection, mapping and manifest. The review is a separate immutable artifact. If using only the public data subset, `inputs.jsonl`, `keys.jsonl`, `manifest.json` and `audit.py` suffice for the structural check.
