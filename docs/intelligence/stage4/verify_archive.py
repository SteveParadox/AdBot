"""Check local input commitments, including a retired adapter at its own revision."""

import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT.relative_to(ROOT.parents[2])
TRANSFER = Path("reviews/scope-final/transfer/LOCK")
INITIAL = "0fdbcfea90c0addaa889b5f9c688c1d36d33bed6"


def verify(manifest):
    parent = manifest.parent
    if manifest.name.startswith("LOCK"):
        parent = parent.parent
    total = 0
    historic = manifest.relative_to(ROOT) == TRANSFER
    for line in manifest.read_text(encoding="utf-8").splitlines():
        fields = re.fullmatch(r"([a-f0-9]{64}) [ *](.+)", line)
        if not fields:
            raise ValueError(f"Malformed receipt in {manifest}")
        expected, name = fields.groups()
        path = (parent / name).resolve()
        relative = path.relative_to(ROOT)
        if historic:
            # The decimal comparison replaced run.py. LOCK-decimal covers the current file.
            data = subprocess.check_output(
                ["git", "show", f"{INITIAL}:{ARCHIVE / relative}"], cwd=ROOT
            )
        else:
            data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Mismatch in {manifest.relative_to(ROOT)} for {name}")
        total += 1
    if not total:
        raise ValueError(f"Empty receipt in {manifest}")
    return total


if __name__ == "__main__":
    manifests = sorted(
        p for p in ROOT.rglob("*")
        if p.name in {"SHA256SUMS", "CODE_SHA256SUMS", "INPUTS", "LOCK", "LOCK-decimal"}
    )
    contents = b"".join(
        p.relative_to(ROOT).as_posix().encode() + b"\0" + p.read_bytes() for p in manifests
    )
    if hashlib.sha256(contents).hexdigest() != (
        "76dcec46554cf69607b139b393c12c952bdfe5e5746ffc4789b21da4042c7848"
    ):
        raise SystemExit("Archive commitments differ from the reviewed manifest set")
    count = sum(verify(manifest) for manifest in manifests)
    print(f"{count} checks across {len(manifests)} manifests, including {TRANSFER} at {INITIAL}")
