# Verify and reproduce the v14 comparison

The [original released protocol](../released-longcatalog/README.md) and the [v13 replay](../long-replay-v13/REPLAY.md) document the public development catalog and prior runs. This assessment concerns one component, with no new blind evaluation. The [application under test](https://github.com/SteveParadox/AdBot/commit/9100548a46a5943d4e743b6ffc9245872f234f5e) has `backend/app` tree `fa61223f8b3470f32c31e6046afee7647cf51ddd`. The two verdict policies are `membership-v14` and `paired-v25`. The historical comparator is `c1f1adcbf9001bd432707d7255edcaf4cc518935`.

## Verify the disclosed archive without models

From this directory, with Python 3.12 on Linux, first compare each commitment with the published digest. The portable v13 manifest has SHA-256 `5bed1010f319a5d499a134e57ccb087cc7523c0ad0cfa5fdd99f9cb087528961`. Commit `ce969bc16eb7c6d15858c746ef2a8ead6940afe4` removed three local, ignored Ruff cache entries from the original manifest `bf2bb145ffa5edc6f49a11413b56c6d9b73a4ae33b766f528dc1ae04d4ddef80`. All 31 tracked entries and the underlying evidence are unchanged.

```sh
(
  cd ../released-longcatalog
  sha256sum --check --strict RELEASE.sha256
  python3 -IB compose.py
  python3 -IB exercise.py
)
for d in ../long-replay-v12 ../long-replay-v13 .
do
  (
    cd "$d"
    sha256sum --check --strict RECEIPTS.sha256
    python3 -IB compare.py | cmp - comparison.json
  )
done
```

[compare.py](compare.py) applies the original independent auditor with updated locks, receipts and version identifiers only. It checks the application and worker changes, exact order and ID correspondence, raw responses, evidence, resource ceilings, grade arithmetic and stored reports for v11 through v14. It calls the original external grader, which receives only IDs and predictions. The original and v14 grade files must each reproduce byte for byte. For paired uncertainty estimates the prior study's estimator resamples the 13 catalogs 10,000 times with seed 8273601, taking both objectives and the same catalog in both versions. The endpoints are the 251st and 9,750th ordered differences.

## Optional new public replay

Set `R14` to a clean checkout at `9100548a46a5943d4e743b6ffc9245872f234f5e`, `R13` to the historical comparator and `MODELS` to the preinstalled classifier directory `membership-v1-f7a8bc7dd0922b01`. Use local Docker with the installed Linux x86-64 runtime image `sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482`. No assets are retrieved. [prepare.py](prepare.py) changes four worker files solely to update commitments and descriptions. Commit `fdc1f420869e0d934e4ea90d04dbe5773e9a302c` fixed the [v14 lock](worker.lock.json) before the canary or trial. Staging checks the 131 application files and six model and tokenizer files totaling 593,587,720 bytes. SHA-256 of the original development manifest is `c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205`. Digest of the projection without labels is `450750c031237d297d291d19478d8991b58ae36ec1882e55df46d117a696cce1`.

```sh
fresh=$(mktemp -d)
python3 -IB prepare.py "$fresh/study"
(
  cd "$fresh/study/worker"
  python3 -IB stage.py --repo "$R14" --models "$MODELS"
  pin=25a57ce4cfcd65e0e13659ad16b8eb9bc0f0fedfe21cd7f2066dc0f58ba0484d
  test "$(python3 -IB run.py freeze)" = "$pin"
  python3 -IB run.py verify "$pin"
  python3 -IB run.py canary "$pin"
  python3 -IB run.py trial "$pin"
)
```

Preserve any failure. The [original isolation and resource limits](../released-longcatalog/worker-r11/METHODS.md) apply. A synthetic canary precedes one cold assessment. Each process uses one logical CPU with 2 GiB address space and 1,190 CPU seconds. The host timeout is 1,200 seconds. The worker runs with niceness 12, network disabled, no credentials, a read-only root and no access to grading code, keys or earlier outputs. The classifier is explicitly installed. Generative, fallback and memory embedding providers are disabled. Seven batches of 64 and a final batch of 62 each allow 512 pairs, 180 seconds and at most eight probes per item including cache hits.

## Separate public controls

The original actor grid, disagreement suite and positional tests were replayed unchanged. Two follow-up tests examine ambiguous references and irrelevant supporting prose. Their design followed inspection of the application and deterministic results. Commit `113ed535151820ed26904937675b6e6c069edc22` fixed the two installed-model probes before running them. Their SHA-256 input commitments are `cfc8fd9b95b1981d4dbbf297c2d28e066a54e25e39263139a608bd2a15521282` and `480d73ddbd574cfc72eb1baae40b285000307f9acbef901e62d7259bc63ffff6`. The second uses 24 dispute clauses, three seller baselines, 18 unrelated additions and nine teaching controls. Only the descriptions change in the simulated actor sensitivity test. Each of 80 supplied score profiles is fixed across the three comparisons of one description.

```sh
clean_python() {
    env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 python3 -IB "$@"
}
clean_python ../long-replay-v12/actor_probe.py "$R14/backend" | cmp - actor-r14.json
clean_python ../long-replay-v13/scope.py "$R14/backend" | cmp - scope-r14.json
clean_python ../long-replay-v13/topic.py "$R14/backend" | cmp - topic-r14.json
python3 -IB ../long-replay-v13/check_scope.py scope-r14.json
clean_python challenge.py "$R13/backend" | cmp - challenge-r13.json
clean_python challenge.py "$R14/backend" | cmp - challenge-r14.json
fresh=$(mktemp -d)
clean_python native.py "$R14/backend" > "$fresh/native-ordinary-r14.json"
clean_python native.py "$R13/backend" --challenge > "$fresh/native-challenge-r13.json"
clean_python native.py "$R14/backend" --challenge > "$fresh/native-challenge-r14.json"
```

Use a Linux Python environment with the project dependencies and matching installed classifiers. Each of these last three measurements runs in its own host process, with an empty inherited environment except the indicated settings, no cloud keys, one CPU, 2 GiB address space, 180 seconds and 512 pairs. The historical comparison uses the archived [ordinary priority v13 result](../long-replay-v13/native-ordinary-r13.json). All the additional measurements use ordinary priority. They lack the registered trial's Docker boundary. Timing may vary. Keep unavailable readings in the denominator and report separately.

Local regression run from the candidate checkout with existing test dependencies, reporting 233 passed and three warnings in 45.11 seconds.

```sh
(
  cd "$R14/backend"
  export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
  export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=disabled
  python3 -m pytest -q --tb=short tests/test_discourse_actor.py tests/test_discourse_scope.py tests/test_disputed_membership.py
)
```

The optional failure checker below returns 1 on the current v14 controls, identifying unsupported positive verdicts and unnecessary abstentions. On a future candidate compare the result of the same challenge command against the same criteria. The profile counts are diagnostic and have no weight in the original grade.

```sh
python3 -IB check_challenge.py challenge-r14.json
```
