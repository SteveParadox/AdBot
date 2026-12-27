# P3 English directory qualification panel

This synthetic development panel tests whether a directory entry satisfies a user's list objective given only a few observed passages. Public release of the panel and results is planned after both the application and evaluation harness are frozen.

## Files

| File | Purpose |
| --- | --- |
| `projected.jsonl` | Shuffled evaluation input. Each row contains only `id`, `objective`, `entity` and ordered `passages`. |
| `cases.jsonl` | Answer file in pair order. Each row records `domain`, `pair`, `change`, `objective`, `entity`, `passages`, `label`, `evidence` and `reason`. |
| `map.json` | A dictionary mapping each opaque input ID to the corresponding zero-based row index in `cases.jsonl`. |

All files use UTF-8. Each JSON Lines file contains one complete object per line. Only the projected file belongs in a prediction run. The answer file and map allow scoring after predictions have been recorded. Each projection ID consists of 128 random bits encoded in hexadecimal. A uniform shuffle of the full observation list and the random IDs were independent of the answers. The supplied files preserve that draw.

## Design

The panel has 120 observations in 60 pairs across 15 subject areas, with four pairs per area. The 248 passages range from one to four per observation. The same objective and named target occur twice within each pair. Each observation represents a separate possible record. Combining passages across observations could change the answer.

| Pair type | Outcome combination, either order | Pairs |
| --- | --- | ---: |
| Directional | Match and nonmatch | 15 |
| Directional | Match and unknown | 15 |
| Directional | Nonmatch and unknown | 15 |
| Invariant | Two matches | 5 |
| Invariant | Two nonmatches | 5 |
| Invariant | Two unknowns | 5 |

There are 40 observations per outcome. Directional pairs change a relevant fact, its scope or the available support. Invariant pairs vary wording, presentation or incidental information while preserving the judgment. Some passages recur within a pair to hold the rest of the record steady.

The objectives include straightforward eligibility questions and requests that combine several conditions. Relevant distinctions include who supplies a service, which offering a statement describes, whether an exception applies, whether a time or price boundary is inclusive, and how quantities combine. Some answers depend on ordinary paraphrases, conversions or simple arithmetic.

## Judgment rules

Each passage has a `subject` and `text`. Claims apply to the named subject and the circumstances described. A statement about a related organization, another service or a different period cannot establish the missing fact for the target.

- **Match** requires evidence for every applicable requirement. An allowed alternative can satisfy a disjunction. A conditional requirement can be set aside when its trigger is demonstrably absent.
- **Nonmatch** requires a definite violation. One failed mandatory condition suffices. When alternatives are allowed, the evidence must rule out all qualifying alternatives.
- **Unknown** covers missing or incomplete support, unresolved contradictions and claims that belong to someone else. An omission alone leaves the issue open. A stated exception narrows a general rule, while conflicting accounts of the same terms with no priority remain unresolved.

The `evidence` array gives zero-based passage indices for a minimal justification. For an unknown judgment it includes pertinent partial facts or both sides of a conflict. Passages about other subjects are omitted from this array. A brief `reason` explains each decision.

## Review and limits

A single AI author wrote and judged each fictional observation separately from application development, without consulting the application, harness, other panels, external sources or system predictions. The author chose each outcome and supporting passage set individually. Scripts handled serialization, projection and checks. A second reading in projected order checked the labels and evidence indices against the original judgments. The same author performed both readings and could remember the originals. There was no independent second annotator or measurement of agreement between annotators.

Validation checked field sets and types, unique observations, two distinct sides per pair, shared objectives and targets, label transitions, domain and outcome counts, in-range evidence references and target attribution. The projection was checked for unique IDs, a one-to-one mapping onto all answer rows and exact preservation of each input and its passage order.

This is a deliberately balanced English development sample. Its short synthetic records and a single author's language may differ from real directories. The label proportions do not estimate real-world prevalence. The two observations in a pair share context, so the pair is the appropriate unit for resampling. Once published, the panel can support reproducible development comparisons. Performance claims about unseen records require fresh evaluation data.

## SHA-256 digests

| File | Digest of the complete file |
| --- | --- |
| `cases.jsonl` | `85d65358c56a5449390737d9052bc359e4dc1275975dc2b946e4a9707f9e6dc7` |
| `projected.jsonl` | `85f938aa8946f5f6fcff45da96024cb28ac27290d8011b875c2b730fe0a38b49` |
| `map.json` | `1201ebc4f920f18ffb840e6ea2625292940b0d1384b19878d8ebb925b52bee57` |
