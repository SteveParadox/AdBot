"""Operator-only installer for the pinned Apache-2.0 entailment and ranking models."""

import argparse
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

from app.agent.offline_nli import ASSETS, ASSET_DIR, REVISION, open_asset, verify


def install(source=None):
    ASSET_DIR.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ASSET_DIR.parent) as directory:
        staging = Path(directory)
        for asset in ASSETS:
            target = staging / asset.revision
            target.mkdir()
            for relative, expected in asset.files().items():
                name = Path(relative).name
                if source is not None:
                    with open_asset(source / asset.repository / name) as handle, (target / name).open("wb") as out:
                        verify(handle, expected, out)
                else:
                    url = f"https://huggingface.co/{asset.repository}/resolve/{asset.revision}/{relative}"
                    with urlopen(url, timeout=120) as response, (target / name).open("wb") as out:
                        remaining = expected[0] + 1
                        while remaining > 0:
                            chunk = response.read(min(remaining, 1 << 20))
                            if not chunk:
                                break
                            remaining -= len(chunk)
                            out.write(chunk)
                    with open_asset(target / name) as handle:
                        verify(handle, expected)
        ASSET_DIR.mkdir(exist_ok=True)
        ASSET_DIR.chmod(0o755)
        for path in staging.iterdir():
            (ASSET_DIR / path.name).mkdir(exist_ok=True)
            (ASSET_DIR / path.name).chmod(0o755)
            for file in path.iterdir():
                os.chmod(file, 0o644)
                os.replace(file, ASSET_DIR / path.name / file.name)
        (ASSET_DIR / "installed").touch(mode=0o644)
        (ASSET_DIR / "installed").chmod(0o644)
    print(f"Installed and verified {REVISION} in {ASSET_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Offline root containing each repository with its two pinned files")
    install(parser.parse_args().source)
