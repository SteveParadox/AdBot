# Compact evidence decisions

[Findings](FINDINGS.md) · [Frozen results](complete/scores.json)

This directory is a public-only diagnostic. It uses the existing public projection, model helper and host grader in scripts.adbot_gym4.adaptive. It does not call the product or any remote service. See PREREGISTRATION.md for the planned method.

The first process stopped on a shared memory controller OOM event after 187 compact decisions. Its model server exited. A separate process started at 15:46:57 UTC after the competing large workload had stopped. The memory controller still showed the same event counts and usage had fallen to 2,173 MiB of 32,768 MiB. FOLLOWUP.md records the conditions for continuing. Every original decision was preserved byte for byte. The two sessions used identical model, decoding, CPU and individual case limits. Neither process opened any keys.

## How to reproduce

Use the recorded project checkout and Python environment, or adjust the path prefixes to your workspace. Start in this artifact directory. The local server helper verifies the model hash and build, binds to loopback with a temporary credential and disables GPU inference. No credentials or model weights are included.

```bash
source /workspace/stage4/env.sh
export PYTHONPATH=/workspace/adaptive/impl:/workspace/adaptive/impl/backend
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR=/workspace/adaptive/qwen_study
sha256sum -c PREREGISTRATION.sha256
sha256sum -c SCHEDULING.sha256
sha256sum -c FOLLOWUP.sha256
sha256sum -c CHECKPOINT.sha256
nice -n 15 "$PY" -B grade_frozen.py complete --verify-only
```

The replay command checks the registered source and input hashes and the frozen prediction files before it reads the public annotations. It recomputes the scores, with no inference. For a new run, use a fresh output directory.

```bash
nice -n 15 "$PY" -B run.py \
    --server /workspace/adaptive/models/llama-b13729/llama-server \
    --model /workspace/adaptive/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
    --wall-s 6650 --out repeat
```

SCHEDULING.md records the change to the process-level wall allowance during inference, before scoring. If the initial process reaches its wall cap with fewer than 596 decisions, resume the same run immediately. An incomplete primary arm at this point makes the initial process exit with “incomplete primary sample”. Its flushed prefix can still be resumed. If all 596 decisions completed in one process, skip the continuation and grade repeat directly.

```bash
nice -n 15 "$PY" -B resume.py \
    --server /workspace/adaptive/models/llama-b13729/llama-server \
    --model /workspace/adaptive/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
    --initial repeat --extra-s 5400 --out repeat-complete
nice -n 15 "$PY" -B grade_frozen.py repeat-complete
nice -n 15 "$PY" -B grade_frozen.py repeat-complete --verify-only
```

The original commands used `--out run` and then `--initial run --extra-s 5400 --out complete --checkpoint-sha 35a444f86f3cf2a7423ef3aceb61a020d06938e03123f2c83c4bd4c44714dfac` for the documented memory stop. The hash is specific to that checkpoint. A fresh run need not reproduce the stop.

The initial files under run/ include checkpoint.json, which records the stop and commits the original prefix. Under complete/, registration.json records source hashes before reading inputs. predictions.jsonl contains one normalized result per decision, addressed by zero-based line number within its public input file. continuation.json commits to the initial prefix, memory checkpoint and scheduling amendment. runtime.json records input hashes, model and runner metadata, wall time including the pause and follow-up process resources. freeze.json binds these files before any public key file is opened. scores.json contains aggregates only. The hashes enable consistency checks. They are not an externally timestamped or blinded trial.

## Reading the comparison

* The primary endpoint requires the right class and exactly the right reference set. The public grader scores the union of indices. Separate support and opposition are retained in the compact predictions, but their individual polarity is not annotated.
* The existing direct control already requests a JSON schema. The compact arm changes the grammar, instruction and input presentation, including source metadata. It explicitly distinguishes contradiction from unresolved conflict. The direct control does not expose this distinction. Its contradiction flag is true only for nonmatch. The comparison cannot isolate decoder effects or verify a reasoning process.
* Deltas are compact minus direct on paired examples. The paired bootstrap resamples whole public domains and keeps both predictions together. Intervals are descriptive, especially with few domains. If a replay is cut short, compare only its randomized prefix. A subset can have incomplete contrast groups, so group-level scores are omitted for partial control samples.
* Token usage is the reported prompt and completion count, including reused prompt tokens as reported by the server. The combined upper bound charges the full 8,192-token context for any call without usage data. CPU resource statistics include initialization. Peak cgroup usage is sampled before calls, shared with other processes. Wall latency is machine- and load-dependent. The compact arm runs first, so differences in latency need not be causal. An independently repeated run may reach a different number of control rows before the wall cap.
