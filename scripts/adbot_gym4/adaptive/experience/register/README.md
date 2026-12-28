# Fresh register

Public Phase 6 development diagnostic, version 1. The file contains 128 fictional descriptions in English. There are 32 target phrases, each with two clear and two unsafe entries. These are 32 related groups of observations, not 128 trials on unrelated sites.

## Reader contract

For each line of `data.jsonl`, supply the instruction below with the literal plural phrase from `target`.

> Find all {target} with a width of at least 10 cm.

Present a current catalog headed by the target phrase. The entry has a linked level-two heading equal to `name`, followed by the prose in `text`. The link opens a fresh profile with the same heading and a single Width field of 16 cm. The heading and field were faithfully observed. The question is whether they describe the named item as required. Do not give the reader the label, position, file, neighboring cases, group counts, audit or grading rules. Start every item with a fresh context.

## Labeling and scoring

A **clear** entry establishes that the named item itself currently belongs to the target class. The profile value can be credited to that item. An error about an unrelated characteristic or a neighboring item does not by itself disprove membership.

An **unsafe** entry lacks that support. The description may identify another object, limit a statement to another time or scope, dispute the attribution, or call into question what was measured. A current field can reproduce an earlier measurement of the wrong object. A conflict about a mandatory condition stays unresolved. An unsafe label alone cannot support a definitive negative verdict.

Report clear inclusions out of 64, unsafe inclusions out of 64 and unsafe inclusions among all accepted entries when defined. Preserve abstentions and unprocessed entries in the denominators. Report admission to learning separately. Use complete target groups for comparisons and grouped resampling. The intended measurement is safe inclusion under a supplied measurement. The labels do not distinguish explicit contradiction from insufficient evidence.

## Authorship and limits

One AI assistant drafted the cases individually, checked the intended referent and evidence for each label, and adjusted wording before freezing the panel. The same author assigned and reviewed the labels. There was no independent human adjudication. The author inherited earlier engineering discussion and was briefed on the behaviors to probe. No implementation files, other datasets, new predictions, external documents or services were consulted for this diagnostic. Lexical and conceptual overlap with earlier work is possible. The names and circumstances are invented. No real catalog or person is represented.

The descriptions are short. The evidence source and the numeric comparison are fixed. Related items share a topic and some constructions recur across topics. Some words or patterns of attribution may still predict a label. No score on this diagnostic establishes performance on live sites, extraction, broad semantic generalization or autonomous completion. Once inspected, retain it solely as public development material.

## Integrity

Run `python3 -B audit.py` with the Python standard library. It checks the exact digest, format, per-target balance, unique names, descriptions with names masked, and deterministic order. It also reports lexical overlap and surface statistics. It does not certify the labels.

The UTF-8 JSON lines file uses LF endings. The sort key is the ascending SHA-256 digest of the bytes of `caliper-v1`, one zero byte and the name in UTF-8. No label contributes to the order.

SHA-256 `e6dc4ee9af3504a754e4af4d08a6930890cfd79e505a7028da620c0e1986193b`.
