# Optional semantic assets

The worker installer copies the following published tokenizers and quantized models unchanged. This repository includes their names, source revisions, size limits and SHA-256 values in [the asset manifest](../../app/agent/offline_nli.py). It does not contain the model weights. All three upstream model cards declare the [Apache License, Version 2.0](LICENSE). None of these revisions list a separate NOTICE file. Include the attribution and license when distributing a worker image with these files installed.

| Publisher and source | Revision | Files at origin |
| --- | --- | --- |
| [Moritz Laurer, ModernBERT-large-zeroshot-v2.0](https://huggingface.co/MoritzLaurer/ModernBERT-large-zeroshot-v2.0/tree/a51e07b524299e309dd2b88d48b0cfa2bd9ec598) | a51e07b524299e309dd2b88d48b0cfa2bd9ec598 | tokenizer.json and onnx/model_quantized.onnx |
| [cross-encoder, nli-deberta-v3-xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/tree/a150876415327c80daeff35ca6f68f5ed8cf5c24) | a150876415327c80daeff35ca6f68f5ed8cf5c24 | tokenizer.json and onnx/model_quint8_avx2.onnx |
| [Mixedbread, mxbai-rerank-xsmall-v1](https://huggingface.co/mixedbread-ai/mxbai-rerank-xsmall-v1/tree/b5c6e9da73abc3711f593f705371cdbe9e0fe422) | b5c6e9da73abc3711f593f705371cdbe9e0fe422 | tokenizer.json and onnx/model_quantized.onnx |

The [Mixedbread license](https://huggingface.co/mixedbread-ai/mxbai-rerank-xsmall-v1/blob/b5c6e9da73abc3711f593f705371cdbe9e0fe422/LICENSE) at that revision has SHA-256 `4b0dfefcb74f1e50a8df72a9f2bf0088753f8568bc479387292469b4948705d4`.

The distribution terms of the Python runtime packages are in their respective package metadata. The upstream publishers have no role in AdBot's classification policy or verification decisions.
