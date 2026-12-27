# Evidence interpretation training corpus

This is synthetic English-language **training material only**. All 900 cases and their annotations were written for this study by one Codex model agent, `evidence_training`, using the same model lineage as the parent agent. The author did not see repository data, existing examples, runtime code, reviewer annotations or evaluation panels. The author read the assignment and received the training brief. All observations are invented. Names may coincide with real names. No claims here are verified facts about real people or organisations.

## Identity and checks

The UTF-8 file `train.jsonl` has SHA-256 `93cafd35ef378feb1c1c3667dcd5259ec9bc12515efca63aac77fa4a19659a83`. Run `python3 validate.py` with the standard library to verify the file, exact schema, class and passage counts, reference bounds and uniqueness, and to measure word overlap. The validation code reads this file alone.

| Label | Rows | One passage | Two passages | Three passages | Rows with another heading | Mean observation words |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| match | 300 | 125 | 120 | 55 | 65 | 21.95 |
| nonmatch | 300 | 125 | 120 | 55 | 63 | 19.81 |
| unknown | 300 | 125 | 120 | 55 | 71 | 18.97 |

There are 75 author-assigned subject areas, 150 objectives, 900 distinct candidate names and 1,590 distinct passage texts. Each area has two requests with six separately written situations apiece. There are four examples per label per area. No repeated candidate input or observation text appeared after case, Unicode compatibility and whitespace normalisation. The largest Jaccard overlap between two examples' sets of observation words was 0.536, excluding objectives and headings. Word overlap does not detect every semantic near duplicate.

## Authorship and packing

The author wrote compact rows containing each individual situation, label, evidence positions and short reason, plus separately written contextual remarks such as another speaker's related offer. There were no vocabulary substitutions or generated combinations of facts. A local script converted this shorthand to JSON. A first audit found that positives tended to have more passages. The author added context across the labels and combined some adjacent remarks from identical speakers, preserving the words and mapping the referenced indices. Counts were balanced across labels with a fixed random seed of 230541 for selecting adjacent remarks. Rows were shuffled with seed 631592. The resulting JSONL is the canonical source. The initial packing was discarded.

A candidate is evaluated in isolation within its objective. The candidate is presented as a member of the broad type being sought where context presupposes it. First person is relative to the heading, and a third party may explicitly identify the candidate in the text. Treat statements as contemporary unless dated or qualified. Explicit updates can replace older claims. Do not resolve incompatible contemporary claims by speaker order alone.

- A match has evidence for one complete route, including any required exclusion.
- A nonmatch has a contradiction sufficient to rule out every route. Missing information cannot disqualify a candidate by itself.
- Unknown covers partial evidence, conditional plans, missing disclosures, wrong attribution and material unresolved conflicts.

Use only `objective`, `entity` and the ordered `passages` for inference or review. The domain is grouping metadata. The label, evidence and reason are annotations. Each evidence list contains zero-based passage positions, pointing to the decisive support or contradiction, or to relevant partial, historical or competing observations. Purely unrelated or wrong-party evidence can leave an empty list. The annotations identify useful passages and need not enumerate every contextual remark. Eighteen rows have zero references, 616 have one, 262 have two and four have three.

## Limits

These are provisional annotations by the author. Structural checks and the author's own review cannot establish independent label quality or qualify these examples for trusted decisions. Independent review, if performed, needs separate provenance and disagreement records. Neither this file nor its derivatives should count as evaluation evidence, supply runtime rules, or confer authority. Preserve related groups when making experimental splits and exclude overlapping material from independent assessments.

The sample is small, stylised and deliberately balanced. Shared authorship, recurring constructions, variation in passage length, word choice and differences in claim specificity can provide unintended cues. Topics may overlap. Short snippets omit many real-world ambiguities of page layout, source identity, authenticity and freshness. There is no real browsing, transaction history or assessment of production readiness in this corpus.
