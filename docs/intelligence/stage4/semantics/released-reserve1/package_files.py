"""Validate the retired panel and reconstruct the exact historical scripts in a temporary directory."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
LOCK = "9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0"
PANEL = "84898ad8164aadbc80298134be6fdd7abcf682b85f08b42db8aa4ef19c30d286"
BATCH = "0c0b50cf0ef987c639273d2a3426a618c570b1e9b0810f6df8a2e876f3dc76ae"
AUX = ("first_audit.py", "first_summary.py", "crosscheck.py", "report_comparison.py",
       "verify_artifacts.py", "published_tests.py")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(name):
    path = PurePosixPath(name)
    check(not path.is_absolute() and path.parts and path.as_posix() == name, "noncanonical path")
    current = ROOT
    for part in path.parts:
        check(part not in {".", ".."} and re.fullmatch(r"[\w.\-]+", part), "invalid component")
        current = current / part
        check(not current.is_symlink(), "symbolic links are excluded")
    check(current.is_file() and current.resolve().is_relative_to(ROOT), "file outside package")
    return current.read_bytes()


def manifest(data):
    result = {}
    for line in data.decode().splitlines():
        digest, name = line.split("  ", 1)
        check(re.fullmatch("[a-f0-9]{64}", digest) and name not in result, "malformed checksum list")
        result[name] = digest
    return result


def verify_files(pin=None):
    raw = read("SHA256SUMS")
    if pin:
        check(sha(raw) == pin, "published checksum list differs")
    entries = manifest(raw)
    for name, digest in entries.items():
        check(sha(read(name)) == digest, "changed release file")
    check(sha(read("runner.sha256")) == LOCK, "frozen runner manifest changed")
    check(sha(read("reserve.manifest.json")) == PANEL, "frozen panel manifest changed")
    for path in ROOT.rglob("*"):
        check(not path.is_symlink(), "link in release")
        if path.is_file() and "__pycache__" not in path.parts:
            name = str(path.relative_to(ROOT))
            check(name in entries or name == "SHA256SUMS", "unexpected package file")
    return entries


@contextmanager
def workspace():
    """Restore historical names without invoking the archived shell command."""
    with TemporaryDirectory(prefix="catalog-retired-") as tmp:
        base = Path(tmp)

        def restore(name, source=None, digest=None):
            raw = read(source or name)
            if digest is not None:
                check(sha(raw) == digest, "snapshot hash mismatch")
            dest = base / name
            check(dest.resolve().is_relative_to(base), "invalid output path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(raw)

        restore("runner.sha256", digest=LOCK)
        for name, digest in manifest(read("runner.sha256")).items():
            direct = name in ("PROTOCOL.md", "compose.py", "grade.py") or name.startswith("image/")
            restore(name, name if direct else f"history/{name}.txt", digest)
        restore("reserve.manifest.json", digest=PANEL)
        for name in ("reserve.txt", "reserve.json", "reserve.annotations.json"):
            restore(name)
        for name in AUX:
            restore(name, "audit/" + name)
        restore("test_first_audit.py", "history/test_first_audit.py.txt")
        restore("run_first_e0d4ba46.sh", "history/run_first_e0d4ba46.sh.txt", BATCH)
        yield base
