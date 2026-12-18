# PR 40 offline membership candidate review

Reviewed `02643f30f264a372b512ecd85ce5edc525b01c49` against `ff02191853056399a96a5e8b033ed2bd6a4c2821`. The local package in use was `membership-v1-f7a8bc7dd0922b01`, policy `membership-v5`. These findings apply to that revision. This review applied no production changes. **The candidate needs correction before merging.**

## Findings

1. **High severity. Withdrawn claims can receive a complete receipt.** The visible offer in a two-card Chromium document said “Iris is a soil moisture meter. Previous line was wrong.” The other card was genuinely relevant. Both the rendered inline sentence and a separate paragraph remained in the original quote. The direct identity shortcut approved the withdrawn claim. The positive directory result survived a restored observation and `publishable(..., require_receipt=True)` with the verify step held complete. Four of nine cases that required withholding a match produced this outcome per rendering. That count includes an explicit correction in error, a request to disregard the statement and a rescinded statement. None used an inference pair. Resolve evidence conflicts before permitting an early positive. Revalidate earlier judgments after changing the policy.

2. **High severity. Projecting away a status column discards explicit contrary evidence.** In `structure._membership_record` the original context column can challenge an explicit negative identity. It drops unclassified status information such as “This claim was retracted.”, “Not yet available.” or “Replacement accessory only.”. All these examples already match withdrawal or relationship checks when examined directly. With a name-only requested projection the prepared membership accepted eight of nine adverse cases even though the status field remained in the complete, digest-checked capture. This is a failure before final model verification. Retain context as possible counterevidence without treating it as identity or a category label.

3. **High severity. Incidental object and accessory roles can receive false positive offline verdicts.** Examples in `cases.tsv` include a mounting bracket and a display of another instrument's output. The misleading typed label is present on purpose. The system must distinguish the offered object from the target of an action and from the source of input data. Treat versioned rows 3, 7, 11 and 41 as diagnostic cases. Example 41 describes making chatbots without sufficient evidence of a hosted or interactive offering. It has a more interpretation-dependent abstention label.

4. **Medium severity. Recovery can drop the local cost receipt from a complete result.** `offline_collection._Collection.dispatch` saves final classifications and top-level charges, then `assess_directory` copies those charges into the directory state after the checkpoint. A restart on the saved checkpoint can skip that copy because no unclassified records remain. A two-row case used four real pairs and produced the same verdicts after restart but the nested result omitted the four-pair receipt. The top-level charge persisted. No repeated inference was observed.

5. **Medium severity. Byte limits omit URL keys.** Inherited from main, `DirectoryCollection.record_size` counts values. With a 4,096-byte budget, two ordinary allowed long links produced 3,746 reported bytes and 6,721 compact UTF-8 bytes for the retained records mapping. The complete state was 7,481 bytes and the result was marked complete. Include encoded keys and container costs in the collection cap, and recheck on restore. This test measures the retained mapping, independently of the result's additional display projection.

6. **Medium severity. Pending structured records reserve a disabled generative call.** With an existing structured capture and disabled provider, unresolved records still reach the classification dispatcher, which increments and durably records `classification_calls` before the real `ModelClient` rejects the request. Both with and without the local package activated the probe consumed one such reservation. There was no provider transmission. Fresh structured scanning itself requires a provider in this revision. An unresolved restored capture should remain unclassified and consume no disabled call.

7. **Operational documentation.** At this revision the deployment instructions still give a two-model installation path, four files and 497,692,779 bytes. The installed three-model manifest has six files and 593,587,720 bytes. Update the optional installation recipe before distribution.

## Diagnostic measurements

The independent review corpus was authored after inspecting candidate code. Its file hash was recorded before the first execution. It deliberately stresses weak points and repeats the subject for each set of eight cases. It is a public development diagnostic, unsuitable for estimating unseen-category acceptance. Each decision is scored as one of match, nonmatch or unknown. A required abstention counts as correct only for unknown. A failure to abstain counts as an error. Macro F1 averages the three per-class scores. The strict measure of wrong inclusion counts every returned match whose expected outcome differed.

| Case family | Cases | Correct with local inference disabled | Correct with models installed | Wrong inclusions with models installed |
| --- | ---: | ---: | ---: | ---: |
| Soil moisture meters | 8 | 2 | 5 | 3 |
| Payroll tools | 8 | 3 | 7 | 1 |
| Grants for veterans | 8 | 3 | 7 | 0 |
| Portable air compressors | 8 | 4 | 5 | 3 |
| Piano lessons | 8 | 2 | 5 | 2 |
| Conversational AI platforms | 8 | 4 | 5 | 1 |
| Total | 48 | 18 | 34 | 10 |

The disabled arm's macro F1 was 0.3091 and the installed arm's was 0.7039. Installed inference found 10 of 11 valid matches. Of 20 expected nonmembers and 17 required abstentions, it wrongly included three and seven respectively. None of the three explicit alternative AI labels was approved. All six mixed groups remained partial in both modes. These were in-process directory classification calls on synthetic observations. They used no remote provider or browser.

The separate browser controls used 12 cases and two rendering variants on each arm. Each rendering accepted two of three valid controls and four of nine adverse controls in either mode. Both variants are repetitions of the same semantic cases. An additional direct structured check accepted all three valid cases and eight adverse cases. The structured check kept the full underlying capture, projected only the name, and stopped after membership preparation. The browser controls used production DOM reading, directory classification, checkpoint restoration and publication checks with a fixed successful plan. They did not run the scheduler or SQLite worker finalization.

The installed arm of the 48-row panel took 28.898 seconds for the six groups, including cold initialization, with 126 pairs, 2,781 local tokenizer positions, 19,018 ms reported local CPU time and peak process RSS of 1,111,960 KiB on this shared Linux host. The disabled arm took 0.144 seconds and reached 76,932 KiB. These single-run totals exclude post-processing and cannot establish latency percentiles. No API requests were issued. No cost estimate was assigned for local energy.

## Deployment and regression checks

All six installed file sizes and SHA-256 values matched the manifest. All fifteen additional semantic package pins matched, and `python -m pip check` reported no broken requirements. The installer reads optional operator-staged files or immutable upstream revisions. The CPU loader verifies contents, snapshots model bytes, restricts the execution provider and reuses process-local sessions with bounded pair admission. The reviewed runtime diff contained no new test-site or chatbot classification branches. The pre-existing action-word normalization is separate from the learned coefficients. The Compose deployment was read statically. No image was built, distributed or deployed. Memory headroom for concurrent browsers under the 2 GiB worker limit remains unmeasured here.

The following targeted engineering checks passed 53 tests with three warnings. They do not cover all issues listed above.

```sh
cd backend
python -m pytest -q --disable-warnings --tb=short tests/test_offline_membership.py tests/test_membership_rerank.py tests/test_offline_order.py -m 'not browser'
```

## Reproduction

Use a clean candidate checkout with Python 3.12, the project's test and semantic dependencies, Chromium for Playwright and the explicitly installed model assets. Measurements used Linux x86-64 and Python 3.12.14. Use the scripts from this review unchanged. Set `D` to their absolute directory when running them against an earlier checkout. The scripts set a disabled provider and an isolated in-memory database, and generate an ephemeral local configuration value at startup. Chromium is offline and all page requests are blocked. No test server is started.

```sh
D="$PWD/docs/intelligence/stage4/reviews/v5"
OUT="$(mktemp -d)"
python -IB "$D/probe.py" backend --no-inference > "$OUT/disabled.json"
python -IB "$D/probe.py" backend > "$OUT/native.json"
python -IB "$D/boundaries.py" backend --no-inference > "$OUT/boundaries-disabled.json"
python -IB "$D/boundaries.py" backend > "$OUT/boundaries-native.json"
python -IB "$D/accounting.py" backend > "$OUT/accounting.json"
python -IB "$D/summary.py" "$OUT" > "$OUT/summary.json"
```

[Summary](summary.json) includes every error index, group totals and resource checks. The original [case labels](cases.tsv), [model-free rows](disabled.json), [installed-model rows](native.json), [browser checks without local models](boundaries-disabled.json), [browser checks with local models](boundaries-native.json) and [accounting checks](accounting.json) accompany these scripts. The runtime and RSS vary by host load. Regrade original files with `python -IB "$D/summary.py" "$D"` and verify file integrity with `(cd "$D" && sha256sum -c SHA256SUMS)`.
