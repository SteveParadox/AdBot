"""Optional explicit public download of pinned replay resources. No provider credentials used."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent


def install(alias, assets):
    model = json.loads((HERE / "manifest.json").read_text())[alias]
    root = assets / model["model"]
    root.mkdir(parents=True, exist_ok=True)
    for item in model["files"]:
        dest = root / Path(item["path"]).name
        if dest.exists():
            with dest.open("rb") as handle:
                if file_digest(handle, "sha256").hexdigest() == item["sha256"]:
                    continue
            raise ValueError("Existing destination has an unexpected digest")
        url = f'https://huggingface.co/{model["model"]}/resolve/{model["revision"]}/{item["path"]}'
        with NamedTemporaryFile(dir=root, delete=False) as handle:
            temp = Path(handle.name)
        try:
            size = 0
            digest = sha256()
            with urlopen(url, timeout=180) as stream, temp.open("wb") as out:
                if urlsplit(stream.geturl()).scheme != "https":
                    raise ValueError("Unexpected download scheme")
                while block := stream.read(1024 * 1024):
                    size += len(block)
                    if size > item["bytes"]:
                        raise ValueError("Excess asset bytes")
                    digest.update(block)
                    out.write(block)
            if size != item["bytes"] or digest.hexdigest() != item["sha256"]:
                raise ValueError("Asset does not match manifest")
            dest.hardlink_to(temp)
        finally:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("alias", choices=["modernlarge", "debx"])
    parser.add_argument("--assets", type=Path, required=True)
    args = parser.parse_args()
    install(args.alias, args.assets)
