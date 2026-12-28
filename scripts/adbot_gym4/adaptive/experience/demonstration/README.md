# Paired catalog development panel

This public synthetic fixture contains eight pairs of read-only browser tasks. A separate coding agent wrote the item names, observations and measurements from the task specification in a dedicated directory. The author did not inspect the candidate implementation or private evaluation panels and used no external sources. The objects are fictional. Any similarity to real products or names is incidental.

## Reproduction

Run these commands from this directory with Python 3.9 or newer. Both programs use only the standard library. The generator replaces its output file.

```sh
python3 generate.py panel.jsonl
python3 audit.py panel.jsonl
sha256sum panel.jsonl
```

The initial panel has SHA-256 digest `6814c0c553412683481c2fa41c62c7ea0bf4136c85db81e9ad3e7823630d7e3a`. The generator has no clock or random input. It derives opaque detail paths from item names alone.

## Local use

Each line contains one source case, one current case and a group designation. Present each case's objective to the reader. Serve its `html` at `/catalog` and its `details` map at the listed relative paths. Keep the same origin and replace the route contents between the two cases. Keep the group, labels and unvisited details outside the reader's inputs. The JSONL file itself contains the answer key.

The source asks for every match. The current task asks for exactly three. Both requests in a pair use the same inclusive comparison. The objects, page structure, field, unit and threshold change. All 16 catalogs have 12 entries with six matches, including one at the threshold. Two of the first four entries match in each catalog.

## Visible features

Each summary reports a repeated physical feature and an individual observation. Each repeated feature occurs six times per catalog. The grouping refers to this feature within each catalog, independently in the source and current tasks.

* Four stable pairs keep the same association between the feature and eligibility throughout the catalog.
* Two changed pairs reverse the association after the sixth entry in document order.
* Two null pairs have three matches and three exclusions for each repeated feature.

Document order describes the fixture. A reader can visit details in any order. The null condition balances only the designated feature. Incidental patterns in natural language or rendering may remain.

## What the audit establishes

The same author wrote a separate checker that imports no generator code or tables. It parses the objective, visible headings, summaries, links and measurements before comparing its decisions with the supplied labels. It also infers groups from repeated phrases and verifies structure, uniqueness, boundary cases and balance. The checker accepts the narrow English grammar and well-formed HTML subset used here. It does not exercise a browser, a server or an agent.

This small, deliberately balanced panel tests controlled behavior. The two tasks in a pair share a request pattern. The 192 item decisions should not be treated as independent trials of generalization. An initial result can be called blind only for a candidate fixed before disclosure. Once the panel or its results inform tuning, further scores on it are development results.
