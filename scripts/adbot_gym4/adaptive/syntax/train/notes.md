# English scope annotations

The corpus contains 424 original English requests written and annotated by an AI assistant for this exercise. All 424 were composed from scratch. Zero requests came from existing corpora, search results, project examples, user records or evaluation sets. No template expansion or noun substitution was used. References to records, people and places provide linguistic context. Their factual premises were not checked.

## Format and counts

`requests.txt` contains one annotated objective per UTF-8 line. Removing the square brackets and single-letter label prefixes recovers the prose. The labels mark contiguous, nonoverlapping spans. Each row has one target. A row can contain multiple spans of each other type. The 1,626 spans form 81 distinct ordered label sequences.

| Label | Function | Spans | Requests containing label |
| --- | --- | ---: | ---: |
| Q | Quantity, selection bound or coverage | 224 | 211 |
| T | Item or class being sought | 424 | 424 |
| R | Required criterion, exclusion or binding instruction | 679 | 407 |
| F | Requested field to report | 205 | 123 |
| P | Preference including the words that soften it | 94 | 94 |

## Annotation choices

- Plain articles and background details generally stay outside the spans. Explicit quantities and coverage terms apply to the requested set. Numbers measuring an item's properties belong with the associated condition.
- When a speaker corrects a quantity, the final request governs. Discontinuous coverage expressions may have two spans.
- Keep prepositions, negation and connective words with their governing constraints. Separate independently applicable conditions. Keep alternatives and conditional clauses together. Coordinated nouns with a shared relation may form a single criterion.
- Field spans contain the wording of the requested value. A suggestion for optional extra information can instead form a single preference span. Sentence punctuation stays outside labels.

## Validation and limits

Run `python3 validate.py` in this directory. The checker inspects encoding, whitespace, brackets, labels, boundaries, target count and duplicate text after case and punctuation normalization. It reports counts without printing examples.

A single author supplied the annotations. No independent agreement study was performed. Some boundaries, especially those between a descriptive noun phrase and a restriction, admit other readings. The requests include fragments, informal prose and imagined references to absent context. Topic frequencies and label positions reflect composition choices. Use the material for structural training. It provides no independent test split or evidence of real-world prevalence.
