# Does semantic relevance add information beyond shared wording?

On the 1,393 **public development** assessments, the integrated check recovered four matches and introduced no new unsupported matches. The count of correct semantic decisions rose from 1,279 to 1,283. The last development gate to pass was paraphrase recall on Newdev, up from 33/44 to 36/44. Each of the four corrections involved a different objective. Calibration and design used these public panels, including inspection of prior errors. Independent acceptance requires new evidence.

**PR #40 remains pending.** Independent generalization and additional withdrawal and retraction checks are separate gates. The public diagnostics here retain 110 errors, including ten unsupported matches. There are still eight missed Newdev paraphrases. The lowest objective F1 among the additional stress cases remains .375. This study does not establish unseen transfer, end-to-end task completion, or Stage 4 readiness. See the [implementation ledger](LEDGER.md).

## Scope and evidence

The [first plan](PLAN.md) was recorded in `08ffd65` and clarified in `bf57a35` before running the eight local alternatives. [The follow-up](LEXICAL.md) was registered separately at `d9f8c7d` after the first three asset results, including individual false positives on known catalogs. Both share all original [development gates](../calibration-v4/PROTOCOL.md) including the 72 companion controls, literal operations, grouped refits, weakest objectives, role exclusions, utility, unknown recall, precision and challenge requirements. This study additionally rejects any new unsupported member prediction, even if another row improves.

| Role | Source |
| --- | --- |
| Original full application baseline | `11015f2ed3d9f0a63a1f1e7f185f7372a018a094`, [signals and timings](../attachment/results/candidate/) |
| Development starting point | `34c52433cf21b229e29bb53c5dc4f8d79dfbdbf9`, membership-v4.2.1 with [identical public preparations](../attachment/README.md) |
| Probe projection | SHA-256 `1db1cafd6b7ee543da0295d880e672cfb1f7463585ba75d82294554d1de61b9e` |
| Supplemental asset and loader | `3721f43e712442a629ac525c7db7f98b0a976448`, [model sources and license](../../../../../backend/third_party/semantic_models/README.md) |
| Native policy | `265851d9474b0e1c2dee0f282398db1045bdc85a`, membership-v5 and paired-v16 |
| Integrated three-model replay | `02643f30f264a372b512ecd85ce5edc525b01c49`, identical backend tree to the native policy |
| Local asset set | `membership-v1-f7a8bc7dd0922b01`, 593,587,720 bytes of graph and tokenizer files |

The public semantic cases comprise 960 distinct record signatures, 122 objectives and 82 catalogs. A record can appear under multiple objectives. Another 129 literal category and tag assessments remained correct in the original replay and are excluded from semantic F1. Direct and literal assessments bypass the new expert. The reference reproduces all 1,393 archived semantic verdicts in each of the full, withheld-panel and withheld-catalog scoring modes. Each mode has one prediction per case. These are alternative fits to the same data and cannot be counted as independent trials.

For the full policy the base estimator retains its prior training population. The compact proposal fit uses 713 descriptions with an available pair slot in the four released training panels. These comprise 376 matches, 276 nonmatches and 61 unresolved observations. The coverage-conditioned regressions each use the members of the corresponding definite class only. Challenge, stress and companion rows stay out of all fits. The grouped refits exclude each complete release panel or catalog from both the base and supplemental estimators. The [reader](../alignment-study/transfer_alignment.py) rejects record signatures, catalogs or objectives spanning incompatible folds.

## What the runtime checks

The [source](../../../../../backend/app/agent/membership_rerank.py) accepts the complete observed description and request after the original evidence checks. Verified direct decisions and typed label-only classification do not use this path. The new check is unavailable when the two existing models consume all eight questions, including cache reuse. It cannot displace a scope, recipient or counterevidence check or rescue an unresolved audience, an explicit denial, or a decision that lacks the original identity and use evidence. It preserves positive decisions and does not reinterpret an unresolved probability at or above the original .55 boundary. When a required ranker call cannot run, the application returns an unavailable assessment. The worker still enforces its task and time reservations.

The chosen route handles alternative wording. If half or more of the request's distinct character trigrams already appear in the evidence, the original decision stands. A heavily shared phrase on an accessory, for example, could otherwise dominate a relevance score. For unfamiliar wording the ranker measures relevance of the complete description to a direct search for the complete subject. Two linear fits estimate the typical score of a member and a nonmember under that amount of shared vocabulary. If the expected member score is no higher than the nonmember score or the measured value is no closer to it, the original decision stands.

Passing that check still requires a compact estimate from structural, identity, use and rank evidence to meet the existing verdict rules. Every signal concerns one observation. The extra score has no independent factual authority. A category name, record, URL, domain, raw term or individual trigram never has a fitted coefficient. [The export](export/coefficients.json) contains 13 numerical input vectors, an intercept and two lines. [The per-request log](export/dispatch.jsonl) gives the evidence values used to recheck the application, including rejected proposals.

## Effects on the public panels

The F1 measure is the mean across objectives of the average of match F1 and nonmatch F1. Unresolved truth can generate false positives. An abstention on a definite case loses recall. The full model overlaps its own training examples. Both held-group columns are refits, and neither removes prior exposure by developers.

| Panel | Assessments | Prior F1 | Current F1 | Current correct | Held panel F1 | Held catalog F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 96 | 0.9491 | 0.9491 | 89 | 0.9365 | 0.9422 |
| Retired first blind | 390 | 0.9505 | 0.9505 | 369 | 0.9412 | 0.9447 |
| Retired reserve | 284 | 0.9335 | 0.9383 | 264 | 0.9265 | 0.9203 |
| Retired Newdev | 391 | 0.9251 | 0.9350 | 355 | 0.9350 | 0.9350 |
| Companion controls | 72 | 1.0000 | 1.0000 | 72 | 1.0000 | 1.0000 |
| Multi-sentence challenge | 64 | 0.9219 | 0.9219 | 59 | 0.9219 | 0.9219 |
| Constraint stress | 96 | 0.8003 | 0.8003 | 75 | 0.8003 | 0.8003 |
| All semantic cases | 1,393 | 0.9186 | 0.9220 | 1,283 | 0.9172 | 0.9172 |

Across all panels, F1 improved by .00343 with a descriptive paired 95% whole-catalog bootstrap interval of [.00082, .00694]. For Newdev, the corresponding change was .00996 [0, .02056]. These intervals use the prior study's seed and 10,000 draws. They do not account for selecting among multiple designs. The four changes also transferred to both grouped fits. The 64 additional challenge cases and 96 stress cases retained every original decision.

| Newdev metric | Prior | Current | Current 95% interval |
| --- | ---: | ---: | ---: |
| Mean balanced F1 | .9251 | .9350 | .9085–.9576 |
| Lowest objective F1 | .6042 | .6042 | Unestimated |
| Precision of asserted matches | 107/108 | 110/111 | .9507–.9984 |
| Definite coverage of decidable cases | 318/337 | 318/337 | .9136–.9636 |
| Correct decisions on decidable cases | 308/337 | 311/337 | .8894–.9468 |
| Correct deferrals on unresolved cases | 44/54 | 44/54 | .6916–.8962 |
| Functional paraphrases | 33/44 | 36/44 | .6804–.9049 |

Intervals on proportions use Wilson's method without cluster adjustment. The point estimates meet the development thresholds. The smallest accepted compact match estimate is .5604 against the existing .55 membership boundary. A model or tokenizer change could therefore reverse a recovery. For paraphrases, unknown recall and correct decisions on decidable cases, the lower endpoints are below those thresholds.

## Failed alternatives and costs

The [initial comparison](initial/manifest.json) evaluates each of eight pinned models separately, plus six corresponding no-encoder ablations across the direct and contrast eligibility sets. [The second comparison](followup/manifest.json) tests three lexical routes with five veto options per asset. Eight of these combinations repeat the first study's direct compact controls. All variants use the same 1,522 rows and budget rules. No additional cloud model, service, paid inference, generated text or browser action participates in these classification measurements.

None of the first 54 alternatives cleared all original development gates, even before the additional veto on new unsupported positives. Four reached the paraphrase requirement under the full fit. On the follow-up, eight of 120 alternatives passed in the full fit, fourteen in the catalog refits and four in the panel refits. Four survived all three configurations. These were the Mixedbread model with either majority-unfamiliar vocabulary route and either linear or monotone calibration, always requiring a score nearer the member expectation. The integrated variant reuses the same trigram coverage calculation and needs two simple lines. The more complex fit did not recover any additional cases. A DeBERTa-base alternative passed when fitted to all four training panels but failed when whole panels were withheld.

All four selected variants came from a follow-up motivated by first-pass errors. The runtime implementation began after those variants qualified while the most costly alternatives were still running. Their later scores did not displace the provisional choice. There was no selection against hidden acceptance data.

| Intervention on the direct compact Mixedbread proposal | Newdev paraphrases | New unsupported positives, full | New unsupported positives, held panel | New unsupported positives, held catalog |
| --- | ---: | ---: | ---: | ---: |
| Neither added safeguard | 37/44 | 7 | 8 | 7 |
| Restrict shared vocabulary only | 37/44 | 2 | 3 | 2 |
| Require a score nearer the expected member line only | 36/44 | 5 | 5 | 5 |
| Apply both checks | 36/44 | 0 | 0 | 0 |

These counts compare each policy against its own mode's reference. Additional errors in existing controls can disqualify a route even when the total F1 increases. [Selected checks](checked.json) retain paired comparisons, per-objective F1 and failure aggregates. [Base votes](initial/reference.jsonl) plus each policy's accepted record IDs reconstruct all individual decisions. The follow-up tables group policies with exactly identical decision changes and record their separate projected request counts. A key of `control` in that table means there were no changes.

### Exploratory cost

The primary comparison had 1,008 model-estimated descriptions, of which 828 had at least one open pair slot and 709 had two. The [detached model runner](probes.py) measured all affordable direct and contrast probes for training, including rows that would never gain in production. These costs are separate from normal classification. A row can have one or two probe calls. The reported wall latency includes both when measured. Resident memory is the Linux peak for each isolated process. The single-thread CPU runs shared a host with other tests, so latencies do not constitute a hardware benchmark.

| Alias | Evaluated pairs | Tokens | CPU s | Wall s | Median / p95 ms per row | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| marco | 1,537 | 42,161 | 9.45 | 10.82 | 9.9 / 24.9 | 101.8 |
| rr | 1,537 | 39,904 | 52.70 | 90.55 | 79.5 / 279.5 | 411.5 |
| gte | 1,537 | 42,187 | 85.04 | 142.87 | 137.8 / 355.6 | 289.2 |
| nli | 1,537 | 48,965 | 30.01 | 40.48 | 34.8 / 122.0 | 192.6 |
| debx | 1,537 | 45,343 | 60.02 | 70.87 | 66.5 / 146.1 | 450.8 |
| debc | 1,537 | 45,343 | 107.15 | 141.59 | 129.3 / 334.2 | 817.9 |
| debbase | 1,537 | 45,343 | 102.18 | 162.62 | 124.3 / 548.2 | 726.0 |
| modernlarge | 1,537 | 47,626 | 303.78 | 937.42 | 749.6 / 2951.1 | 551.1 |

The [comparative score receipts](results/) retain the per-call logits and tokens, elapsed time per row, setup CPU time and process peaks. Timings may differ substantially across runs.

### Application checks

The [integrated application replay](native/resources.json) used the complete worker assessor with all three pinned CPU models and no generative or external memory provider. The [signal ledger](native/signals.jsonl) has SHA-256 `7ba02d53e76494f18adefb1c19facf954f1cf726ba2c1df9e8125c688ad5d802`. Its 1,522 decisions, including 129 literal operations, agreed with the full projected comparison. The [timing ledger](native/timings.jsonl) reconciled exactly to the baseline plus the 31 new calls. None was unavailable. Stored model inputs in the development study are observations and numeric evidence features only.

| Complete application replay | Prior | Integrated |
| --- | ---: | ---: |
| Local pairs evaluated | 6,740 | 6,771 |
| Model input tokens | 193,124 | 193,915 |
| Cache hits | 18 | 18 |
| Most questions per assessment, including reuse | 8 | 8 |
| Batch CPU seconds | 583.401 | 585.875 |
| Inference-thread CPU seconds | 574.095 | 576.273 |
| Batch wall seconds | 1,082.261 | 883.483 |
| Median / p95 elapsed ms per assessment | 618.63 / 1,982.91 | 613.84 / 1,361.48 |
| Peak process RSS, KiB | 902,484 | 1,068,680 |

The observed increase was .46% in evaluated pairs and .41% in model input tokens. Cold resident memory rose by 166,196 KiB at the recorded peak. These process peaks exclude other workers and browsers. Wall time varied under host contention and does not establish a speedup. Median uses all rows, including deterministic decisions. P95 uses nearest rank. The native run and the historical baseline have zero browser actions, remote calls, generated tokens and billed inference cost.

The deployed supplemental asset adds 95,894,941 bytes of graph and tokenizer files to the optional installation. The selected policy projected 31 additional requests (791 input tokens) against 6,740 original model pairs (193,124 input tokens). The [differential check](partial/resources.json) used archived NLI features with 31 **fresh** ranker calls. Each logit, token charge and acceptance decision reproduced exactly. This took 4.051 inference-thread CPU seconds, 5.36 total process CPU seconds and 34.98 wall seconds, with no unavailability. This measurement includes cold initialization of the ranking graph. It is separate from a full three-model replay.

The [additional author diagnostics](authored/summary.json) reused their previous NLI inputs and assessed 36 model-estimated cases among 116 public examples. One additional fresh probe (23 tokens) ran. No verdict changed. The initial contrasts remained at 59/60 and the follow-up variations at 44/56. One real positive that reached the ranker stayed a nonmatch. These related author controls were excluded from every fit and from the principal development scores.

[Two](fixture-first.json) [classification-only](fixture.json) checks projected the original 119 synthetic directory entries directly from the fixture HTML. In both runs all 23 expected entries matched and all 96 others were excluded. Typed labels resolved 96 rows. The other 23 used primary entailment. Each trial needed 14 distinct model pairs, 316 cache hits, 274 input tokens and zero reranker calls. The first instrument used a local copy of the projection and the second used [the packaged command](fixture_cost.py). The trials do not measure browsing, navigation, recovery or site-level task completion.

The 22 new ranking regression tests passed. A separate run of 627 previously available tests passed with three warnings and 65 browser tests deselected. These are local focused gates only. No result here certifies independent generalization or authorizes a merge.

## Reproduction

Use Linux x86-64, Python 3.12.14, NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. Install the explicitly selected offline bundle in the worker environment as described in the [setup instructions](../README.md). For this experiment separately stage the eight comparator directories at their exact [pinned revisions](../model-study/manifest.json). Place every file in each published owner/repository directory under its basename, including the model card, config, tokenizer and graph. The runner checks every size and SHA-256 before opening any graph. No graph or tokenizer is in Git. Use a checkout with the study's commit history, and retain its calibrated source and definitions for reproduction.

From the repository root, run the following with an available CPU slot, an existing local asset directory and a new output directory. A full native rerun is optional and separate from the comparative diagnostics.

~~~bash
d=docs/intelligence/stage4/semantics/encoder-transfer
nice -n 16 taskset -c 3 bash "$d/reproduce.sh" /path/to/local-assets /tmp/new-comparison --full-runtime
~~~

The [script](reproduce.sh) reconstructs both source trees, computes detached probes before grading and compares the frozen coefficients, grouped grades and supplementary decisions. It validates the original evaluation source and all score receipts. Timing bytes and hardware throughput are not used for parity checks. The [runtime driver](runtime.py) preserves 64-row batches, 512-pair and 180-second batch limits, the eight-question per-record ceiling, the 160-token pair limit and the original frozen benchmark inputs. It verifies exact changes against the recorded votes and charges. To verify the archived native replay from the repository root without loading the models, run

~~~bash
d=docs/intelligence/stage4/semantics/encoder-transfer
work=$(mktemp -d)
rev=02643f30f264a372b512ecd85ce5edc525b01c49
git archive "$rev" backend | tar -xf - -C "$work"
python -IB "$d/runtime.py" --backend "$work/backend" --revision "$rev" --out "$d/native" --mode verify
~~~

For focused backend verification use the installed worker environment. Both processes should disable every generative or external memory provider.

~~~bash
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
cd backend
nice -n 16 taskset -c 3 python -B -m pytest -m 'not browser' -q --tb=short tests/test_membership_rerank.py
nice -n 16 taskset -c 3 python -B -m pytest -m 'not browser' -q --tb=short \
  tests/test_membership*.py tests/test_clause_conflicts.py tests/test_offline*.py \
  tests/test_directory*.py tests/test_classification*.py \
  tests/test_{category_enumeration,inventory_conditions,inventory_permissions,structure_discovery,structured_categories,structured_grounding,structured_source_generation,unseen_category_transfer,xavkit_benchmark}.py
~~~

The 627-test run preceded addition of the new file. To compare its historical count, pass `--deselect=tests/test_membership_rerank.py` or collect the two groups together and compare against their sum. Later revisions may introduce additional cases.
