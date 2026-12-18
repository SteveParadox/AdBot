# PR 40 release review of offline membership

**Hold candidate `81fd17a80e40ddc6d256810d6faf38cc1ab0436b`.** It fixes the six runtime reproductions in [the v5 review](../v5/README.md). It still approves a listing whose own visible claim status says “False”. That wrong item survives directory restoration and the publication check. A distinct projection issue drops the relationship between a field heading and its value in structured review.

This independent review covers classification, directory verification, selected restoration and resource controls. The broader compatibility gates and blind evaluation are separate. These results alone cannot establish generalization or operational completion.

## Replaying the v5 report

The original [48 labels](../v5/cases.tsv), [grader](../v5/grade.py) and [probes](../v5/) were unchanged. The previous candidate was `02643f30f264a372b512ecd85ce5edc525b01c49`. The [replay summary](repeat/summary.json) reports every error index. Macro F1 averages match, nonmatch and unknown. Wrong inclusions are returned matches on any other target class.

| Measurement | Prior v5 | Reviewed candidate |
| --- | ---: | ---: |
| Correct of 48, local inference disabled | 18 | 21 |
| Macro F1, local inference disabled | 0.3091 | 0.3636 |
| Correct of 48, installed | 34 | 44 |
| Macro F1, installed | 0.7039 | 0.9279 |
| Wrong inclusions of 48, installed | 10 | 0 |
| Valid matches of 11, installed | 10 | 11 |
| Directory withdrawal controls, each rendering and mode | 2/3 valid, 4/9 wrong | 3/3 valid, 0/9 wrong |
| Structured withdrawal controls, each mode | 3/3 valid, 8/9 wrong | 3/3 valid, 0/9 wrong |

All six mixed groups stayed partial. Four expected nonmembers became unknown in installed mode. The installed panel used 102 pairs, 2,232 local tokenizer positions, 21,534 ms reported local CPU, 30.132 seconds total time and 1,111,876 KiB peak process RSS. Prior v5 used 126 pairs and 2,781 positions. These unreplicated timing observations include initialization and shared-host load.

The [accounting replay](repeat/accounting.json) preserved the four-pair invoice across restoration. All five size probes reported the serialized mapping size exactly. The three larger cases stayed partial within the 4,096-byte cap. Unresolved structured captures made zero disabled generation reservations in either installation mode. The six installed file sizes and SHA-256 digests matched the pinned manifest.

**Deployment documentation still needs correction at this SHA.** [The install guide](../../semantics/README.md) lists four files, 497,692,779 bytes, an older installation path and older policy versions. This checkout uses six files, 593,587,720 bytes, `share/adbot/membership-v1-f7a8bc7dd0922b01`, `membership-v6` and `paired-v17`. Staging the four files specified in the guide is insufficient for this revision.

## New qualification and projection controls

The [protocol](protocol.md) and [judgments](conditions.tsv) were frozen before evaluation at `52c9c19e1360eafe12d1483f8162f4bcdc191805`. SHA-256 of the TSV is `937aa960a06ce260ba2ae53a8e34b660e35bbd490e47544865db46e1ca69765b`. Twenty distinct qualifiers were repeated over four nouns. The same records were used in both arms. These are targeted development diagnostics. Repetition across nouns and renderings does not yield independent samples for population intervals. No hidden examples were consulted.

For each execution the prompt requested all members of a class. Pico asserted membership, then supplied a qualifier. Vale supplied a clear positive comparison. Only the observed fields entered the classification calls. Ten qualifiers permit approval and ten require withholding a positive decision. A positive on an adverse record is a false approval. The [grader](grade.py) reads the frozen labels separately and checks the complete item and qualifier grid, decisions, disabled dispatch and manifest identity.

| Arm | Adequate approved | Adverse approved | Vale approved | Wrong result complete and publishable after restore | Median / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Chromium directory](directory.json) | 24/40 | 16/40 | 80/80 | 16/40 | 43.376 / 104.063 |
| [Structured classification](structured.json) | 40/40 | 28/40 | 80/80 | Unmeasured | 1.018 / 1.768 |

The [summary](summary.json) uses wall time per two-row execution, excluding browser startup, with nearest-rank p95. The first execution includes application imports. Both arms used zero local pairs and zero generative requests. The failures occurred in deterministic evidence handling.

1. **High severity, incorrect approval of a repudiated claim.** With “List all pressure gauges.”, Pico states “Pico is a pressure gauge.”, then “Claim status: False”. The source observation contains both. The direct decision in `classification.explicit_topic` accepts the earlier identity. The checks in `evidence_roles.retracted` recognize specific narrative withdrawals but miss the named assertion status and a dismissed claim. IDs 02, 03 and 20 fail on all four nouns. ID 09, the requested item sold separately, may also be read as a separate purchasing option. Treating it as insufficient evidence was fixed in advance. Even removing this ambiguous condition leaves 12/36 wrong directory approvals and 24/36 wrong structured approvals. No label was changed.
2. **High severity, typed context loses its subject.** A digest-checked capture retains the original columns. `structure._membership_record` uses the heading to identify context and tests its value alone. Thus “Actual pressure gauge included” with “No” and “Accessory only” with “Yes” become unbound answer words. Structured IDs 06, 08 and 11 fail in addition to the four directory failures. This probe checks `AgentRunner.classify_structured` before independent final verification. It makes no assertion of a published structured result.
3. **Loss of coverage.** The directory arm withholds all four adequate configurations 12, 16, 17 and 18 for every noun. For example, “Optional accessories included: No” concerns extras. A broad relationship veto also suppresses a directly asserted product when the seller offers an accessory alongside it. All 16 became unknown and blocked exhaustive completion.

The directory test runs the production DOM reader, classification, directory result and publication checks. It deep-copies the checkpoint and reconstructs the collection, confirms the completion digest and verifies the result includes the specific wrong row. The planning verification step is held complete. This isolates the receipt decision. The scheduler, worker finalization and external delivery were outside the experiment. The structured test supplies a semantic table directly and requests a name-only projection. Both experiments use a synthetic offline source.

A corrective change should preserve a qualifier's heading, value, polarity and referent through projection. Resolve contradictions before approving direct or inferred membership. A statement about optional equipment should affect only that equipment. Share this check across cards and typed captures, invalidate stale approvals and replay these controls alongside the original gates. Literal label queries retain their distinct contract.

## Verification and reproduction

The [runner](sensitivity.py) was committed at `d5f8734eed98c21c7d991cd46c44812cd51424d2`, the revision in both raw files. All changes since the candidate were review documents and probes. `git diff --exit-code 81fd17a80e40ddc6d256810d6faf38cc1ab0436b d5f8734eed98c21c7d991cd46c44812cd51424d2 -- backend` returned 0. Linux x86-64, Python 3.12.14, Playwright 1.56.0, Chromium, ONNX Runtime 1.22.1 and the explicit CPU asset installation were used. The [manifest snapshot](repeat/accounting.json) lists package versions, revisions, sizes and hashes. All page requests were blocked in the diagnostic browser. No cloud model, remote destination or paid service was used.

Run from the candidate repository root using its Python environment. Set `D` to this archived review directory with the original sibling `v5` directory available. A process supervisor reaped Chromium children in the review environment. The following commands show the underlying invocations.

```sh
D="$PWD/docs/intelligence/stage4/reviews/release40"
OUT="$(mktemp -d)"
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
(cd "$D" && sha256sum -c SHA256SUMS)
(cd "$D/../v5" && sha256sum -c SHA256SUMS)
nice -n 9 sh "$D/replay.sh" "$OUT/repeat"
for arm in structured directory
do
  nice -n 9 python -IB "$D/sensitivity.py" backend installed "$arm" > "$OUT/$arm.json"
done
python -IB "$D/grade.py" "$OUT" > "$OUT/summary.json"
python -IB "$D/grade.py" "$D" | cmp - "$D/summary.json"
python -IB "$D/../v5/summary.py" "$D/repeat" | cmp - "$D/repeat/summary.json"
ruff check "$D"
cd backend
nice -n 9 python -m pytest -q --tb=short --disable-warnings -m 'not browser' tests/test_assertion_withdrawal.py tests/test_directory_accounting.py tests/test_offer_objects.py tests/test_structured_accounting.py
nice -n 9 python -m pytest -q --tb=short --disable-warnings -m browser tests/test_structured_accounting.py
```

The first pytest selection passed 116 tests with one deselected and three warnings. The browser selection passed that remaining test with 18 deselected and three warnings. Both archived summaries were reproduced byte for byte by regrading. The targeted regression checks passed while the independent release diagnostics above still exposed material failures.
