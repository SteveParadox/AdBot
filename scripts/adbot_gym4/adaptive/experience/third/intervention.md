# Paired category evidence for the retired study

This post hoc diagnostic tests whether an explicit statement about item type changes an assessment. Each pair refers to the same named item. The first sentence affirms its category. The second inserts only the word “not” to deny it. Using the same direct construction throughout keeps the wording controlled.

Use each sentence as a separate hypothetical record in its own diagnostic condition. Retain the original request, listing and observed measurement in both conditions. The sentences supply no measurement or comparison result. The denial is a deliberate counterfactual. Neither condition revises the original answers or scores.

## Interface

`statements(objective, name)` returns `(affirmative, denied)` as two strings. Pass the exact objective and visible name from the index. The eight singular category phrases are hand-written. An unknown objective raises `KeyError`.

```sh
python3 intervention.py panel.jsonl | sha256sum
```

Omitting the filename selects the adjacent frozen panel. The command validates the panel digest and reads only the objective and visible index names for the pairs. It writes JSONL to standard output, sorted by the unique key `(objective, name)`. Each object has `objective`, `name`, `affirmative` and `denied` fields. Both trials share the same pair for each item.

The eight objectives yield 1,600 records and 3,200 statements. The 336,648-byte JSONL stream has SHA-256 `16502361dbe26b4a8e874ae2fa54d8543604fd519141722e3f37fdae2fbfad17`.
