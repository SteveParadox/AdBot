"""Restage the v12 comparison, changing only application, policy and description pins."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "long-replay-v12"
RECEIPTS = "a53d531ea8b2e1e7114efbc1eed8b192b6f7359b9c352d99046cacad3f9a0e76"
REVISION = "c1f1adcbf9001bd432707d7255edcaf4cc518935"
TREE = "9e2fea9f8dc66628afae9cf5b94cab32cdb94b1b"
POLICY = ("membership-v13", "paired-v24")


def verified(name, expected):
    raw = (PRIOR / name).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"v12 evidence mismatch at {name}")
    return raw


def previous():
    for line in verified("RECEIPTS.sha256", RECEIPTS).decode().splitlines():
        digest, name = line.split("  ", 1)
        verified(name, digest)
    return runpy.run_path(str(PRIOR / "prepare.py"))


def stage(root):
    v12 = previous()
    v12["stage"](root)
    refs = ((v12["V12"], REVISION), (v12["TREES"][1], TREE))
    policies = tuple(zip((x[1] for x in v12["VERSIONS"][2:]), POLICY, strict=True))
    for name, replacements in {
        "stage.py": refs,
        "run.py": policies,
        "adapter/entry.py": policies,
        "METHODS.md": (*refs, *policies, ("worker 2", "worker 3")),
    }.items():
        path = root / "worker" / name
        source = path.read_text()
        for old, new in replacements:
            if source.count(old) != 1:
                raise ValueError(f"pin count changed in {name}")
            source = source.replace(old, new)
        path.write_text(source)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("fresh_directory", type=Path)
    stage(parser.parse_args().fresh_directory)
