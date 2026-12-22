# Fitting and evaluating local semantic classifiers

**Research only. Keep the application unchanged.** A full objective improved transfer on long descriptions relative to a role gloss. It still accepted 48 unsupported matches and its match precision was 73.0%. The [independently calibrated abstention policy](calibration/README.md) reduced those errors to 12 at the cost of 90 correct definite decisions. Neither policy meets the release gate.

## Fixed comparisons

The [initial study](PROTOCOL.md) fits 1,503 observations across 71 catalogs, selects on 567 observations across 24 separate catalogs, then measures previously released long descriptions and controls. Validation contributes to selection. The other panels were previously exposed in other research. None are fresh acceptance data. The [expanded comparison](SECOND_STUDY.md) adds independently reviewed training data only.

| Input and evaluation | Initial F1 | Selected F1 | Unsupported inclusions | Match precision |
|---|---:|---:|---:|---:|
| Role, validation | .5845 | .8322 | 35 | 182/217 |
| Request, validation | .3299 | .8228 | 54 | 190/244 |
| Role, long | .5892 | .7257 | 54 | 114/168 |
| Request, long | .3922 | .7688 | 48 | 130/178 |
| Role, controls | .6349 | .7645 | 23 | 66/89 |
| Request, controls | .3208 | .8258 | 29 | 75/104 |

[Raw role](raw/role.json) and [request](raw/objective.json) contain ordered logits, epoch history, input digests, consumption, and checkpoint digests. The [regraded report](role-objective.json) includes catalog intervals, confusion matrices, coverage, inappropriate decisions, calibration error and resource costs. The selected epoch was four in each arm. Role took 1,460.57 CPU seconds, 2,649.38 wall seconds and 2,888,876 KiB peak RSS. Full request took 1,753.86 CPU seconds, 2,704.40 wall seconds and 3,126,444 KiB peak RSS. Selected long inference used 71.3 and 87.1 CPU ms per evaluated example respectively in batches. Timings are local observations. Neither model is installed as a provider. No generative requests were used.

## Offline reproduction

Use a clean full checkout at this study, CPython 3.12 Linux x86-64 and an isolated environment. The archived grade can also be replayed with the repository's semantic dependencies. During installation only, obtain the CPU PyTorch wheel from the PyTorch CPU index and the three public files from [cross-encoder/nli-deberta-v3-xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/tree/a150876415327c80daeff35ca6f68f5ed8cf5c24) at the pinned revision under Apache 2.0. Verify licensing and retain upstream notices if redistributing. No weights are included here. Run in this directory, with MODEL and WHEELS pointing to new empty directories and OUTPUT to a private writable directory for study outputs.

```sh
set -eu
python -m pip download --no-deps --only-binary=:all: --dest "$WHEELS" \
  --index-url https://download.pytorch.org/whl/cpu 'torch==2.8.0+cpu'
python -m pip install --only-binary=:all: --require-hashes --find-links "$WHEELS" -r runtime.lock
revision=a150876415327c80daeff35ca6f68f5ed8cf5c24
for file in config.json model.safetensors tokenizer.json; do
  curl -fsSL "https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/resolve/$revision/$file" -o "$MODEL/$file"
done
```

Disconnect the network after installation. [The loader](train.py) reads only verified local files, checks every SHA-256 against [the manifest](pairs.py), rejects unexpected state keys, keeps the input embeddings frozen, and limits length to 160 without truncation. Training uses a single CPU thread, batch size 16, four epochs and a six-hour wall limit per arm. Use a fresh output directory for each experiment. Do not load experimental checkpoints into AdBot.

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OMP_NUM_THREADS=1
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
python -B grade.py raw/role.json raw/objective.json | diff - role-objective.json
for mode in role objective augmented joint; do
  python -B train.py "$MODEL" "$OUTPUT" "$mode"
done
python -B grade.py "$OUTPUT"/role.json "$OUTPUT"/objective.json > "$OUTPUT/first.json"
python -B grade.py "$OUTPUT"/augmented.json "$OUTPUT"/joint.json > "$OUTPUT/expanded.json"
```

Only exact regrading of archived files should match every byte. New runs have different resource measurements and may vary numerically between CPU builds.

## Expanded training results

The [second protocol](SECOND_STUDY.md) retained 3,405 training judgments after disputed descriptions were removed. The corpus, validation rule and two encodings were fixed before measurement. The [raw augmented](raw/augmented.json) and [joint](raw/joint.json) receipts support [regrading](expanded.json) and the [fixed abstention comparison](calibration/augmented-joint.json). Validation determined the selected epoch. The transfer and control catalogs were previously released. No fresh acceptance data were used.

| Model input | Epoch | Validation F1 (567) | Long F1 (390) | Long correct | Correct / predicted matches | Paraphrase recall | Control F1 (232) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original request | 4 | .8228 | .7688 | 299 | 130/178 | 42/50 | .8258 |
| Request with more training examples | 2 | .8387 | .7906 | 310 | 130/176 | 41/50 | .8208 |
| Request plus role gloss with more training examples | 4 | .8480 | .7380 | 284 | 134/199 | 42/50 | .7853 |

Adding training examples gained eleven correct long judgments and removed two unsupported matches. The joint encoding won validation but produced 65 unsupported matches on long descriptions, versus 46 with the augmented request. Catalog bootstrap 95% intervals for long F1 were .7385–.8406 and .6775–.7923 respectively for augmented and joint. The data do not justify promotion. The frozen selective policy brought unsupported matches down to eight for augmented and 26 for joint. It withheld 118 and 61 correct determinate decisions respectively. Long F1 fell to .5719 and .6650 with that policy.

The augmented run consumed 2,975.09 CPU seconds, 5,283.70 elapsed seconds and 2,772,552 KiB peak RSS. Joint consumed 3,266.72 CPU seconds, 4,685.84 elapsed seconds and 2,913,228 KiB. Both ran with one CPU thread on shared hardware and overlapped. An attempted duplicate joint launch stopped at the existing-checkpoint guard. It produced no additional trial. Weights remain outside the repository and application. Regrade from this directory with the study dependencies installed.

```sh
python -B grade.py raw/augmented.json raw/joint.json | diff - expanded.json
(cd calibration && python -IB selective.py ../raw/augmented.json ../raw/joint.json | diff - augmented-joint.json)
```
