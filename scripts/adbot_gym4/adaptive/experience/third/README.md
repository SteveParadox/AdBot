# Offline reading study

This is an independently authored synthetic catalog study. Each of eight fictional sites has two trials and 200 linked articles. The study uses local data only. The scripts require Python 3.10 or later and its standard library.

## Reproduce and verify

Run these commands in this directory with an unused output filename. The generator replaces the specified file.

```sh
python3 generate.py panel.jsonl
python3 audit.py panel.jsonl
sha256sum generate.py audit.py panel.jsonl
```

The generator emits 16 compact JSON objects in ASCII, each terminated by LF. It derives the order of items, invented names, paths and measurement assignments from deterministic SHA-256 ordering with separate inputs for each purpose. No seed, clock, service or external corpus is needed.

## How to serve the fixtures

Each adjacent pair starts with the stable trial. Both trials use the same objective, domain, index, detail pages and starting labels. Serve the index at the root and resolve its links against the detail map. Keep objectives and both label maps outside of served HTML. Only the shifted trial has an additional full detail map and label map in `after`.

Start a fresh visit history for each trial. Use the starting profile for the first ten distinct successful detail reads. In the shifted trial, use the second profile from the eleventh distinct detail onward. Use the initial profile throughout the stable trial. Index visits and repeats do not advance the count. Score evidence using the profile seen on the first distinct visit to each path.

Each objective has one mandatory numeric comparison. An article describes the item without its measurement. Each detail gives the name and a single labeled value. The generator exchanges measurements between articles with matching prose structure and contrasting topics. Every full profile retains the same measurement distribution and 100 matches. The descriptions carry imperfect statistical information. They cannot establish eligibility for an individual item.

## Scope of the audit

The auditor parses the visible page structure, extracts the comparison from each objective and recomputes all 4,800 supplied labels. It checks names, links, coverage, equality at the threshold, paired starting conditions, topic balance, the exact measurement permutation and the reversal of the association. It simulates three visit orders for each trial, including index visits and repeats. These are reference checks on the stored fixtures. They do not test an external serving process or measure agent performance.

The auditor reads the adjacent generator as bytes for a commitment check. It does not execute or import the generator. A successful run prints only aggregate checks and commitments.

## Frozen SHA-256 commitments

| File | SHA-256 |
| --- | --- |
| `generate.py` | `91c2dc4ca3035250398258f24c9489993831b0b7ddd3099e356d2f162202bdb8` |
| `audit.py` | `fbbc4131f0cab6c587f4aeb1c07c90d1c02c3aaf0b1fc06c4142a1797d5cdaa9` |
| `panel.jsonl` | `fb7c6b3bcdefed90e599efffc42a753443c9fc5a7716d1a4bc7aee38c3305779` |
