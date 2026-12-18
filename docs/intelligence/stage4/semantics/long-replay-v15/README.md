# v15 replay of the public attribution controls

V15 resolved 14 additional decisions in the 54-observation follow-up, preserving every decision in the original 54-observation supplement. Three disputed statements still yielded unsupported direct matches. The [v14 public study](../long-replay-v14/README.md) predates this revision. This update reuses its supplemental checks only. **No new long-catalog grade or blind assessment is available for v15.**

The application revision was `33220e35094cd26e1f3e66334af5b24ce7900995`, with `backend/app` tree `c240a7cb9dc438cdd6aa86046f461c1729bc9a1a` and versions `membership-v15` and `paired-v26`. V14 was `9100548a46a5943d4e743b6ffc9245872f234f5e`. The [paired comparison](comparison.json) preserves every changed installed-model answer. The two tests use related descriptions of service availability and instruction in a craft. Each revision received one ordinary-priority evaluation of each test. Observations share objectives and referents. These results cannot establish a population error rate.

## Findings

| Expected outcome with installed classifiers | v14 | v15 |
|---|---:|---:|
| Withhold disputed service, original | 10/10 | 10/10 |
| Accept compatible service, original | 6/6 | 6/6 |
| Avoid unsupported seller match, original | 19/19 | 19/19 |
| Identify teaching activity, original | 19/19 | 19/19 |
| Withhold disputed service, follow-up | 3/14 | 11/14 |
| Accept unrelated disagreement, follow-up | 4/10 | 10/10 |
| Avoid unsupported seller match, follow-up | 21/21 | 21/21 |
| Identify teaching activity, follow-up | 8/9 | 8/9 |

The [deterministic replay](challenge-r15.json) and [installed follow-up](native-challenge-r15.json) agree on all 24 disagreement decisions. After “We offer electric motor repairs.” both placements of “whether we actually carry out the work” still leave a direct match. “Regarding whether such work is available, the current reports remain inconsistent.” also leaves a direct match. These references to the work can refer back to the preceding offer without repeating any requested noun. The topic guard misses that connection. The opening-hours note on one explicit teaching description still induces an unnecessary abstention.

The original [actor](actor-r15.json), [scope](scope-r15.json) and [topic](topic-r15.json) controls passed. Under the additional fixed score profiles, unsupported positive responses fell from 960/1,440 to 480/1,440, with 306 from primary entailment and 174 from reranking. All three remaining pairs produced 80/80 false positives in both orders. One added an editor's remark referring to “it”. Two paired an implicit offer with shop hours. Unmodified sellers yielded no matches. These are score simulations over a single request. The installed classifiers avoided all such false matches in both releases, with 11 rejections and ten abstentions in the follow-up.

## Resource comparison

| One host process | Pairs | Input positions | Elapsed s | CPU s | Peak RSS KiB | Unavailable |
|---|---:|---:|---:|---:|---:|---:|
| [Original v14](../long-replay-v14/native-ordinary-r14.json) | 228 | 7,376 | 41.56 | 30.09 | 901,476 | 0 |
| [Original v15](native-ordinary-r15.json) | 228 | 7,376 | 37.77 | 28.28 | 869,340 | 0 |
| [Follow-up v14](../long-replay-v14/native-challenge-r14.json) | 162 | 4,501 | 39.11 | 26.22 | 887,924 | 0 |
| [Follow-up v15](native-challenge-r15.json) | 162 | 4,501 | 22.21 | 16.46 | 867,220 | 0 |

The counts of executed pairs and input positions are identical between versions for both tests. Shared CPU contention and variable start costs prevent causal conclusions about runtime. Each diagnostic had an empty inherited environment except the stated settings. Local classifiers were explicitly installed. All generative, fallback and memory providers were disabled, with no paid or cloud calls. No Docker container was used for this supplement.

## Reproduction

Verify from this folder with Python 3.12. [replay.py](replay.py) checks the v14 archive and changes only the allowed application identity in the installed-model harness. The v14 [method and input digests](../long-replay-v14/REPLAY.md) still apply. The resource ceilings are one CPU, 2 GiB address space, 180 seconds, 512 pairs and eight probes per record.

```sh
sha256sum --check --strict RECEIPTS.sha256
python3 -IB compare.py | cmp - comparison.json
python3 -IB ../long-replay-v13/check_scope.py scope-r15.json
```

Set `R15` to the clean application checkout at the revision above. Select the installed Python environment containing the backend dependencies, classifier bundle `membership-v1-f7a8bc7dd0922b01` and test dependencies on `PATH`. The first four runs require no models. The next two require the installed bundle and have variable timing.

```sh
clean_python() {
    env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 python3 -IB "$@"
}
clean_python ../long-replay-v12/actor_probe.py "$R15/backend" | cmp - actor-r15.json
clean_python ../long-replay-v13/scope.py "$R15/backend" | cmp - scope-r15.json
clean_python ../long-replay-v13/topic.py "$R15/backend" | cmp - topic-r15.json
clean_python ../long-replay-v14/challenge.py "$R15/backend" | cmp - challenge-r15.json
fresh=$(mktemp -d)
clean_python replay.py "$R15/backend" > "$fresh/native-ordinary-r15.json"
clean_python replay.py "$R15/backend" --challenge > "$fresh/native-challenge-r15.json"
```

This prospective failure check deliberately exits 1 for the remaining three direct assertions and 480 simulated positives.

```sh
python3 -IB ../long-replay-v14/check_challenge.py challenge-r15.json
```

The existing targeted regression suite passed 275 tests with three warnings in 32.92 seconds.

```sh
(
  cd "$R15/backend"
  env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 \
    ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled \
    ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=disabled \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    python3 -B -m pytest -q --tb=short -p no:cacheprovider tests/test_discourse_actor.py \
      tests/test_discourse_scope.py tests/test_disputed_membership.py
)
```
