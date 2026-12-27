# Phase 2 development result

**Defer NLI qualification and threshold promotion.** Supplying all attributable evidence and preserving the request scope helped the small public panel. The improvement did not transfer to the broader development language panel. Use stable source pointers and retain opposing and wrong-party passages as context for independent checking. A literal name hit is insufficient proof of who acted. Maintain deterministic timeline, quantity, entity and provenance tests.

| Measure for linked full context | Phase 2 | Language |
|---|---:|---:|
| Rows, unique objectives, domains | 48, 16, 4 | 250, 100, 27 |
| Correct decisions, original instruction and all sources | 22/48 | 95/250 |
| Correct decisions, compiled interval and linked sources | 34/48 | 79/250 |
| Linked macro F1 and domain-bootstrap 95% interval | 71.5% [62.8, 80.1] | 27.9% [24.2, 31.9] |
| Attribution-flagged verdicts correct | 11/13 | 23/69 |
| Multi-requirement verdicts correct | 30/42 | 75/240 |
| Match precision and recall | 12/16 and 12/15 | 6/16 and 6/86 |
| Contradiction F1 | 75.0% | 37.7% |
| Wrong and appropriate abstentions | 6/29 and 11/19 | 122/172 and 48/78 |
| Suggested reference precision among decisive calls | 45/51 | 123/143 |
| Exact label and reference set | 18/48 | 38/250 |
| Positive calls missing mandatory references or wrong on label | 4/16 | 10/16 |
| Pre-scope probability ECE and Brier | 0.160 and 0.370, 48 rows | 0.492 and 1.036, 234 rows |
| Warm decision latency median and p95 | 49.8 and 67.1 ms | 66.2 and 155.3 ms |

See [all arms](tables.md), [artifact guide](README.md) and [raw metrics](run01/scores.json). Confidence intervals resample whole domains as clusters with replacement 2,000 times, seed 2606. Four clusters give especially fragile intervals. Do not pool the panels, treat these rows as blind or select a deployment threshold from them. Correct labels with an incorrect evidence set do not verify the conclusion. An unknown with a matching reference set can still lack a correct explanation. After inspecting the scoring schema, I added descriptive breakdowns by supplied flag, paired group and contradiction. The contradiction signal is final nonmatch or an explicit opposite-vote conflict. These are component diagnostics, separate from repository grades.

## What changed

- Filtering out passages lacking both a matching subject and an exact name mention corrected four phase 2 verdicts with no regressions compared with the scoped control. On language it corrected three and regressed one. A strict same-subject requirement lost useful third-party material. Adding back named sources improved exact label and evidence from 27 to 38 of 250 while regressing five net labels.
- Expanding the first disclosure to all linked passages corrected 13 and broke two phase 2 labels. On language it corrected 15 and broke 18. It improved exact label and reference agreement from 25 to 38 of 250. The paired macro F1 difference had 95% interval +17.4 to +38.2 percentage points on phase 2 and −3.8 to +5.1 points on language.
- The linked qualifier lost required references before scoring on five phase 2 rows. Thirteen raw proposals were wrong despite access to required evidence. There were no compiler failures or clarification requests there. On language, 14 rows failed compilation and 96 requested clarification. Of the 236 compiled rows, nine missed reference IDs, two lacked a linked context and 150 proposals were wrong despite receiving the references. Blocking ambiguous scope corrected 19, spoiled 22 and changed 11 other wrong predictions. A bad hypothesis, context loss and a mistaken model interpretation can yield the same failure. The no-clarification subset still gave 47/140 correct compared with 56/140 on the raw request.
- On language, 32/50 paraphrase groups agreed. Only 12/50 had both answers right and 4/50 also had exact evidence. Only 1/50 directional pairs had both labels right and 0/50 both exact. Worst-domain accuracy was 7/12 on phase 2 and 20% in ten small language domains. Per-domain confusion is in the scores.
- A fixed 0.8 top-score guard increased phase 2 accuracy by two cases, lost three strict outcomes and raised wrong abstentions from 6 to 9. On language it added 18 wrong abstentions and lost nine strict outcomes for no net label gain. Even among the language model's raw decisive proposals scoring at least 0.95, 23/42 were wrong. These softmax values measure response concentration and cannot safely substitute for calibration.
- Compiling the request into separate fragments reduced phase 2 match recall from 12/15 to 3/15. Fragment-only hypotheses can omit a shared predicate or antecedent. Segmenting observations preserved opposing readings but generated 77 cases of internal disagreement over 250 language rows, even though only nine carried the conflict flag. Per-observation analysis took 228.1 ms median and 540.7 ms p95 on language, with 1,356 pairs compared with 234 in linked. Batch-dependent quantization is another possible confound. This does not establish an advantage for direct classification outside the tested representations.

## Failure examples and recommendation

Public phase 2 row `0a1a45401f597f5eee` mixed properties of two subjects. Raw request scoring suggested match at 0.957, while linking restored unknown. Excluding the other subject's passage also dropped a reference necessary to explain the ambiguity. Row `2646810addb3123d9c` had conflicting current measurements. Full linked context proposed match at 0.886 despite the conflict. Public language row `01d6a02640697fc77931b8` had different dates for construction and first operation. The model suggested match at 0.977 while the operative event exceeded the deadline.

The smallest next controlled experiment is to maintain separate typed actors, events and quantities through verified comparisons, reconstruct complete propositions with their antecedents, then evaluate NLI strictly for ordering unverified candidate passages on fresh domains. Measure verified evidence found per fixed review budget, preserving contradiction visibility. No threshold, classifier, policy or dependency from these diagnostics should enter production.
