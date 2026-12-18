"""Rebuild a disclosed v12 worker from the locked v11 source. No network required."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "released-longcatalog"
RELEASE = "09f54541dcc3ce32a5bca4a7a70c5f0ba7f867d4d8778714817bea40d191aa6a"
PANEL = "c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205"
WORKER = "4589fa57ce14a5bff1b3961b3f2f626a3c2268ab49c710c1f589aa0538736b7a"
V11 = "36ca649ea54fe175e8b8c36fbed31fa9fb7c8954"
V12 = "ac4095aa9684005dd5764388a38915a46971d042"
TREES = ("4935ab45dd8e8b102588680962251a2d71fe8421", "b7af927807a07571afa47f9d6e6adc6c81d13c15")
VERSIONS = ((V11, V12), TREES, ("membership-v11", "membership-v12"), ("paired-v22", "paired-v23"))
PATCHES = {
    "stage.py": VERSIONS[:2],
    "run.py": (*VERSIONS[2:], ("== 130,", "== 131,")),
    "canary.json": (),
    "adapter/entry.py": VERSIONS[2:],
    "METHODS.md": (*VERSIONS, ("Independent installed candidate, worker 1", "Disclosed regression, worker 2"),
                   ("This is a private, single-attempt component evaluation.",
                    "This is a disclosed, single-attempt replay of the retired panel.")),
}


def verified(path, digest):
    data = (SOURCE / path).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"integrity failure at {path}")
    return data


def frozen():
    release = verified("RELEASE.sha256", RELEASE).decode().splitlines()
    for line in release:
        digest, path = line.split("  ", 1)
        verified(path, digest)
    manifest = verified("development.manifest.json", PANEL)
    configs = json.loads(verified("worker-r11/worker.lock.json", WORKER))
    yield "development.manifest.json", manifest
    for name, digest in json.loads(manifest).items():
        yield name, verified(name, digest)
    for name, changes in PATCHES.items():
        source = verified("worker-r11/" + name, configs["sha256_and_sizes"][name][1]).decode()
        for old, new in changes:
            if source.count(old) != 1:
                raise ValueError(f"pin count changed in {name}")
            source = source.replace(old, new)
        yield "worker/" + name, source.encode()


def stage(root):
    root.mkdir(mode=0o700)
    for name, data in frozen():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(data)
    (root / "worker/receipts").mkdir(mode=0o700)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("fresh_directory", type=Path)
    stage(parser.parse_args().fresh_directory)
