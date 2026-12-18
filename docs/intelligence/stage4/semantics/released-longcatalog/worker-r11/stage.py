"""Reconstruct just the frozen application and resource mounts from local sources."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

BASE = Path(__file__).resolve().parent
REV = "36ca649ea54fe175e8b8c36fbed31fa9fb7c8954"
TREE = "4935ab45dd8e8b102588680962251a2d71fe8421"
ASSETS = "membership-v1-f7a8bc7dd0922b01"
EXPECTED = "461d8b4f886a15b943ed4ee1aa8c2b414d58a15acfe7085fa7d7f815845648cd"


def require(value):
    if not value:
        raise RuntimeError("revision or resource mismatch")


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage(repo, models):
    def git(*args):
        return subprocess.check_output(["git", "--no-optional-locks", "-C", str(repo), *args],
                                       env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"})
    require(git("rev-parse", "HEAD").decode().strip() == REV)
    require(git("rev-parse", REV + ":backend/app").decode().strip() == TREE)
    for line in git("ls-tree", "-rz", REV, "backend/app").split(b"\0"):
        if not line:
            continue
        fields, name = line.split(b"\t", 1)
        mode, kind, key = fields.decode().split()
        path = Path(name.decode())
        require(mode == "100644" and kind == "blob" and ".." not in path.parts and path.parts[:2] == ("backend", "app"))
        raw = git("cat-file", "blob", key)
        require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == key)
        target = BASE / "source" / path.relative_to("backend")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
        target.chmod(0o400)
    source = (BASE / "source/app/agent/offline_nli.py").read_text()
    values = {node.targets[0].id: node.value for node in ast.parse(source).body
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    files = {}
    for key in ("PRIMARY", "COUNTER", "RERANKER"):
        _, rev, model, size, digest, tsize, tdigest = map(ast.literal_eval, values[key].args)
        files[rev + "/" + model] = [size, digest]
        files[rev + "/tokenizer.json"] = [tsize, tdigest]
    require(hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == EXPECTED)
    require(models.name == ASSETS and (models / "installed").is_file())
    for name, (size, digest) in files.items():
        src, dst = models / name, BASE / "bundle" / name
        require(src.is_file() and not src.is_symlink() and src.stat().st_size == size and sha(src) == digest)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as source, dst.open("xb") as target:
            shutil.copyfileobj(source, target, 1 << 20)
        dst.chmod(0o400)
        require(dst.stat().st_size == size and sha(dst) == digest)
    require((models / "installed").read_bytes() == b"")
    (BASE / "bundle/installed").touch(mode=0o400, exist_ok=False)
    for relative in ("source", "bundle"):
        folder = BASE / relative
        for sub in folder.rglob("*"):
            if sub.is_dir():
                sub.chmod(0o500)
        folder.chmod(0o500)
    print("Verified export", TREE, len(files), sum(v[0] for v in files.values()))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    opts = parser.parse_args()
    stage(opts.repo, opts.models)
