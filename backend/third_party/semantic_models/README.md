# Optional semantic assets

The worker installer copies the following published tokenizers and quantized models unchanged. This repository includes their names, source revisions, size limits and SHA-256 values in [the asset manifest](../../app/agent/offline_nli.py). It does not contain the model weights. The upstream model cards at both revisions declare the [Apache License, Version 2.0](LICENSE). Neither revision lists a separate NOTICE file. Include this attribution and license when distributing a worker image with these files installed.

| Publisher and source | Revision | Files at origin |
| --- | --- | --- |
| [Moritz Laurer, ModernBERT-large-zeroshot-v2.0](https://huggingface.co/MoritzLaurer/ModernBERT-large-zeroshot-v2.0/tree/a51e07b524299e309dd2b88d48b0cfa2bd9ec598) | a51e07b524299e309dd2b88d48b0cfa2bd9ec598 | tokenizer.json and onnx/model_quantized.onnx |
| [cross-encoder, nli-deberta-v3-xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/tree/a150876415327c80daeff35ca6f68f5ed8cf5c24) | a150876415327c80daeff35ca6f68f5ed8cf5c24 | tokenizer.json and onnx/model_quint8_avx2.onnx |

The distribution terms of the Python runtime packages are in their respective package metadata. The upstream publishers have no role in AdBot's classification policy or verification decisions.
