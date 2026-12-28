# Fictional catalog pairs

This public development panel contains eight JSONL records. Each pairs a source catalog with a current catalog in a different product category. The source asks for all qualifying names. The current task asks for exactly three. Every catalog has twelve items, six of which meet one inclusive bound. Each includes the bound itself and a value one unit to either side.

## Reproduction

Run these commands in this directory with Python 3. The scripts use only the standard library. The checked copy was generated with CPython 3.12.14 and seed `87104529`.

```sh
python3 generate.py panel.jsonl
python3 audit.py panel.jsonl
```

The generator accepts an output file path and overwrites it. The audit reads the supplied file directly, without importing the generator. It parses the HTML, reads the comparison and unit from each goal, recomputes each result from its detail page and checks the pair relationships. It prints the file's SHA-256 digest on success.

## Design and limits

The objective and listing are the starting material for each task. Each listing link opens a single measurement page. The `gold` maps and `group` field are for scoring and analysis. Keep them outside the task view.

The source and current catalogs share the two physical cue phrases, the unit and the comparison direction. The category, question wording, measurement, threshold and layout change. The listing moves the description from one side of a short list of parts to the other. The names come from shared syllable pools. The pairings reuse English comparison phrases, four HTML layouts, a common detail format and repeated sentence forms within categories.

In three pairs the source cue association persists. In three it reverses after the first four current items. In two the current cues and outcomes occur in all four combinations within each block of four. Every opening block contains two matches, and both later blocks are mixed. Across the eight catalogs in each role, each position has four matches. Each position also has both outcomes in every group, so the two neutral catalogs in each role have complementary orders. Source and current outcomes agree at half of the corresponding positions overall.

The Codex subagent `novel_families` wrote the catalog content, generator and checks from a supplied design brief. It used no other panels, implementation files, evaluation results, outside sources or additional model calls. The checks share the author's interpretation of the brief. The sample is small, synthetic and public. Repeated language, controlled order and deliberately strong cues limit what results can imply about unfamiliar sites or natural catalog browsing.
