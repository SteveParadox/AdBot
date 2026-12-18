"""Optional online staging of pinned tensor files for this standalone study only."""

from hashlib import sha256
from pathlib import Path
import tempfile
from urllib.request import urlopen

# Size, publisher revision and checksum of each quantized Apache-2.0 release.
MODELS = {
    "0.8": (
        532_517_120,
        "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0",
        "bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517",
    ),
    "2": (
        1_280_835_840,
        "f6d5376be1edb4d416d56da11e5397a961aca8ae",
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ),
}


def target(size):
    repo = f"unsloth/Qwen3.5-{size}B-GGUF"
    return Path("models") / repo / f"Qwen3.5-{size}B-Q4_K_M.gguf"


def fetch(size):
    length, revision, expected = MODELS[size]
    file = target(size)
    file.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/unsloth/{file.parent.name}/resolve/{revision}/{file.name}"
    actual = sha256()
    with tempfile.TemporaryDirectory(dir=file.parent) as workspace:
        part = Path(workspace) / "download"
        with urlopen(url, timeout=180) as response, part.open("xb") as output:
            while chunk := response.read(2**21):
                if output.tell() + len(chunk) > length:
                    raise ValueError("Oversize tensor")
                actual.update(chunk)
                output.write(chunk)
        if actual.hexdigest() != expected or part.stat().st_size != length:
            raise ValueError("Wrong tensor revision")
        part.replace(file)


if __name__ == "__main__":
    for size in MODELS:
        fetch(size)
