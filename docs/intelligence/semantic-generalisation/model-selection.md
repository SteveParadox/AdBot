# Model selection and offline operation

## Deployment decision

The optional ONNX diagnostic belongs under `scripts/adbot_gym4/semantic_experiment`. It has no application entry point, no startup download, no remote model client and no permission to act. No graph or tokenizer is vendored. The application retains its existing dependency set when this diagnostic is absent. The four checkpoints were compared as research candidates. The evidence does not support activating any of them as a general autonomous qualification policy.

## Pinned evidence

These are upstream model repository revisions, distinct from library source revisions. Each pinned model card declares Apache-2.0. The experiment uses the published quantized exports, never custom Python from a model repository. Review the terms of any additional training datasets separately. When distributing weights or derivatives, retain the applicable license, any notices and modification information. No training corpus is redistributed here.

| Candidate and pinned model card | Purpose and verified configuration | Bytes including tokenizer |
| --- | --- | ---: |
| [MiniLM L6 v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) | Sentence Transformers bi-encoder, six layers. The card's masked mean pooling and L2 normalization yield 384-dimensional vectors. Dot products are used for ranking only. | 23,513,036 |
| [Mixedbread xsmall](https://huggingface.co/mixedbread-ai/mxbai-rerank-xsmall-v1/tree/b5c6e9da73abc3711f593f705371cdbe9e0fe422) | Joint query-passage cross-encoder with one relevance logit. Larger scores rank first within the same candidate. | 95,894,941 |
| [DeBERTa v3 xsmall NLI](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/tree/a150876415327c80daeff35ca6f68f5ed8cf5c24) | SNLI and MultiNLI training. The model config orders outputs as contradiction, entailment, neutral. The diagnostic returns entailment, neutral, contradiction. | 96,033,692 |
| [ModernBERT large zero-shot v2](https://huggingface.co/MoritzLaurer/ModernBERT-large-zeroshot-v2.0/tree/a51e07b524299e309dd2b88d48b0cfa2bd9ec598) | The config has entailment and non-entailment. This binary checkpoint cannot measure contradiction. The uniform interface reserves a zero third field. Only the first score enters the fusion fit. | 401,659,087 |

The pinned configs and cards were checked against graph outputs on CPU. Graph names, lengths and SHA-256 expectations are in `semantic_onnx.ASSETS`. The three non-MiniLM artifacts were reverified from the earlier installed experimental prefix. Model identity and integrity metadata overlap with #40. No #40 inference code, learned coefficients or lexical assets are imported. MiniLM was downloaded separately and the explicit installer was independently run for that graph. The full four-checkpoint installer was not rerun over the three preinstalled assets. Total installation size is 617,100,756 bytes plus wheels.

## Reproduce from the repository root

Use Python 3.12 on Linux x86-64 with AVX2. Set `APP_PYTHON` to the absolute path of the separate backend Python executable with the original backend requirements installed. The command below uses an unmodified Git checkout for the application baseline and the existing Gym runtime and semantic locks for an isolated model environment. Keep the virtual environment and the scratch directory outside the source tree. Fetch the model files only in the explicit installation phase. No inference credentials are needed.

```bash
D="$PWD/scripts/adbot_gym4/semantic_experiment"
work="$(mktemp -d)"
git worktree add --detach "$work/base" f59cdf3ba6bd71792080c83c6219ed299bcbaf94
python3.12 -m venv "$work/nli"
P="$work/nli/bin/python"
"$P" -m pip install -r scripts/adbot_gym4/runtime.lock -r scripts/adbot_gym4/semantic.lock
"$P" -IB "$D/install_models.py" --directory "$work/assets" minilm reranker deberta modernbert
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
"$P" -IB "$D/check.py" "$work/assets" "$work/assets"
for batch in 1 4
do
  "$P" -IB "$D/probe.py" --base "$work/base" --app-python "$APP_PYTHON" \
    --assets "$work/assets" --encoder "$work/assets" --output "$work/batch$batch.json" --batch-size "$batch"
done
for key in minilm reranker deberta modernbert
do
  timeout 270 "$P" -IB "$D/scale.py" "$key" "$work/assets"
done > "$work/scale.jsonl"
"$P" -IB "$D/summarize.py" > "$work/replayed-summary.json"
cmp "$D/summary.json" "$work/replayed-summary.json"
```

The summary replay reads the checked-in raw scores adjacent to the script. To summarize new runs, copy `summarize.py`, `probe.py` and `diagnostic.tsv` into the scratch directory and invoke the copied summarizer there. Timings and some quantized scores can vary by hardware, runtime and batch composition. The CLI checks integrity and fails explicitly for missing assets. Use a fresh trusted installation directory after a failed download. Removing the isolated prefix retires this experiment without any database migration or change to application configuration.

## Measured costs

Python 3.12.14, ONNX Runtime 1.22.1, NumPy 2.2.6 and tokenizers 0.22.2 ran on shared Linux x86-64 CPU, Intel Xeon Platinum 8573C with a four-CPU cgroup quota. Each model experiment used one worker process at a time with one inter-op and intra-op thread, CPU execution provider, sequential execution and no result cache. Other work shared the host. The 100 records each have three passages. MiniLM embeds a query and three passages per record. Each pair model scores all three passages offline to permit multiple ranking policies on identical outputs. These times include real local computation. No cloud calls, generated tokens or billed inference costs apply.

| Model, singleton | Cold imports, verification and graph init (s) | First record (ms) | Warm median / p95 ms | Warm records/s | Total CPU s | Peak RSS KiB | Rows / tokenizer tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MiniLM | 0.823 | 24.9 | 12.7 / 32.8 | 61.6 | 2.01 | 123,788 | 400 / 3,788 |
| Mixedbread | 4.969 | 69.3 | 72.6 / 84.3 | 14.2 | 9.83 | 500,100 | 300 / 4,994 |
| DeBERTa | 3.504 | 90.2 | 87.5 / 97.6 | 11.5 | 9.98 | 544,172 | 300 / 4,994 |
| ModernBERT | 7.578 | 376.9 | 253.1 / 358.8 | 3.8 | 31.66 | 1,234,508 | 300 / 5,201 |

Cold means a fresh process. Filesystem page caches were not flushed. Warm statistics use the following 99 records. RSS is the whole process peak including transient verification and graph compilation. It is neither steady-state usage nor the sum of simultaneous worker peaks. Tiny deployed graphs can still exceed a half-gigabyte during initialization. Batch size four reduced median record times to 5.4, 29.3, 41.5 and 159.0 ms in the same order. Run order and concurrent load confound throughput comparisons. Membership outcomes changed, as detailed in the [ablation](ablation-study.md).

## Operational limits

Private worker input includes only the relevant public synthetic records. No task contents are retained across workers. The diagnostic subprocess interface enforces a ten-minute process timeout. The adapter checks deadlines before and after each native call. It cannot interrupt a native call in flight. The separate CLI bounds the directory load probe to 270 seconds per model. Each call accepts one to 64 inputs, a maximum of eight simultaneous rows, up to 4096 characters per string and 256 tokens per sequence or pair. It rejects oversized input and invalid outputs. It reads pinned graph bytes into memory before initializing a native session. This trades a transient memory cost for loading exactly the verified bytes.

These synchronous research scripts must remain outside the application event loop. There is no production queue, distributed cancellation or automatic worker retry in this diagnostic. Never rely on an unavailable model for approval. Before any promotion, require reproducible independent runs, resource admission and per-task cancellation, partition caches by authorization scope and full evidence content, and retest batch sensitivity. Four offline smoke and refusal tests cover damaged bytes, missing files, overlong input, model shapes, expired budgets, label order, normalized embeddings and scalar relevance.

## Directory-scale CPU check

The load probe used 1,000 listing strings with numbered names, repeated predicate templates and an irrelevant sentence. It made a single unbatched forward pass per record on each model, measuring cumulative elapsed time at 100 and 1,000 including one cold load. Each bi-encoder invocation embedded only the candidate, equivalent to reusing a precomputed query. Each cross-encoder received one claim and one full observation. No results were cached. This describes computational cost, not 1,000 independent evaluation examples or an end-to-end workflow.

| Model | 100 records (s) | 1,000 records (s) | CPU s at 1,000 | Peak RSS KiB | Tokenizer tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| minilm | 0.76 | 4.03 | 3.99 | 121,804 | 23,244 |
| reranker | 5.56 | 25.48 | 24.90 | 498,088 | 29,483 |
| deberta | 4.80 | 26.88 | 26.09 | 541,772 | 29,483 |
| modernbert | 15.42 | 135.14 | 118.69 | 1,232,104 | 31,489 |

Even a single full pass of the larger checkpoint would consume a considerable fraction of many interactive job budgets. Profile targeted escalation on uncertain records separately before committing to this cost. The experiment performs zero remote requests during scoring. No provider inference fees apply. Local power, host CPU time and installation traffic have no measured monetary price here.
