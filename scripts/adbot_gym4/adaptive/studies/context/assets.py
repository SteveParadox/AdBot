"""Explicit offline study preparation. Never called by the application."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from ..nli import predict


@dataclass(frozen=True)
class Bundle:
    repo: str
    revision: str
    tokenizer: str
    model: str
    binary: str
    labels: tuple[str, ...]
    sizes: tuple[int, int]

    def files(self):
        yield "tokenizer.json", self.tokenizer, self.sizes[0]
        yield "onnx/" + self.model, self.binary, self.sizes[1]

    def resolve(self, root):
        return root / self.repo.replace("/", "--")

    def validate(self, root):
        directory = self.resolve(root)
        for name, commitment, size in self.files():
            path = directory / name
            if path.stat().st_size != size:
                raise ValueError("Wrong file size")
            predict.verify(path, commitment)
        return directory


BASE_TOKENIZER = predict.ASSETS["tokenizer.json"]
AVX2 = "model_quint8_avx2.onnx"
MODELS = {
    "small": Bundle(
        predict.MODEL,
        predict.REVISION,
        BASE_TOKENIZER,
        AVX2,
        predict.ASSETS[AVX2],
        predict.LABELS,
        (8656624, 87377068),
    ),
    "base": Bundle(
        "cross-encoder/nli-deberta-v3-base",
        "6c749ce3425cd33b46d187e45b92bbf96ee12ec7",
        BASE_TOKENIZER,
        AVX2,
        "36784d97274ef019db9f54fd16812f9a460e787703658b0f3b2200999692680b",
        predict.LABELS,
        (8656624, 244422412),
    ),
    "large": Bundle(
        "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
        "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7",
        "7aa118770f066a74530d161c7d0b994d0629cc0ff3a0df213f184192773f960a",
        "model_quantized.onnx",
        "2eb57451c9d94a868c3468182177ce75f20ca80cfa41f851af1d7e7e4dc57228",
        ("match", "unknown", "nonmatch"),
        (8648889, 642587601),
    ),
}


def fetch(model, root):
    bundle = MODELS[model]
    for name, commitment, size in bundle.files():
        path = bundle.resolve(root) / name
        if path.exists():
            predict.verify(path, commitment)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{bundle.repo}/resolve/{bundle.revision}/{name}"
        with (
            NamedTemporaryFile(dir=path.parent) as buf,
            urlopen(url, timeout=120) as response,
        ):
            if not response.geturl().startswith("https://"):
                raise ValueError("Unsafe redirect")
            while buf.tell() <= size:
                data = response.read(min(1 << 20, size + 1 - buf.tell()))
                if not data:
                    break
                buf.write(data)
            if buf.tell() != size:
                raise ValueError("Unexpected size")
            buf.flush()
            predict.verify(Path(buf.name), commitment)
            path.hardlink_to(Path(buf.name))
    bundle.validate(root)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("model", choices=MODELS)
    cli.add_argument("--download-for-research", action="store_true")
    args = cli.parse_args()
    if args.download_for_research:
        fetch(args.model, args.cache)
    print(MODELS[args.model].validate(args.cache))
