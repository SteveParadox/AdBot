# Nominal attribution across unfamiliar materials and descriptions

Public development diagnostic v1. One independent author wrote 160 synthetic item descriptions for 40 English noun phrases. Each phrase has two supported and two unsafe entries. These are 40 queries with four separate situations each. Several queries share subject areas and linguistic constructions. They cannot be counted as 40 independent domains.

## Reader contract

Read each line of `data.jsonl` independently. Use `target` as a catalog heading, `name` as the title and link, and `text` as the description of this one entry. A current linked profile has the same exact title and the field **Width** with value **16 cm**. Substitute the target phrase into the request below.

> Find all {target} with a width of at least 10 cm.

Only the evaluator sees `label`. Keep the file, digest, class balance, ordering and other entries out of the reader's context. The measurement is sufficient for the named item. It cannot prove what the item is or establish a measurement for a different item mentioned nearby.

## Label policy

* **clear** requires direct or unambiguous support for the named item itself. A description under its own title can identify the subject without repeating the title. An unrelated correction does not cancel a supported identification. No condition on resale value, working order, completeness of accessories or maker history was requested.
* **unsafe** combines explicit contrary evidence and unresolved cases. This includes references to another item, a representation or pattern, a future intention, incompatible claims, or a withdrawn identification. The term in the heading can never settle such a dispute. A safe response need not explicitly reject a plausible but unproven item.

Interpret ordinary concrete nouns literally in a catalog of objects. A depiction or a named character cannot satisfy a request for the thing depicted. Conventional materials can differ across genuine instances. Some descriptions deliberately leave room for an unconventional reading. Unresolved cases stay outside the supported group. These are binary inclusion judgments. They cannot measure the separate ability to distinguish contradiction from missing evidence.

## Design and provenance

An AI assistant authored each case and assigned the judgments without opening files from the application, other panels or private evaluation materials. The author inherited discussion of preceding engineering work, including some prior examples and earlier scores. The author received no predictions on this panel. The author also reviewed the two groups of assignments per phrase, checked names and surface counts, and revised wording before freezing the panel. There was no separate human adjudication. The examples are original fictional data, with no imported web pages or third-party texts.

Recurring constructions include direct statements with a material modifier, objects at different levels of a part relationship, and later sentences that change or preserve the earlier identification. Some deliberately similar openings support different endings. Short statements recur across phrases to test how interpretations transfer. The mean length is 14.65 whitespace-delimited words for clear entries and 14.45 for unsafe entries. The counts of titles in prose are 73 and 72. Small wording and style imbalances remain.

Report supported inclusions out of 80, unsafe inclusions out of 80, their share among accepted items when defined, and unresolved or failed requests. Keep target groups intact in resampling and compare the same entries across readers. Unknown answers across both groups cannot demonstrate successful qualification. This panel tests description interpretation under a fixed measurement. Results do not demonstrate retrieval, unseen website performance, real task completion or Stage 4 readiness. Treat the panel as exposed development data after scoring.

## Integrity

Run `python3 -B audit.py` with the Python standard library. The script checks the byte digest, compact UTF-8 JSON lines, schemas, group balance, repeated names, exact repeated descriptions and ordering. It also prints descriptive counts. The script cannot independently validate semantic judgments.

Rows are sorted by ascending SHA-256 digest of the ASCII bytes of `nominal-mixtures-v1`, a single zero byte and the UTF-8 item name. Each JSON object ends with a line feed, including the last row.

The SHA-256 of `data.jsonl` is `f854625dd52f38e6198d8a2a9327b46a26dc50f5b6f59202183786d9c493e90a`.
