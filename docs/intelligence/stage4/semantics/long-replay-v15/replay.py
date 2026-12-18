"""Verify the public v14 study and replay its supplemental probes with the v15 application."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "long-replay-v14"
PIN = "8a7388c1848efc2b7f9f595a2b1ecc3123e439a122a1ae25513a6ba5c2ec2b0c"
REVISION = "33220e35094cd26e1f3e66334af5b24ce7900995"
POLICY = "membership-v15"


def verified():
    data = (PRIOR / "RECEIPTS.sha256").read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("public study manifest mismatch")
    for line in data.decode().splitlines():
        digest, item = line.split("  ", 1)
        if sha256((PRIOR / item).read_bytes()).hexdigest() != digest:
            raise ValueError(f"changed archive entry {item}")
    return runpy.run_path(str(PRIOR / "native.py"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", type=Path)
    parser.add_argument("--challenge", action="store_true")
    args = parser.parse_args()
    harness = verified()
    harness["TARGETS"].clear()
    harness["TARGETS"][POLICY] = REVISION
    result = harness["invoke"](args.backend, args.challenge)
    if (result["policy"], result["revision"]) != (POLICY, REVISION):
        raise ValueError("wrong application")
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))
