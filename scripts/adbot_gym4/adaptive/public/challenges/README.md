# Phase 3 reasoning contrasts

This public development diagnostic tests whether a verdict follows the facts that matter to the objective. Keep it separate from training, calibration and release evaluation. It can be published with the development materials. Exposure rules out using it as a blind panel.

## Population

The 162 scenarios cover 27 domains. Each has one objective, one target and two different evidence packets, for 324 rows. The paired rows represent alternative situations. Neither is a subsequent observation in the other situation.

| Pair type | Expected verdicts within a pair | Pairs |
| --- | --- | ---: |
| Directional | Match and nonmatch | 36 |
| Directional | Match and unknown | 36 |
| Directional | Nonmatch and unknown | 36 |
| Invariant | Both match | 18 |
| Invariant | Both nonmatch | 18 |
| Invariant | Both unknown | 18 |

Each domain has four directional pairs and two invariant pairs, with four rows per verdict. These counts reflect the design. They do not estimate class prevalence in live use. There are 145 single-passage rows, 103 with two passages and 76 with three or four. The packets cover terse declarations, linked facts, near misses, incomplete accounts, incompatible records and a few subjective requests. Changes include a role reversal, a restriction on an exception, a corrected measurement, evidence removal, an irrelevant fact and equivalent wording.

## How to run a comparison

1. Load `cases.jsonl` in the grading process. Pass only `objective`, `entity` and the ordered `passages` to the system under test. Preserve each passage's `subject` and `text`. Keep `domain`, `pair`, `change`, `label`, `evidence` and `reason` on the grading side. Never provide the backing file, sibling row, population totals or other arms' results to an evaluator.
2. Process each row in isolation. Use the same inputs and budget ceilings for direct assessment, critique and counterfactual review. Preserve the initial assessment before revision. A reviewer should form an assessment before seeing another verdict. Any facts imagined during review remain hypothetical.
3. Score each row on its three-way verdict and its set of passage indices. For a strict pass, both the label and the unordered citation set must equal the reference. Reject duplicate or invalid indices. Also report verdict accuracy and citation precision and recall separately. An empty reference contributes no positive citations. A missing prediction fails the row.
4. Group by `pair` only after grading. Require both rows to pass. Report directional passes out of 108 and invariant passes out of 54, including the numerator for each. Agreement on the same incorrect answer earns no credit. Count corrections and newly introduced errors against the initial assessment, along with unnecessary objections, unresolved cases and additional work. Keep paired rows together for resampling or other analyses.

## How the references were assigned

Take each passage as a statement about its named subject. First-person claims belong to that subject. Link a different subject to the target only through an explicit relation in the packet. Distinct names refer to different parties unless the material identifies them. Use the supplied scope, times, measurements and explicit assumptions in the objective. Apply ordinary arithmetic, unit conversions and the stated conditions. Leave unspecified facts open. A preference does not impose a requirement.

- **Match** requires support for every mandatory clause on at least one complete path, including any required absence. A viable alternative can suffice on its own.
- **Nonmatch** requires an explicit contradiction or facts that entail one. One disqualifying fact suffices for a conjunction. Every alternative must be ruled out to reject a disjunction.
- **Unknown** applies when the facts leave the decision open or the decisive accounts conflict. Give priority to an explicit applicable correction. Passage order, repeated copies and mere plans cannot settle a dispute.

The zero-based `evidence` indices identify the facts used to defend each decision. Cite supporting links in a chain, the decisive refutation, or the relevant partial information that exposes a gap. Include both sides of an unresolved disagreement. Four unknown rows have no passage bearing on the target question and use an empty list. The short `reason` is a grading note. Exact-set scoring is deliberately strict and can penalise a defensible extra contextual citation.

## Provenance and freeze

A separate Codex authoring agent wrote the fictional English scenarios, assigned the verdicts and citation indices directly, and reviewed each pair for scope and ambiguity on 27 December 2026 UTC. Its sources were the assignment and diagnostic brief. It did not inspect the repository, other panels, predictions or scores. No external model calls, web material, answer generator or simulation supplied the references. The same agent authored and reviewed the labels. When the panel was created, there was no independent second annotation or human adjudication. A separate agent subsequently read the unknown-order projection. The original author and second annotator share model lineage with the implementation agent. Treat the results as exploratory development evidence.

No entity, objective or verbatim passage is reused across pairs. No two packets share the same target, objective and set of subject-bound passages, even when passage order is ignored. These checks concern this file alone. Domain independence, semantic uniqueness and overlap with unseen material remain unverified.

The file uses compact UTF-8 JSON with one object per line and LF endings. The pair ID is the first 16 hexadecimal characters of SHA-256 over the compact JSON array of domain, objective and entity. Rows are sorted by SHA-256 of the array of objective, entity and ordered passages, independently of labels. Each passage stores subject before text.

Run the standard-library validator from this directory with Python 3.10 or later.

```sh
python3 -I -B validate.py
```

The validator checks the schema, input bounds, unique identities, citation ranges, pair structure, class counts and exact file digest. A successful run prints a JSON summary. A failure exits nonzero. The checks cannot establish semantic correctness.

| Frozen file | SHA-256 |
| --- | --- |
| `cases.jsonl` | `0810dd0a5bb56a651b092762cee16e00e45b77a26816f3739d7a07f5278008ca` |
| `validate.py` | `f59ffd1fb08d426422f203d9851bf85733754a8eb11da5ca7bde7f7f1dad651e` |
