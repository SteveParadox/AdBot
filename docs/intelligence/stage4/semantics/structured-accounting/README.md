# Restored structured classification

The disabled-provider regression charged six unnecessary classification reservations across six attempts. The repair removes all six. Both versions sent **zero** generative requests over the network. The old client rejected each attempt after the worker had already persisted the classification debit.

## What changed

[AgentRunner.classify_structured](../../../../../backend/app/agent/runner.py) now sends unresolved descriptions to the installed assessor only when enabled. Disabled generation has no pending batches. Reconciliation, checks for exhaustive coverage and the final verifier remain mandatory. A missing model, unresolved evidence or local budget exhaustion cannot enable a fallback provider.

An active generator still receives the usual paired review of eligible records. A matching label with unconfirmed functional evidence remains ineligible for those votes. A separately installed assessor can check that description under the same evidence vetoes as the disabled-provider path. This has a measurable local CPU cost.

[assess_structured](../../../../../backend/app/agent/offline_collection.py) retains a narrow disagreement through the existing record key. If a definitive local exclusion cites the original description but the observed category directly matches the objective, the record stays unknown. The conflicting evidence cannot count as a verified exclusion. The key binds the objective, record identity, source, step, observed fields, asset revision and policy. A change invalidates it. Ambiguous relationships, local abstentions, unavailable models and unsupported excerpts remain eligible for future review.

This check matters when restoring an earlier capture after configuration changes. The worker still requires a provider to begin a new structured scan. A returned classification routine alone confers no permission to publish a result.

## Measured comparison

The [replay](replay.py) uses the existing tidal gauge fixture, synthetic observations and a fresh archived backend per revision. Six configurations each run twice on the same captured rows. They exercise two closely related objective wordings and three evidence layouts. The twelve attempts per revision are repeated diagnostics, with no estimate of generalization or objective completion.

| Revision and raw observations | Extra generative classification debits | Local pairs | Local tokens | Process peak RSS, KiB |
| --- | ---: | ---: | ---: | ---: |
| [Starting point](before.json) `f76215d29559acf5f8e92d7a3aefb38159c43579` | 6 | 0 | 0 | 87,424 |
| [Provider routing](first.json) `714838c27f1f5480f520817fc408b7d73c38dd67` | 0 | 24 | 468 | 960,864 |
| [Retained disagreement](after.json) `a4e6779c2f63fc350be2a01ed38d922390fdc304` | 0 | 18 | 355 | 946,508 |
| [Integrated with membership-v6](assembled.json) `6f25f6454a3c4ed09bda88a0d3a26724f47f9a79` | 0 | 18 | 355 | 942,664 |

* The first three arms use a real disabled client and begin with one prior classification reservation for the current capture and three for the job. After two attempts they used to show three and five respectively. The repaired counts stay at one and three. Exhaustive requests report incomplete classification. Ordinary enumeration can continue with the observed unknown and excluded rows.
* The other arms configure local generation and raise on any attempted generative request. Disabling the local classifier preserves two unknowns. Enabling it supports the two matching descriptions. When one description contradicts its label the result contains one match and one unknown. The disagreement arm fell from 18 pairs and 347 tokens to 12 pairs and 234 tokens across the two attempts.
* The measured process includes the installed assets, backend imports and fixtures. The baseline never needed to load the neural graphs. In the integrated run the cold aligned arm took 13.744 seconds and the warmed disagreement arm took 0.934 seconds. Those two timings each include a repeat. CPU time recorded by the local model was 7.269 and 0.465 seconds respectively. Shared host load varied substantially, so there is no end-to-end latency claim. No paid inference or hosted service was used.

## Verification and reproduction

On the original runtime the initial eight [regression controls](../../../../../backend/tests/test_structured_accounting.py) failed, including restored SQLite tasks with the real disabled client and an offline Chromium table. After the first repair those eight passed. The route change exposed 22 simulated controls that injected classification votes while their configuration disabled generation. They now declare a simulated local provider and reject actual client calls. Expected answers, original objectives and grading rules are unchanged.

Five of nine follow-up checks initially failed because an unchanged conflict consumed local resources again. All nine passed after retaining the veto. The resulting focused suite passed 279 tests, including five Chromium cases, on `a4e6779`. A second environment without semantic assets passed 18 non-browser controls with the browser case explicitly deselected. On the integrated `6f25f64`, the narrower accounting suite passed all 19 tests including the browser case.

Use Python 3.12.14 on Linux, the repository's backend test dependencies, Chromium for browser tests and the [optional offline bundle](../README.md) `membership-v1-f7a8bc7dd0922b01`. The replay uses local Git archives, with the four pinned commits available in the checkout. It needs no deployment, secret or network access.

```sh
d=docs/intelligence/stage4/semantics/structured-accounting
python -IB "$d/check.py"
tmp=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -IB "$d/replay.py" f76215d29559acf5f8e92d7a3aefb38159c43579 > "$tmp/before.json"
python -IB "$d/replay.py" 714838c27f1f5480f520817fc408b7d73c38dd67 > "$tmp/first.json"
python -IB "$d/replay.py" a4e6779c2f63fc350be2a01ed38d922390fdc304 > "$tmp/after.json"
python -IB "$d/replay.py" 6f25f6454a3c4ed09bda88a0d3a26724f47f9a79 > "$tmp/assembled.json"
python -IB "$d/check.py" "$tmp"
```

The focused test commands below use Bash. They extract separate backend trees so the test sources match each pinned revision.

```bash
work=$(mktemp -d)
git archive a4e6779c2f63fc350be2a01ed38d922390fdc304 backend | tar -x -C "$work"
(cd "$work/backend" && python -m pytest -q --tb=short tests/test_{structured_categories,structured_grounding,structured_source_generation,inventory_conditions,inventory_contract,structured_accounting,offline_order,offline_membership}.py)
assembled=$(mktemp -d)
git archive 6f25f6454a3c4ed09bda88a0d3a26724f47f9a79 backend | tar -x -C "$assembled"
(cd "$assembled/backend" && python -m pytest -q --tb=short tests/test_structured_accounting.py)
```
