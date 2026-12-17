# Reproduction and environmental limits

## Historical configurations

| Results directory | Full revision | Mode |
| --- | --- | --- |
| [Main](results/main/) | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Legacy |
| [Original PR 40](results/original-pr40/) | `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95` | Legacy |
| [Predecessor](results/predecessor/) | `e708812abf6cf1393eac58b0d316d991ead17bce` | Installed |
| [Current deterministic](results/disabled/) | `e0d4ba46899748af7e03f64b48e8b8b82b8e7f95` | Disabled |
| [Current installed](results/installed/) | `e0d4ba46899748af7e03f64b48e8b8b82b8e7f95` | Installed |

Each arm ran once. Every start has one completion in [the ledger](results/attempts.tsv). The three application modes shared the same application-independent worker image, a disabled generative provider and the same input projection. Neither candidate had access to grader files or previous predictions. The only permitted network interface in the guest was private loopback. No external API, generative inference or live browser activity was needed.

The legacy adapter called the revision's existing `_classify` routine. It asked the router for the supplied subject or, for explicit metadata operations, the full request. A missing routed entity fell back to the generic semantic prefix and the case-folded subject. The adapter supplied observed name, description, category, topics, joined quote and collection kind when present. It translated the excluded verdict to nonmatch. It did not implement unsupported target-type or exact-field reasoning for the older code.

The later arms invoked `app.agent.membership.evaluate(items, use_installed=...)` in groups of up to 64 using the same frozen adapter. The 309-item trials each used five batches, including one shorter batch of 53. Batch p95 uses nearest rank. Timing begins before the first classification call and may include model loading. Process CPU includes imports. End-to-end elapsed time includes Docker VFS startup and cleanup. The estimates depend on machine load.

## Provenance and release layout

- The original panel manifest has SHA-256 `84898ad8164aadbc80298134be6fdd7abcf682b85f08b42db8aa4ef19c30d286`.
- The original runner manifest has SHA-256 `9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0`.
- The common projected request has SHA-256 `871afe21dabda4be2c574f83235b6217c8cd7defb9c1c3272ce85e73d42402b5`.
- The historical worker image ID is `sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482`. Its base and all Python wheel hashes are pinned in [image](image/). A local rebuild can have a different image ID due to builder and timestamp metadata.
- [metadata.json](metadata.json) and the five original score files record revision, app-tree identity, raw stdout hash and processing details. Each installed score includes every mounted model and tokenizer hash, version and aggregate bytes.

The grade and protocol files remain at their historical paths. The [history](history/) folder holds byte-preserved runner sources as text, including the original batch transcript. Some archived sources contain historical generic absolute workspace defaults. They are retained to preserve the frozen hashes. The portable commands always use explicit paths. No user-specific home folders, local links, service credentials, database dumps, wheels, ONNX binaries or unrelated evaluation records are needed to regrade. Never run the historical batch transcript as a new acceptance test.

The verifier restores archived names inside a temporary directory and validates them against `runner.sha256`. The suite's original tests are bound to the released catalog for offline testing, without importing unrelated fixtures. The release checksum list covers the archived bytes and the added audit scripts. Check the list against an independently recorded digest before trusting a copy.

## Independent grading

The original grader joins one verdict per opaque ID. An unacknowledged item, extra item, duplicated ID or invalid verdict fails validation. For each semantic objective, the primary metric averages the match and nonmatch F1 values. The final score is the arithmetic mean of these per-objective scores. A decidable abstention is a missed true class. Asserting either class on unresolved evidence is a false positive for that class. Literal checks are excluded from this score.

The separate audit checks the source manifest, projection, original output streams, exact membership F1 as rational arithmetic, Wilson proportion intervals, journal order, runtime restrictions, paired changes and the 10,000-draw whole-catalog bootstrap. It checks direct excerpt occurrence against the corresponding observation rather than treating the method label as proof. The paired comparison uses the same sampled catalogs for each difference. A fixed seed makes the intervals reproducible. Small numbers of overlapping catalogs and single-author synthetic judgments limit transfer to live environments.

## Worker restrictions

The host materialized only the committed `backend/app` tree. The worker ran on Linux x86-64 as UID 1000, with a read-only root, all capabilities dropped, new privileges disabled, a private temporary mount and no shared IPC. The adapter and installed bundle were mounted read-only. The container entry point discarded the inherited environment. A temporary random startup placeholder never entered the retained output or a network call.

The nested Docker daemon lacked a cgroup driver. The adapter independently applied and checked one-logical-CPU affinity, a 2 GiB per-process address-space limit, a 1,190-second process CPU cap, a 64-process per-user cap and zero core file size. The host enforced a 1,200-second wall timeout. These conditions do not imply an aggregate multi-process memory guarantee. No task used paid inference.

## Optional new non-blind run

Only the [offline verification](README.md) is needed to reproduce the reported grades. Re-executing an application revision additionally requires a local Git checkout containing that revision, Docker BuildKit with a local Linux socket and the original wheels. Installed mode requires the pinned local model bundle. Prepare those dependencies before beginning an offline run. Dependency download and installation may require Internet access. The worker itself is isolated.

Use a Linux x86-64 machine and Python 3.12. Build from a copy of the image context so generated wheels do not change the release. Run these commands from the release directory.

```sh
build=$(mktemp -d)
cp -R image "$build/image"
(
  cd "$build/image"
  python3.12 -I -m pip download --disable-pip-version-check --no-input --no-cache-dir \
    --only-binary=:all: -r requirements.txt -r requirements-semantic.txt --dest wheels
  sha256sum --check --quiet wheels.sha256
  test "$(find wheels -maxdepth 1 -type f | wc -l)" = "$(wc -l < wheels.sha256)"
)
docker --host=unix:///var/run/docker.sock pull \
  python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
docker --host=unix:///var/run/docker.sock build --network=none --pull=false \
  --tag adbot-catalog-evaluation:retired "$build/image"
image_id=$(docker --host=unix:///var/run/docker.sock image inspect \
  adbot-catalog-evaluation:retired --format '{{.Id}}')
```

For installed mode, use the installer at the pinned current revision in a dedicated checkout with `repo` set to that checkout's absolute path. The installer can also accept a previously downloaded file tree through `--source`. The evaluator checks the resulting model directory and all hashes.

```sh
python3.12 -m venv "$build/model-env"
"$build/model-env/bin/python" -m pip install --no-index --find-links="$build/image/wheels" \
  -r image/requirements.txt -r image/requirements-semantic.txt
"$build/model-env/bin/python" "$repo/backend/install_semantics.py"
asset_dir="$build/model-env/share/adbot/membership-v1-596d35055680d64f"
```

Select the full Git SHA from the table or another compatible local revision. Set `output` to a new directory outside this release. The wrapper rejects overwrites, records non-blind status before execution and preserves failure status. For deterministic or legacy comparisons, select `disabled` or `legacy` and omit `--asset-dir`.

```sh
python3 -B run_regression.py "$revision" installed \
  --repo "$repo" --image "$image_id" --asset-dir "$asset_dir" --out "$output"
```

This wrapper uses the original fixed worker contract. An incompatible dependency set, different asset bundle or changed interface requires a separately identified evaluation configuration. Never combine a new trial with the historical unseen score.
