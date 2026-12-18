# AdBotGym v1 offline model installation check

This supplement covers the separate [three-model adapter](../../../scripts/adbot_gym4/three_models.py). Its scope is reproducible staging and access checks for the updated membership implementation. The [frozen protocol](evaluation.md), thresholds, case order, reference keys and original CLI remain unchanged. A successful installation check provides no estimate of semantic accuracy.

## Applicability

The adapter branch starts at integration commit `c157601a6cb1364b90e2712fd718715457a591ba`. That commit lacks `app.agent.membership` and the new model loader. The public check uses application revision `fba31abb2923ed4814579798e5d83ead1840af30`, application tree `a90bb46655d94c18c99480e1d2705e8f6706905b`. It remains separate from the implementation.

The original staging path accepts either no optional models or the earlier two-model directory `membership-v1-596d35055680d64f`. Using that installation with the revised loader would miss its expected directory. A dry projection of the newer application also stopped before execution because the original allowlist admitted only Python and JSON. The new runtime contains an Open English WordNet index with a required license and notice.

The new adapter uses a private instance of the original pinned sandbox module. It loads only evaluator code from this package on the host. The application comes from an immutable commit and runs in the existing read-only Docker environment with no network, inherited credentials, mounted repository or grader. The standard Python and JSON checks remain active. The two bundled notices must appear in the Git tree as regular `100644` blobs with the following names, sizes, object IDs and SHA-256 digests. Changed or unrelated Markdown files fail staging.

| Application path | Bytes | Git blob | SHA-256 |
|---|---:|---|---|
| `backend/app/agent/lexicon/LICENSE.md` | 19,861 | `180a8c1c78db52f1ca752ee365acd8c8362840c9` | `59c91634cdb7f0eea7fa187ad34e883dc136b101325a7da1aa47f3659466eb39` |
| `backend/app/agent/lexicon/NOTICE.md` | 2,097 | `06c2622fb2366ce557ae43155e8f06f5b9d3488f` | `b4ab8c7e23a8fead371163c74e54dcc69c349fdfc1e558f25063e3a8c1565a80` |

## Exactly two access modes

The CLI requires either `--assets PREFIX` or `--no-assets`. Both modes run with the cloud and generative providers disabled. The offline models are local CPU computations. They are distinct from the mocked provider requests in the full benchmark.

* **Installed.** Only `PREFIX/share/adbot/membership-v1-f7a8bc7dd0922b01/` supplies model data. The mount contains six approved files totaling 593,587,720 bytes and an empty `installed` marker. The source and staged inventories reject missing or extra entries, links, unexpected file types and incorrect sizes. The frozen copy routine verifies every model and tokenizer SHA-256. Only the selected bundle is mounted at `/usr/share/adbot/membership-v1-f7a8bc7dd0922b01/`. The rest of the prefix stays on the host. The optional Python libraries use the exact [semantic lock](../../../scripts/adbot_gym4/semantic.lock).
* **No assets.** The host supplies no model prefix, model directory, marker, optional wheel set or asset mount. The check requires the application to see no selected model directory, installation marker, ONNX Runtime or Tokenizers package. This arm tests physical absence and ordinary deterministic fallback. It does not simulate failures of an installed service.

| Model | Revision directory | Graph |
|---|---|---|
| ModernBERT large zero-shot | `a51e07b524299e309dd2b88d48b0cfa2bd9ec598` | `model_quantized.onnx` |
| DeBERTa v3 xsmall NLI | `a150876415327c80daeff35ca6f68f5ed8cf5c24` | `model_quint8_avx2.onnx` |
| Mixedbread rerank xsmall | `b5c6e9da73abc3711f593f705371cdbe9e0fe422` | `model_quantized.onnx` |

Each directory also contains its own `tokenizer.json`. A missing or corrupted installation fails the installed check. It cannot silently become the control arm.

## Frozen provenance

The final adapter code is at `de5729d86df7b81c97f9d91f988f0a8878234299`. Its trial envelope records the profile `gym4.v1.three_models`, selected installation, license fingerprints, complete checked build, diagnostic receipt, independent scoring and semantic postflight. The adapter calls the same `runner.schedule`, `runner.graded`, `audit.inspect` and `metrics.paired` functions. It does not change the trial worker. The diagnostic has a different worker and runs in its own process. Its calls and latency never enter scored trials or warm their caches.

| Component | SHA-256 |
|---|---|
| Dataset manifest | `c378a60a4c1761fab1ce6c63170e57651dea1fccaff9b6c47152b93eeb2d541c` |
| Original grading code including sandbox | `112fe9ddcc5d6eff575caacc07e1094051640f84f9dfd0d812fa3ef22215415a` |
| Original scored worker | `7de2a7d0cae1ce5d7c427bdc104662331423ed44b77bf1066595ca4c4ce9323c` |
| Adapter and diagnostic source | `9dca679b8078b02da9efc498c6bcc3f8e4bdf9a48f0b29d186afbd6d2690cbad` |
| Mounted diagnostic worker and supervisor | `8508fc42a1f428475a5fe5eb6738adfa0ae0bacdfe6cd08493221fc3df483693` |
| Audit code and wheel locks | `b41c48496ed15e5f1127c315697664f3e838867684f233cfebce9027cb3be302` |
| Base library tree | `66f49bf73ef8e962ff22537b2fc5b8e7912d16a9f589a4868a9660281ec90a75` |
| Library tree with optional dependencies | `3db572608659822084a95b0ad2942e4c8691bfb1f6575b1cafad3c0968876dbb` |
| Docker image manifest | `a7f6cf3ae520c9d670ad956572c13747ed5abdbba5123a01526f873ed1662528` |

Historical v1 trial receipts still replay through the original verifier. For new receipts use the three-model adapter's own replay command. It checks both the diagnostic and scored worker provenance. The comparison accepts matched splits and trial counts, refuses incomplete semantic measurements and lists changes in the application build, libraries, asset configuration and adapter profile. A comparison spanning different application revisions cannot isolate the effect of the model installation.

## Reproduction

Use the Python 3.12 environment, pinned image and Docker configuration from the original protocol. The installed prefix must already contain the model files and optional wheels for that Python version. The checker performs no downloads. Use new output paths for each run.

```sh
unset ADBOT_GROQ_API_KEY
PY=/workspace/AdBot/.venv/bin/python
ROOT=/workspace/stage4
CHECK=scripts.adbot_gym4.three_models
REV=fba31abb2923ed4814579798e5d83ead1840af30
OUT=$(mktemp -d)
"$PY" -m "$CHECK" probe --revision "$REV" --no-assets --out "$OUT/absent.json"
"$PY" -m "$CHECK" probe --revision "$REV" --assets "$ROOT/nli" --out "$OUT/installed.json"
"$PY" -m "$CHECK" replay "$OUT/absent.json"
"$PY" -m "$CHECK" replay "$OUT/installed.json"
```

The one-record check reads only the first semantic membership input with a description in the frozen public development input file. It calls three production graph interfaces explicitly and separately requests the ordinary membership decision. It does not use labels. The direct counters describe only those three installation checks. The separate membership call can use additional inference. Model tokens represent tokenizer inputs to a local classifier or reranker. Refused direct requests are counted in `access.refused`. They stop before tokenization. The engine's separate `direct_usage.unavailable` field tracks failures handled inside a classification batch, so it can remain zero when these three direct requests are refused. The absence of a score is recorded as JSON null.

For a later development run on the same revision, the following commands reuse the corresponding installation checks. If the revision changes, regenerate both checks using the new full commit SHA. Omitting `--preflight` runs a fresh public check automatically. A receipt for a different revision, application tree, installation, library set, worker or limits cannot be reused.

```sh
"$PY" -m "$CHECK" run --split development --revision "$REV" --trials 1 \
  --no-assets --preflight "$OUT/absent.json" --out "$OUT/control-trial.json"
"$PY" -m "$CHECK" run --split development --revision "$REV" --trials 1 \
  --assets "$ROOT/nli" --preflight "$OUT/installed.json" --out "$OUT/installed-trial.json"
"$PY" -m "$CHECK" replay "$OUT/control-trial.json"
"$PY" -m "$CHECK" replay "$OUT/installed-trial.json"
"$PY" -m "$CHECK" compare "$OUT/control-trial.json" "$OUT/installed-trial.json" \
  --out "$OUT/paired-development.json"
```

Only the public one-record diagnostics were requested for this adapter check. The scored trial commands above document later use. Keep any future sealed work under the independent evaluator's control after a formal revision lock. The diagnostic cannot establish classifier accuracy, real task completion, browser performance, a false-success rate or success on an unseen dataset.

## Operational boundaries

The same limits apply to both arms. The isolated worker has two CPUs, a 2,304 MiB sampled aggregate RSS ceiling, 192 tasks, a 256 MiB temporary filesystem, an 8 MiB output cap and a 600-second host timeout. Check [the original host limitations](evaluation.md) for the distinction between sampled accounting and delegated cgroup enforcement. The installation worker launches no browser. A full trial includes browser execution and other tasks, so this access check cannot predict its combined peak memory or guarantee a cold start within every task budget.

A missing application module, wrong notice blob, changed wheel contents, incomplete bundle, mismatched diagnostic, missing control rejection or malformed graph output stops the run. In-band semantic failures in a completed trial leave the receipt intact and cause a nonzero CLI exit. Such measurements are excluded from comparisons. A paired comparison requires equal splits and trial counts. Replays verify saved scores and provenance against local Git objects. They assume trusted candidate commits and an intact evaluator environment. There is no hardware attestation of application-reported runtime values.

On the shared development host, the evaluator ran commands under `"$PY" "$ROOT/run.py" RUN_NAME "$PY" -m …` to adopt orphaned browser descendants and collect timing logs. The host-specific launcher is optional outside that environment. The new commands neither open shared fixture ports nor upload any artifacts.

## Commissioning record

The first dry projection on the frozen v1 sandbox rejected the two license files before executing any candidate code. A repeat with the exact notice exceptions verified the full runtime tree, the unchanged scoring worker fingerprint and just three read-only mounts for submission, libraries and the model directory. A dry control run verified the same scoring worker and only the first two mounts. An early installation-only diagnostic at `9173761970d6c556bd08d2b9ace0ce5985daf200` established basic model connectivity. The paired checks below use the later adapter that records explicit attempts and refusals in both arms. The early diagnostic is excluded from the pair.

A replay of the published [main versus original PR 40 development comparison](evaluation-results/main-v-original40-development.json) reproduced every original field exactly with the new comparison entry point. Adapter tests also supplied previously recorded public response rows to the unchanged scoring function and required identical results.

## Observed public diagnostic results

The single development record described a portable gas burner used to prepare meals at campsites. Both checks used the same source and the same application revision. Each ran once in a separate network-disabled container. No external model or destination was contacted.

| Observation | [No assets](evaluation-results/models-fba31ab-absent.json) | [Installed](evaluation-results/models-fba31ab-installed.json) |
|---|---:|---:|
| Model directory and opt-in marker visible | No | Yes |
| ONNX Runtime and Tokenizers visible | No | Yes |
| Explicit access attempts | 3 | 3 |
| Refused before inference | 3 | 0 |
| Completed local model pairs | 0 | 3 |
| Cache hits | 0 | 0 |
| Direct tokenizer inputs | 0 | 61 |
| Direct CPU seconds | 0 | 15.272 |
| Direct elapsed seconds | 0 | 24.645 |
| Ordinary decision | unknown | match |
| Ordinary method | insufficient | entailment |
| Peak sampled aggregate RSS, KiB | 54,412 | 1,086,368 |
| Worker wall seconds | 1.3701 | 29.0528 |
| Container seconds including startup | 87.9496 | 109.9782 |
| Launcher elapsed seconds including staging | 128.873 | 126.104 |

The decision changed on this one observation. The check validates access and reports the observed response without assigning a grade. Startup and staging varied appreciably under shared-host load. The direct timings count the explicit model calls only. Worker wall time and RSS include ordinary classification. No speed or quality comparison can be inferred from these two cold runs.

| Public artifact | SHA-256 |
|---|---|
| Absent control | `2c92f21ad5565ecad9e398ff9539c7e5bdc46291c78c82737dd03ae8fd14ca82` |
| Installed check | `31c81b898255415ab14c4b6229ddec81e08b240840e2596e8eb1eb270cde7d7a` |

Both saved checks passed CLI replay with the pinned application commit available. The evaluator package passed 209 local tests, including 55 adapter checks. No new development or validation trial was scored, and no private tasks or labels were accessed for this work.

```sh
D=docs/intelligence/stage4/evaluation-results
"$PY" -m "$CHECK" replay "$D/models-fba31ab-absent.json"
"$PY" -m "$CHECK" replay "$D/models-fba31ab-installed.json"
"$PY" -m pytest -q scripts/adbot_gym4/tests
"$PY" -m ruff check --config backend/pyproject.toml scripts/adbot_gym4
"$PY" -m ruff format --check --config backend/pyproject.toml scripts/adbot_gym4
```
