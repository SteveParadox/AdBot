# Reproducing the disclosed regression

The [original panel](../released-longcatalog/README.md) is retired. It has the same labels, order, objectives, exclusions and scoring thresholds here. No independent acceptance data enter this comparison.

## Execution records

* The baseline was an earlier trial of `36ca649ea54fe175e8b8c36fbed31fa9fb7c8954`. Its application tree `4935ab45dd8e8b102588680962251a2d71fe8421` is identical to the tree of `45b28065f701af4d9eb592a4153b4f12e2a0caa3`. No second baseline launch is counted.
* The replay used `ac4095aa9684005dd5764388a38915a46971d042`, application tree `b7af927807a07571afa47f9d6e6adc6c81d13c15`, policy `membership-v12` and review version `paired-v23`. The host verified six copied files totaling 593,587,720 bytes in model bundle `membership-v1-f7a8bc7dd0922b01`, plus the empty installed marker. The host built the exported application from committed Git blobs.
* Source used to reconstruct the second worker and the [lock](worker.lock.json) were committed at `5eba91dbe6849e033b5f5e5ec60729ab3aa010ad` before the panel launch. The loader checks the original public archive and reconstructs the same grading files. Candidate version, tree, source file count, policy pins and method description distinguish the guest from its predecessor. The changes in [prepare.py](prepare.py) are exhaustive. The dry-run hash checks cover the same model weights, image and mounted resources. The confidence, coverage, scoring, output and resource rules remain frozen.
* A synthetic-only canary ran in a separate container. The trial ran in a fresh process on a single logical CPU at nice 12 with a 2 GiB virtual memory ceiling, 1,190 process CPU seconds, 64 process limit, no core files and a host timeout of 1,200 seconds. CPU throughput can vary under contention. These process ceilings do not establish an aggregate cgroup guarantee.
* The container ran with a read-only root, no network except private loopback, no effective capabilities and no new privileges. The only mounts were the adapter, exported application and validated classifiers, all read-only, plus a private temporary filesystem. The agent saw the original projected input over standard input. No manifest, answer key, labels used for grading, credentials, previous output, evaluation code, repository or Docker socket were mounted. The startup placeholder was random, local and discarded in the same guest process.
* The exact byte projection has SHA-256 `450750c031237d297d291d19478d8991b58ae36ec1882e55df46d117a696cce1` for both revisions. The [scorer](../released-longcatalog/grade.py) received only the opaque ID and verdict per item on both. No caller selected individual items. Each of the eight application batches handled 64 inputs except the last batch of 62. Each batch was limited to 512 model pairs and 180 seconds. Each input received at most eight pair probes including cache hits. Full, partial and abstaining responses all count.

## Verify with no simulator or model inference

Use Python 3.12 on Linux, standard library only, and run these commands from this directory on a checkout that includes the sibling release. Verify the manifests against independently recorded digests before executing scripts.

```sh
(
  cd ../released-longcatalog
  sha256sum --check --strict RELEASE.sha256
  python3 -IB compose.py
  python3 -IB exercise.py
  python3 -IB audit-r11/audit.py | cmp - audit-r11/aggregate.json
  python3 -IB audit-r11/attribution.py | cmp - ATTRIBUTION.md
)
sha256sum --check --strict RECEIPTS.sha256
python3 -IB compare.py | cmp - comparison.json
```

[compare.py](compare.py) reconstructs a private copy of the disclosed worker, verifies all saved receipts, reruns the original grader on both response lists, checks both graded reports byte for byte, and applies the original independent arithmetic audit. Only the new worker paths, policy names and receipt digests change in the second arithmetic check. It makes no inference calls. It validates the same task and source identities, unchanged model and guest conditions, and checked excerpts. The paired bootstrap is supplemental. It draws the same 13 catalog indices for both applications, retains both objectives for each selected catalog, and records the 251st and 9,750th ordered differences across 10,000 draws with seed 8273601.

## Optional local replay

Use an authorized fresh copy of the public benchmark, a checkout `REPO` on the exact v12 SHA, the same *installed* package directory `MODELS` ending in `membership-v1-f7a8bc7dd0922b01`, and the original local Docker image pinned by SHA-256. Consult the original [worker methods](../released-longcatalog/worker-r11/METHODS.md) for that image's environment. No command retrieves models, dependencies or container images. Run at most one canary and one assessment, sequentially. Keep the fresh receipts separate from this evidence. The worker refuses to overwrite a prior trial.

```sh
fresh=$(mktemp -d)
python3 -IB prepare.py "$fresh/study"
(
  cd "$fresh/study/worker"
  python3 -IB stage.py --repo "$REPO" --models "$MODELS"
  pin=b8c7c962fc88c2c9e86bfa5158e3a9f81e8c04c1c06a3ee57c71a80c02564ec9
  test "$(python3 -IB run.py freeze)" = "$pin"
  python3 -IB run.py verify "$pin"
  python3 -IB run.py canary "$pin"
  python3 -IB run.py trial "$pin"
)
```

## Optional simulated diagnostic

This separate [review probe](actor_probe.py) uses an unchanged application checkout with Python dependencies installed. It needs no ONNX graph, provider, external host or archived panel content. It passes fixed model scores, with no real model inference. Use the same v12 checkout.

```sh
env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 python3 -IB actor_probe.py "$REPO/backend" | cmp - actor_simulated.json
```

The actor probe is an exploratory sensitivity illustration on a single fictional item. It does not contribute to the 510 graded decisions. Its grid points are simulated score settings, with no claim that they reflect output frequencies on actual websites.
