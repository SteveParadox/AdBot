"""Explicit installation of pinned, passive data. No network during scoring."""

from __future__ import annotations

from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

SOURCE = "tasksource/ModernBERT-base-nli"
SOURCE_AT = "de4ab7e77845098b7fab7f6ab9d370ddff27b19c"
EXPORT = "onnx-community/ModernBERT-base-nli-ONNX"
EXPORT_AT = "257f45d1807508f060b054de8bd22ce03640ddd3"
SPECS = {
    "config": (
        "config.json",
        5614,
        "297fb997aa88788dc3886b5a2ad3e1c2144a5f6b0fd0706c504915c36bd89117",
    ),
    "tokenizer": (
        "tokenizer.json",
        3583499,
        "05c5c40d6a7c23400de4486f6cb365b9a858de6da81bdcbfe1aff016d2a2cc23",
    ),
    "fp32": (
        "onnx/model.onnx",
        598810121,
        "3377aac8fc0976d8a089c5032e74474e67b0675b16791134d5ea3051f7e4c0fb",
    ),
    "q4": (
        "onnx/model_q4.onnx",
        224579984,
        "2b59d7f59a1075036384725e739c9e3a9fb9cbc846b9ea2ffbbdff1939c94636",
    ),
    "int8": (
        "onnx/model_int8.onnx",
        150873420,
        "18e5092f3611e732cef56ec4d1caec3ba10567ebdb4b72a37cc4427b758d40f4",
    ),
}
VARIANTS = ("fp32", "q4", "int8")


def digest(path: Path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(path, spec):
    if (
        not path.is_file()
        or path.is_symlink()
        or path.stat().st_size != spec[1]
        or digest(path) != spec[2]
    ):
        raise ValueError(f"Asset {path.name} missing or mismatched")


def inputs(folder, variant):
    files = {}
    for name in (variant, "config", "tokenizer"):
        spec = SPECS[name]
        path = folder / Path(spec[0]).name
        verified(path, spec)
        files[name] = path
    if json.loads(files["config"].read_bytes())["id2label"] != {
        "0": "entailment",
        "1": "neutral",
        "2": "contradiction",
    }:
        raise ValueError("Unexpected NLI label order")
    return files


def install(folder, variant):
    """Fetch only the required exported weights and JSON configuration."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in ("config", "tokenizer", variant):
        spec = SPECS[name]
        path = folder / Path(spec[0]).name
        if not path.exists():
            target = path.with_suffix(path.suffix + ".partial")
            count = 0
            try:
                with (
                    target.open("xb") as output,
                    urlopen(
                        f"https://huggingface.co/{EXPORT}/resolve/{EXPORT_AT}/{spec[0]}",
                        timeout=90,
                    ) as source,
                ):
                    for block in iter(lambda: source.read(1 << 20), b""):
                        count += len(block)
                        if count > spec[1]:
                            raise ValueError(f"Excess length {name}")
                        output.write(block)
                verified(target, spec)
                target.rename(path)
            except Exception as error:
                # Never expose signed CDN headers or redirects.
                raise RuntimeError(
                    f"Installation failed {name}: {type(error).__name__} {getattr(error, 'code', '')} ({count} bytes)"
                ) from None
        verified(path, spec)
        print(f"{name} verified", flush=True)
    inputs(folder, variant)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    install(args.folder, args.variant)
