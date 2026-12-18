"""Build the same offline worker as v13 from authenticated public source files."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "long-replay-v13"
TRACKED = "5bed1010f319a5d499a134e57ccb087cc7523c0ad0cfa5fdd99f9cb087528961"
REVISION = "9100548a46a5943d4e743b6ffc9245872f234f5e"
TREE = "fa61223f8b3470f32c31e6046afee7647cf51ddd"
POLICY = ("membership-v14", "paired-v25")


def previous():
    data = (PRIOR / "RECEIPTS.sha256").read_bytes()
    if sha256(data).hexdigest() != TRACKED:
        raise ValueError("v13 tracked evidence manifest mismatch")
    for line in data.decode().splitlines():
        expected, name = line.split("  ", 1)
        if sha256((PRIOR / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"v13 evidence mismatch at {name}")
    return runpy.run_path(str(PRIOR / "prepare.py"))


def stage(root):
    prior = previous()
    prior["stage"](root)
    refs = ((prior["REVISION"], REVISION), (prior["TREE"], TREE))
    policies = tuple(zip(prior["POLICY"], POLICY, strict=True))
    for name, replacements in {
        "stage.py": refs,
        "run.py": policies,
        "adapter/entry.py": policies,
        "METHODS.md": (*refs, *policies, ("worker 3", "worker 4")),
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
