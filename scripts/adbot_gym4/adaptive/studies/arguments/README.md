# English argument linkage on development material

**Keep this study offline.** Grammatical dependencies separated 59 of 64 source pairs. On the unlabeled transfer inputs only 67 of 466 passages attached an explicitly named candidate to an objective verb. Of those, 39 linked the candidate as a patient, 25 as an actor and 3 as an indirect argument. A subject-only filter would drop much of the observed linkage. Nothing in these counts establishes whether a claim is true, current, attributable or sufficient.

## Replay

Use a disposable Linux CPU environment with Python 3.12.14, spaCy 3.8.11, en_core_web_sm 3.8.0, Thinc 8.3.11 and NumPy 2.2.6 already installed. No application dependency, server, network, credential or model download is needed. From this directory, with the directory copied to `scripts/adbot_gym4/adaptive/studies/argument`, run the following commands. Supply a fresh output directory in place of `/tmp/argument-replay` when needed.

```bash
sha256sum -c freeze.sha256
sha256sum -c supplement.sha256
python -I -B check.py
python -I -B study.py --public ../../public --out /tmp/argument-replay
python -I -B supplement.py /tmp/argument-replay ../../public
python -I -B check.py /tmp/argument-replay
```

Omit `--public ../../public` from `study.py` for just the synthetic test and skip the optional supplement. To reproduce transfer aggregates, add `--transfer "$READING"` to the study and append `"$READING"` as the last argument to the supplement. This requires the separately authorized unlabeled development input. It is omitted from this directory. Public and synthetic replays check only the data they process. The full measurement was repeated locally and yielded a byte-identical `report.json`. The public-only and synthetic-only primary replays also matched. Timing is machine-dependent.

## Design and results

[Protocol](PROTOCOL.md), [probes](probes.tsv) and [primary code](study.py) were frozen before scoring. The digest file allows checking integrity. It has no independent timestamp witness. The same coding agent wrote all 64 English contrasts, labels and implementation. Each pair supplies a query with the desired grammatical heads and two independent candidate sentences, positive first. Each source is tested in isolation. Both sources selected and neither selected each fail the pair. The eight construction families have eight pairs apiece, with 64 distinct queries and 128 distinct sentences. This synthetic diagnostic bypasses objective interpretation. No application baseline, blind evaluation, training or production activation occurred.

| Selection method | Target alone | Both | Foil alone | Neither | Retrieved targets / 64 | Retrieved foils / 64 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lemmas anywhere | 0 | 62 | 2 | 0 | 62 | 64 |
| Order with passive and dative alternatives | 32 | 26 | 1 | 5 | 58 | 27 |
| Direct grammatical dependencies | 48 | 0 | 0 | 16 | 48 | 0 |
| Expanded dependencies | 59 | 0 | 0 | 5 | 59 | 0 |
| Order and Expanded both required | 57 | 0 | 0 | 7 | 57 | 0 |
| Voice-aware order, post hoc | 40 | 18 | 1 | 5 | 58 | 19 |

Expanded gained 28 exact pairs and lost one against Order. Resampling the eight families gave a central 95% range of +6 to +48 pairs out of 64. This describes sensitivity to construction mix. Direct to Expanded gained 11 pairs, six in coordination and five in relative constructions. Agreement lost two true sources and removed no additional foils. Zero observed foils on 64 authored distractors provides little evidence about rare errors.

The original Order arm permits an active subsequence inside a reversed passive. A [separately registered sensitivity check](SUPPLEMENT.md) gated that choice by participle tag and auxiliary order. This control gained all eight simple passives. Expanded still gained 20 pairs and lost one against it. All arms shared the same tokens and lemmas on the probes, and Order gave identical results using the dependency pipeline's lemmas.

### Missed sources

Rows count from 1 after the [TSV](probes.tsv) header. The [supplement](supplement.json) includes positive parses as surface word, case-folded lemma, fine tag, dependency and zero-based head index.

| Row | Mechanism |
| ---: | --- |
| 25 | The tagger treated Ines as plural and the lemmatizer reduced the name to *ine*. |
| 30 | The parser attached *by Enid* to *trick*, so the predicate lacked an agent. This was the sole regression against Order. |
| 58 | The parser gave *whom* and *mason* subject roles and left the object unbound. |
| 62 | The object *that* had the IN tag. The experiment only expands WDT and WP as relative pronouns. |
| 63 | *Dyeing* was tagged as a noun and attached to *silk*. |

### Coverage on unlabeled inputs

Each panel supplied only objectives, candidate names, passage subjects and raw text to the analysis. No answers or model decisions were consulted. A metadata match requires literal equality of subject and candidate. A surface mention requires the exact candidate spelling at token boundaries. A reference is either. A link requires the root of such a mention to fill a normalized grammatical role at a verb. An aligned link also requires that verb lemma somewhere in the objective. Each cell counts passages once. All data here measure coverage. No correctness labels are available.

| Panel | Rows | Passages | Same subject | Mention | Reference | No reference | Direct links | Expanded links | Aligned expanded links |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 2 | 48 | 87 | 78 | 1 | 78 | 9 | 1 | 1 | 0 |
| Language | 250 | 471 | 274 | 165 | 437 | 34 | 51 | 54 | 7 |
| Transfer | 222 | 466 | 10 | 336 | 346 | 120 | 143 | 146 | 67 |

Among referenced passages, expanded links reached 1/78 (1.3%), 54/437 (12.4%) and 146/346 (42.2%). Requiring a shared verb as well reduced these fractions to 0/78, 7/437 (1.6%) and 67/346 (19.4%).

Across rows, a reference occurred in 48/48, 248/250 and 206/222. Any expanded link occurred in 1/48, 46/250 and 112/222. An aligned link occurred in 0/48, 7/250 and 57/222. A hard filter on aligned links would leave 165 transfer rows without a source. First-person descriptions and other implicit references can carry useful information even when the candidate's name never appears.

| Panel | Subject at any verb | Direct object at any verb | Both on same verb | Expanded actor and patient at same verb | Named actor | Named patient | Named indirect | Named actor / patient / indirect on shared verb |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Phase 2 | 76 | 42 | 40 | 41 | 1 | 0 | 0 | 0 / 0 / 0 |
| Language | 405 | 314 | 278 | 290 | 33 | 20 | 1 | 6 / 1 / 0 |
| Transfer | 417 | 292 | 271 | 288 | 79 | 64 | 3 | 25 / 39 / 3 |

The transfer panel had 339 mention occurrences. The parser attached 111 as active subjects, 19 as passive subjects, 48 as direct objects and 60 as objects of prepositions, with 101 in other roles. These raw counts include copulas and repeated mentions. Among 814 lexical verb occurrences, 377 had both a normalized actor and a patient, 199 had only an actor and 135 only a patient. Of 128 expanded passive predicates, 100 lacked an explicit recovered agent. Inferring an actor from a passive subject would be unsafe.

Parser-free co-occurrence of a mention and shared verbal lemma reached 0, 31 and 161 passages in panel order. With parser-conditioned part-of-speech annotations, the corresponding counts were 0, 33 and 165. Only 0, 7 and 67 satisfied attachment. Across all 1,672 documents, 357 had part-of-speech differences and five had lemma differences. Token boundaries and fine tags agreed throughout. The broader pipeline changes affect the panels even though the probe annotations agree. [Full counts](report.json) include per-predicate, passage, objective and row denominators, filtered input hashes, errors and paired changes. Absent count fields mean zero.

## Cost and provenance

Each primary worker used one pinned Linux CPU, single-threaded numerical libraries, no NER and 1,672 unbatched documents including repeated objectives. Wall time includes analysis and sample preparation. Per-document latency covers the model pipeline. The lexical worker ran first and the file cache was uncontrolled. These are observed process costs from one run, including multiple probe arms per worker.

| Worker | Import and load | Model total | Model p50 / p95 | Wall | CPU | Peak RSS |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| Parser excluded | 1.858 s | 6.313 s | 3.116 / 6.612 ms | 8.446 s | 8.025 s | 128,552 KiB |
| Parser included | 1.235 s | 7.813 s | 4.041 / 7.677 ms | 9.528 s | 9.505 s | 129,500 KiB |

[Cost details](cost.json) include source matching times. The optional supplement loaded both configurations together, requiring 21.763 s wall time, 21.399 s CPU and 173,144 KiB peak RSS. The installed spaCy and model package file manifests list approximately 117.5 MB and 15.2 MB respectively, excluding dependencies. Both local distributions declare MIT. Explosion's English model metadata credits commercially licensed OntoNotes 5, the ClearNLP conversion reference and WordNet 3.0 under its own license. No weights, corpus or package files are redistributed. Versions and active model hashes are in the report.

## Decision

Retain parser output as an offline hypothesis for prioritizing evidence. Preserve explicit names and source spans, consider both directions of participant linkage, and retain competing and unlinked passages for review. A *to* phrase can indicate direction, a *by* phrase can indicate place, and additive coordination can describe a collective action. This study cannot decide semantic roles in those cases. It does not resolve identity, ellipsis, polarity, modality, time, contradiction or source authority. The next experiment needs independently labeled span and role links on fresh material, especially passive recipients, relative clauses, prepositional objects, mixed coordination and unspoken subjects. Compare evidence precision and recall at the same review budget before considering runtime use.
