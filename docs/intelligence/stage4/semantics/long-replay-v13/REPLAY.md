# Reproduction notes

Only the [archived long development catalog](../released-longcatalog/README.md) is used for the main comparison. None of its examples or variants can be counted as new acceptance material. The [v12 study](../long-replay-v12/REPLAY.md) records the retained v11 and v12 application trees, source and worker commitments. All three arms used the same installed classifier files, software image, policy interface, network isolation, item order, assessment budgets and frozen external grader. Only v13 is a new launch here.

* The [original manifest](../released-longcatalog/development.manifest.json) has SHA-256 `c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205`. The projected input has SHA-256 `450750c031237d297d291d19478d8991b58ae36ec1882e55df46d117a696cce1`. The projection removes answers and annotations. Both the original and v12 archives are checked before staging.
* Version 13 ran on `c1f1adcbf9001bd432707d7255edcaf4cc518935`, Git application tree `9e2fea9f8dc66628afae9cf5b94cab32cdb94b1b`. Changes from v12 affect four application files and four versioned worker metadata or code files. [prepare.py](prepare.py) changes the worker pins only. The [worker lock](worker.lock.json) was committed at `84026039d6b1af6c71369ea4703165462b6dab71` before running the canary and the trial.
* The host verified all 131 application files and exported six model assets totaling 593,587,720 bytes plus their installation marker. Containers used local image `sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482` and model bundle `membership-v1-f7a8bc7dd0922b01`, without network access. One synthetic canary ran separately. A fresh, cold process then received the projected panel and loaded the pinned models from read-only mounts. The container had no access to credentials, Git, host workspaces, the grader or previous outputs.
* All model and memory generators were disabled. The worker used the installed classifiers only. One CPU, a 2 GiB virtual address-space ceiling, 1,190 CPU seconds and a host timeout of 1,200 seconds applied. Eight batches each had a 512-pair and 180-second budget. At most eight probes, including cache hits, were permitted per item. The first seven batches contained 64 inputs each and the last contained 62. These limits apply at the process and batch levels.
* The reported grade comes from the external, frozen program, passing only the original opaque IDs and predicted classes. [compare.py](compare.py) independently verifies the raw output, exact decision order, runtime, thresholds, score arithmetic, Wilson intervals, catalog resampling and all three grade files. It reuses the v12 verifier, updating the v13 provenance pins only. A supplemental paired interval samples 13 catalogs with replacement in each of 10,000 draws with seed 8273601, retaining both objectives and both revisions of each sampled catalog. It uses the 251st and 9,750th sorted differences.

## Verify the stored comparison

Use Python 3.12 on Linux. No model runtime is required for these checks. From this folder, compare manifest hashes with their externally retained values before executing the verifiers.

```sh
(
  cd ../released-longcatalog
  sha256sum --check --strict RELEASE.sha256
  python3 -IB compose.py
  python3 -IB exercise.py
)
(
  cd ../long-replay-v12
  sha256sum --check --strict RECEIPTS.sha256
  python3 -IB compare.py | cmp - comparison.json
)
sha256sum --check --strict RECEIPTS.sha256
python3 -IB compare.py | cmp - comparison.json
```

## Optional new disclosed replay

Use an authorized fresh copy of these files and a preinstalled local Docker image as described in the [original methods](../released-longcatalog/worker-r11/METHODS.md). Set `R13` to the checkout on the exact v13 SHA and `MODELS` to the installed revision directory. Use a fresh output folder and retain any failure. These commands do not fetch assets. The worker refuses to repeat a recorded launch.

```sh
fresh=$(mktemp -d)
python3 -IB prepare.py "$fresh/study"
(
  cd "$fresh/study/worker"
  python3 -IB stage.py --repo "$R13" --models "$MODELS"
  pin=a02dfce4f590a9153bc14849eaffa126b94ab5b1ee91df3a6ba47be51a7cceca
  test "$(python3 -IB run.py freeze)" = "$pin"
  python3 -IB run.py verify "$pin"
  python3 -IB run.py canary "$pin"
  python3 -IB run.py trial "$pin"
)
```

## Supplemental checks outside the grader

The following diagnostics use no catalog inputs, external services or private panels. The Python backend environment must be installed and selected on `PATH`. Use `R12` for the checkout on `ac4095aa9684005dd5764388a38915a46971d042`. The first five commands use only deterministic or simulated responses.

```sh
clean_python() {
    env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 python3 -IB "$@"
}
clean_python ../long-replay-v12/actor_probe.py "$R13/backend" | cmp - actor_simulated.json
clean_python scope.py "$R12/backend" | cmp - scope-r12.json
clean_python scope.py "$R13/backend" | cmp - scope-r13.json
clean_python topic.py "$R12/backend" | cmp - topic-r12.json
clean_python topic.py "$R13/backend" | cmp - topic-r13.json
fresh=$(mktemp -d)
clean_python native_probe.py "$R12/backend" > "$fresh/native-r12.json"
clean_python native_probe.py "$R13/backend" > "$fresh/native-r13.json"
```

The actor check uses a single description, nine fixed additions, both orders, and the prior 80 artificial score profiles. It holds the evaluator's replies steady between the original and extended descriptions. Neither orders nor score variants constitute new independent tasks. The other deterministic check evaluates ten contentious statements, six controls and the exact tag for all 16.

The last two commands require the local classifier installation. They run a separate Linux process per version on the host with one CPU and 2 GiB address space, no API keys, disabled external providers and a 180-second model deadline. They do not carry the Docker isolation guarantee. The supplemental installed-model check was frozen at `dff5d8db4aa91ad8dc8588a59e9c81e70168565f` before those calls. The same 54 observations were issued in each batch. Their serialized digest is `cfc8fd9b95b1981d4dbbf297c2d28e066a54e25e39263139a608bd2a15521282`. The complete input includes the 16 challenge descriptions and two activity statements, each with and without the nine additions in both orders. Timing and resource figures can vary between runs. Report these supplemental results separately from the frozen panel.

The optional prospective checker gives a nonzero exit for any unmet supplemental control. The following command deliberately returns 1 for the recorded v13 failures. It catches missing rows, changes to descriptions and excess calls as invalid inputs. It does not participate in locked scoring.

```sh
python3 -IB check_scope.py scope-r13.json
```

The existing discourse and dispute regressions were also replayed locally from the v13 application source with test dependencies installed. The test harness reported 158 passed, three warnings in 8.11 seconds.

```sh
(
  cd "$R13/backend"
  export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
  export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=disabled
  python3 -m pytest -q --tb=short tests/test_discourse_actor.py tests/test_discourse_scope.py tests/test_disputed_membership.py
)
```

### Scheduler sensitivity of the supplementary probe

The first installed-model comparison ran under `nice -n 14` to keep it below other work. At that priority v12 reached the 180-second model deadline after completing 41 of the 54 observations. The remaining 13 cases concerned paraphrased positive controls. They remain in the denominator, recorded as unavailable. A second paired run was registered after the first v12 observation and before either second launch. Use the same single CPU, affinity policy, input, order, probe ceiling and time limit as before, starting the second pair at ordinary scheduling priority, once per revision. This follow-up estimates whether the unfinished controls can complete when the same worker is scheduled more often. Changes in concurrent host demand also affect timing. Keep both pairs and make no adjustment to the original, fully available Docker panel.

Use a fresh directory and the same shell from the supplemental checks. The two `clean_python` calls above reproduce the ordinary scheduling pass. For the lower-priority pass use the commands below.

```sh
fresh=$(mktemp -d)
for version in r12 r13
do
  case "$version" in
    r12) repo="$R12" ;;
    r13) repo="$R13" ;;
  esac
  nice -n 14 env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 python3 -IB native_probe.py "$repo/backend" > "$fresh/native-$version.json"
done
```
