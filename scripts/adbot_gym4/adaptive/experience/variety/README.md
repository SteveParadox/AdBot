# Reading across unrelated catalogs

This public development panel tests whether observations from a first catalog help a reader find three qualifying items in a second catalog. Each line of `panel.jsonl` contains a source catalog, a current catalog and the condition for that pair. The source asks for all qualifying names. The current task accepts any three distinct qualifying names.

## Authorship and scope

An AI agent wrote the catalog descriptions, invented names, instructions, generator and audit from the panel brief. The agent worked independently of the browser implementation, other panels and model results. No external data or network requests were used. All domains end in `.invalid`. All measurements are synthetic. Any resemblance to real names or collections is incidental.

For a browser run, serve the index and its linked details from the supplied HTML in a local fixture. Give the reader the objective. Keep `gold`, `group`, the generator and the unvisited details outside the reader's observations. Only a detail page supplies the measured amount. There are no forms, scripts or external resources.

## Design

Each pair changes category, domain, measurement field and unit while preserving the inclusive comparator. Every catalog contains 12 entries with six qualifying items, including one exactly on the threshold. Each consecutive block of four contains two matches. For each role and block, the generator independently shuffles two copies of all six ways to place two matches. Every position is equally represented across the panel. No individual position is designated as a match or a miss.

Each pair has a distinct pair of incidental descriptions, such as the paper used for an archive copy. In the source, one description always accompanies a match and the other always accompanies a miss.

| Condition | Current entries 1–4 | Current entries 5–12 | Pairs |
| --- | --- | --- | --- |
| Stable | Same association | Same association | 4 |
| Changed | Same association | Reversed association | 4 |
| Neutral | Independent within each block | Independent within each block | 4 |

Within each condition, the panel crosses both threshold directions with the presence or absence of supporting lists. Six pairs include lists in both catalogs. The list stays constant within a catalog. The names, paths, measurements and prose layout use separate seeded random streams.

## Reproduction

Run these commands in this directory with Python 3. The supplied file was generated with CPython 3.12.14 using only the standard library.

```sh
python3 generate.py panel.jsonl
python3 audit.py panel.jsonl
sha256sum panel.jsonl
```

The audit reads the generated JSON and parses its HTML independently of the generator. It reconstructs each comparison from the objective, checks the linked amount and unit against the label, then checks the cue associations and position counts.

## Limits

These examples are public and deliberately small. The descriptions repeat verbatim within each pair. A reader can infer an association from the current pages alone, and a reader who knows the block design can exploit position counts. Compare runs with and without the source on the same current catalogs to assess the contribution of prior observations. Performance here alone cannot establish generalization to unfamiliar sites or naturally changing associations.
