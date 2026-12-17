# Independent directory membership evaluation

## What this measures

This is a catalog membership **component** evaluation. The full user objective and its requested subject span are supplied, as are any explicit type or metadata constraints. Intent parsing, navigation, recovery, completeness, claim checking, downstream task success and production latency each require separate tests. A classifier can perform well here and still fail an end-to-end workflow.

See `PROTOCOL.md` for the locked label policy, acceptance threshold, reviewer diagnostics and sampling limits. See `CONTROL_POLICY.md` for the known-category companion. The synthetic catalogs and manual annotations were prepared by a separate evaluator without reading the implementation. These are single-author judgments, with no estimate of inter-rater agreement. Development was available to the implementation team for calibration. An unseen panel loses that designation for subsequent development informed by its outcomes. Preserve any unused reserve in confidence.

Rows targeting different objectives in one catalog deliberately reuse entries. Report assessments, unique records, objectives and catalogs separately. Repeated runs are trials of those same assessments. They add no independent objectives. All tasks are English language. No results should be extrapolated to other languages or to arbitrary live sites.

## Versions and comparison arms

- Main uses `ff02191853056399a96a5e8b033ed2bd6a4c2821` in `legacy` mode.
- The original PR uses `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95` in `legacy` mode.
- Candidate runs identify exact 40-character Git revisions in the score records. Each uses `disabled` to evaluate deterministic processing alone, or `installed` with two pinned CPU semantic models. No generative inference or service credentials are needed.
- The two baseline adapters call the original `app.agent.directory._classify(entity, row)`. For semantic requests they build a short category request from the same supplied subject to avoid requiring arbitrary intent parsing. They use `app.agent.routing.inventory_subject` where available, else `directory_intent`. For exact requests they pass the full objective to the available router. A missing entity falls back to the general semantic prefix and the case-folded subject. Each receipt records whether fallback was used. The evaluator passes the name, description, category from observed label, topics from supplied tags, a quote assembled in name/label/description order and any supplied collection kind. It translates an excluded verdict to nonmatch.
- Older classifiers cannot always express typed or literal operations. Their adapter does not resolve a target type, invent exact-field behavior or post-correct verdicts. Interpret older literal scores as compatibility diagnostics. Treat the semantic comparison as the combined effect of interface support, deterministic logic and local classification. The paired candidate disabled and installed runs provide a closer estimate of the contribution of the offline assets.
- Newer arms call `app.agent.membership.evaluate` directly in batches of up to 64, using the requested local option. The worker returns only ID, decision, evidence and method. The separate grader scores ID and decision. It receives no rationale or private reasoning. The evidence audit retains only exact substrings of source text, observed type, observed metadata, or the legacy concatenated quote. Other excerpts are redacted and counted. A verbatim excerpt alone neither establishes entailment nor earns score credit.

## Runtime

The host grader uses only standard Python libraries. The candidate runs in a separate Linux x86-64 container on a read-only root as user 1000, with all capabilities dropped, no privilege escalation, no network beyond private loopback, isolated temporary storage and no shared IPC. A Git archive exports only the committed application without repository history, tests, environmental files, links or grader access. The exported app, minimal adapter and optional model bundle are read-only mounts. No panel directory or Docker socket enters this process. The host projects allowed fields and passes the JSON on standard input. The worker rejects unexpected environment variables before applying the provider-disabled settings. A fresh random in-process placeholder satisfies the application's startup validator. No real service secret is supplied. No browser, database, connection, external provider or fixture listener is required.

The host Docker daemon used in these experiments has no cgroup driver. In this environment Docker accepts limit flags without applying them per container. Preliminary development probes that relied only on these flags are excluded from constrained performance comparisons. The constrained adapter also sets and checks single-logical-CPU affinity and Linux hard resource limits before app imports and verifies them again afterward. They impose a 2 GiB per-process virtual address-space ceiling, 1,190 seconds of process CPU time, a 64-process per-user limit and a zero core file limit. The outer wall timeout is 1,200 seconds. Address-space limits are stricter than a resident memory target for the single worker, but do not replicate an aggregate multi-process cgroup quota. Report the observed group limits separately. No independent container-wide CPU or memory guarantee is asserted. These controls are for a reviewed candidate, with no claim that they prevent every possible malicious workload.

Process CPU time includes Python startup and imports. Peak resident memory is `ru_maxrss` on Linux in KiB. Timing within the adapter covers app bootstrap and classification batches separately. The classifier may load models in the first batch. Batch median and nearest-rank p95 include any shorter final batch. Neither is a distribution of per-item response times. End-to-end elapsed includes container startup and cleanup on shared hardware with Docker's VFS storage driver. Compare only runs under equivalent policies and report raw timings. Host contention and filesystem overhead vary. No pricing is assigned to local CPU processing. Remote inference calls, paid inference, cloud input and output tokens and browser actions for these component trials are zero by design.

## Rebuild and verify

Use a Linux x86-64 host with Docker BuildKit, a local Unix socket, Git and Python 3.12. The engine image starts with a pinned Debian Python 3.12.14 digest. The two requirements files in `image/` were copied from the candidate backend. The public model installer is separate. Keep its installed directory outside this evaluator. The host adapter verifies the exact directory contents and SHA-256 values before mounting any assets. The wheelhouse can be prepared on a networked installation host. Use the recorded wheel names and hashes. Fail on any difference. Subsequent evaluation is offline.

```sh
python3 -B -m unittest -v test_grade test_runner
(
  cd image
  python3.12 -I -m pip download --disable-pip-version-check --no-input --no-cache-dir \
    --only-binary=:all: -r requirements.txt -r requirements-semantic.txt --dest wheels
  sha256sum --check --quiet wheels.sha256
  test "$(find wheels -maxdepth 1 -type f | wc -l)" = "$(wc -l < wheels.sha256)"
)
docker --host=unix:///var/run/docker.sock pull \
  python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
docker --host=unix:///var/run/docker.sock build --network=none --pull=false \
  --tag adbot-offline-semantic-eval:blind-v2 image
image_id=$(docker --host=unix:///var/run/docker.sock image inspect \
  adbot-offline-semantic-eval:blind-v2 --format '{{.Id}}')
```

The original image ID was `sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482`. Rebuilt image IDs can vary with build timestamps, builder versions and layer metadata. Verify the base digest and all wheel hashes and record the resulting image ID. Run all arms with the same built image.

## Run and regrade

Use the full Git revision, repository containing it, authorized panel name and an unused results directory for every attempt. Pin the adapter hashes from the supplied manifest. Verify it using an external copy of its SHA-256. Set `asset_dir` to the versioned installation directory ending in `membership-v1-596d35055680d64f`. For this isolated assessment, disable all provider credentials. The launcher supplies no credentials or inherited secrets to the candidate. Use a new output path instead of overwriting prior results.

```sh
sha256sum --check --quiet runner.sha256
worker_hash=$(awk '$2 == "worker_limited.py" {print $1}' runner.sha256)
launcher_hash=$(awk '$2 == "evaluate_limited.py" {print $1}' runner.sha256)
python3 -B evaluate_limited.py "$panel" "$revision" "$mode" \
  --repo "$repo" --image "$image_id" --asset-dir "$asset_dir" --out "$output" \
  --worker-sha256 "$worker_hash" --evaluator-sha256 "$launcher_hash"
python3 -B audit_results.py "$output" --out "$output/verification.json"
```

Each completed attempt contains `answers.json` with raw ID and decision pairs, `receipts.json` with metrics and audited source excerpts, and `score.json` with revision, application tree, limits, image identity, hashes and detached grades. Runtime failures produce no passing grade. The audit script rechecks the projection and public digests, joins every receipt to a prediction, recomputes every score and verifies negative controls where applicable. To compare arms, pass all corresponding output directories to the audit script with the candidate last. It refuses apples-to-oranges comparisons across manifests, inputs, limits, images or adapters. For each earlier run it records changed correctness counts and a paired difference in macro F1 using the locked catalog resampling algorithm. This paired analysis is a supplemental diagnostic. The single-catalog companion permits no meaningful interval over catalog variation.

The detached grader also supports `python3 -B grade.py score "$panel" "$pin" --candidate "$revision" --predictions "$output/answers.json" --out "$output/regraded.json"` with the externally recorded panel hash. For the known-domain companion use `python3 -B controls.py score "$pin" --candidate "$revision" --predictions "$output/answers.json" --out "$output/regraded.json"`. Preserve original outputs, any failed attempts and the role of each panel when publishing results.
