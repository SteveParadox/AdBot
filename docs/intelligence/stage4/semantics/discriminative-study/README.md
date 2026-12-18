# Rejected local discriminator experiment

The versioned 96-row [development set](../released-v1/development.json) supplied a common diagnostic for the [earlier classifier study](../model-study/README.md) and this December 18 extension. Both models read a projection of the observed fields without answer keys. Two fixed instructions asked for membership. Each observation received one forward pass per instruction. The classifier read the three next-token logits for Yes, No and Unknown, then selected the largest. This used local neural inference. It generated no tokens, contacted no provider and cost no billed API credits.

These are exploratory results on known material. Five framings were initially smoke-tested on three development records. Frames 2 and 3 were used on the full panel. The [scorer](fixed_report.py) computes the mean of match and nonmatch F1 within each objective and averages those results. Incorrect abstentions count as misses. Read each raw confusion key as truth / prediction. The full uncertainty and negative-control gates still apply to any proposed implementation.

| Qwen3.5 Q4_K_M | Frame | Macro F1 | Input tokens | CPU seconds, all rows | Median CPU s | Median elapsed s | p95 elapsed s | Peak process MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0.8B | 2 | .6090 | 8,518 | 185.14 | 1.958 | 2.710 | 6.531 | 818.8 |
| 0.8B | 3 | .4362 | 6,694 | 147.63 | 1.515 | 2.107 | 5.546 | 818.8 |
| 2B | 2 | .6414 | 8,518 | 386.34 | 3.911 | 5.419 | 12.596 | 1,862.2 |
| 2B | 3 | .7052 | 6,694 | 320.38 | 3.333 | 4.727 | 9.504 | 1,862.2 |

Each model processed 96 distinct inputs twice, for 384 passes in total. Timing measures score evaluation and excludes tokenization, file validation and model load. Peak process memory includes load and both frames. The shared four-CPU host was also running tests, so CPU time is more comparable than wall time. A single 2B process leaves little room within a 2 GiB worker budget. Even its strongest tested framing fell short of the original two-encoder result of .8261 on the same development inputs. The comparison measures these configurations, with different calibration and prompt strategies. It cannot isolate model size. Neither model is installed by AdBot or used for evaluation of the product.

## Reproduction

The [0.8B](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/tree/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0) and [2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/tree/f6d5376be1edb4d416d56da11e5397a961aca8ae) Apache-2.0 tensor revisions, lengths and digests are pinned in [assets.py](assets.py). The score worker rechecks the file before opening it. The tensor files are not distributed in this repository. Use a separate environment on Linux x86-64 with CPython 3.12.14, GCC, CMake and AVX-512. Build with one scoring and one batch thread. The scoring process uses no GPU. Platform-dependent floating point and elapsed times can vary. Run from this directory.

```sh
# Regrade the original files with Python only.
for size in 0.8 2
do
  python3 -B fixed_report.py "results/dev-$size.jsonl" | cmp - "results/dev-$size-grades.json"
done

# Optional online installation of the two study assets and local dependencies.
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r runtime.lock
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CMAKE_BUILD_PARALLEL_LEVEL=2
export CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_AVX512=ON -DLLAMA_CURL=OFF -DGGML_OPENMP=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=OFF"
python -m pip install --no-deps --require-hashes -r local-fixed.lock
python -m pip check
python assets.py

# Offline replay using a new destination. Keep the original raw attempts immutable.
unset ADBOT_GROQ_API_KEY
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
out=$(mktemp -d)
python -B transfer_projection.py > "$out/evidence.jsonl"
for size in 0.8 2
do
  nice -n 8 python -B fixed_scores.py "$size" 23 < "$out/evidence.jsonl" > "$out/dev-$size.jsonl"
  python -B fixed_report.py "$out/dev-$size.jsonl" > "$out/dev-$size-grades.json"
done
```

The [raw 0.8B scores](results/dev-0.8.jsonl) and [raw 2B scores](results/dev-2.jsonl) include prompt versions, per-input scores, resource use and opaque IDs. The probability values are normalized over the three labels only and do not estimate correctness.
