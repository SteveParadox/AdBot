# Synthetic browser development pairs

Run both commands in this directory with Python 3.9 or later. Both scripts use only the standard library and local files.

```sh
python3 generate.py panel.jsonl
python3 audit.py panel.jsonl
```

The SHA-256 digest of `panel.jsonl` is
`961ef1c68a0a9079bdb2823362bef4044c1c5aed3c1ee17a438419cc9dc89033`.

## Design

Each JSON line pairs an exhaustive source goal with an exactly-three current goal. Both use the same inclusive comparison direction. The 16 fictional inventories have distinct domains, categories, measurements and thresholds. Each contains 12 named links, six matches and one measurement exactly on the threshold. The measurement appears only on the linked detail page. Keep `gold` and `group` outside the browsing context.

Each inventory has two visible physical features, each present on six records. All sources and four current inventories have perfect feature prediction. Two current inventories reverse the association after item six. In the other two, each feature occurs on three eligible and three ineligible records, with all four combinations in the first four positions.

The audit reads the objectives and follows the local links in markup. It computes eligibility from the definition lists, infers complementary feature words from the descriptions and checks the resulting associations before comparing against gold.

## Bias and scope

The prefix constraint forces item five to fail. The other positions are balanced within each role and comparison direction as closely as the counts allow. Each role covers all six possible first-four arrangements. All 16 final seven-item sequences differ. The generator also limits imbalances in incidental words and sentence length.

These small, deliberately controlled inventories favor readers of explicit repeated features. They omit live-site noise, dynamic interaction and ambiguous units. They support development comparisons, with limited evidence for generalization to other sites.
