# Last catalogs

A synthetic development panel for studying whether a search strategy learned on one inventory transfers to another. All names, observations and measurements were written for this panel. The 16 domains use the reserved `.invalid` suffix. The inventories are static and read-only.

## Rebuild and check

Run in this directory with Python 3. The scripts use only the standard library. The published file was built and checked with CPython 3.12.14.

```sh
python3 generate.py panel.jsonl
python3 audit.py panel.jsonl
```

The generator overwrites its output path. It uses separate deterministic pseudorandom streams for article order, eligibility, measurements, component order and null feature assignments. The supplied JSONL fixes the exact order in case random sampling behavior changes across Python releases.

## Running a pair

Each UTF-8 line holds a `source`, a `current` inventory and an evaluation-only `group`. Start each pair with a fresh searcher. The source objective requests all qualifying names. The current objective requests exactly three qualifying names in a different category, using the same inclusive comparison on a different measurement.

Present the objective and index HTML. Resolve each absolute link against the current domain by serving just that entry of `details`. Keep `gold`, group labels, unopened profile contents and these construction notes out of the searcher's view. A source answer should cover all six qualifying items. Any three distinct qualifying names satisfy the current objective.

Each inventory has 12 articles and 12 profiles. Six measurements qualify, including one exactly at the threshold. Two of the first four qualify. The 16 eligibility orders are distinct. No measurements are shown in the summaries.

## Associations

A pair shares two recurring component descriptions. Each occurs on six articles per inventory, with exactly one of the two on each article. In each source, one component identifies all qualifying items.

| Current group | Pairs | Relationship to the source-associated component |
| --- | ---: | --- |
| Stable | 4 | Identifies all qualifying items |
| Changed | 2 | Identifies qualifying items in positions 1–6 and ineligible items in positions 7–12 |
| Null | 2 | Each component occurs on three qualifying and three ineligible items, including one of each in positions 1–4 |

The auditor imports no generator code. It reads the comparison and threshold from each objective, follows the links in HTML order, recomputes every match from the profile measurements and compares it with the stored answer. It checks page structure, names, link coverage, requested quantities, prefixes and group counts. It identifies both components from their frequencies in the lists and derives the source association before checking the current inventory.

## Limits

This is a small, public development set. Repeated tuning on it can inflate results. The equal counts, explicit component names and short pages make the signals easier to spot than in many natural inventories. The null condition balances the designated component only. Other wording or positions may correlate with eligibility by chance. The changed condition depends on index order, so shuffling cards changes the evaluation. The auditor checks structural properties and arithmetic. It cannot establish product realism, causal transfer or generalization to live websites.
