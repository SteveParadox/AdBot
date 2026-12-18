"""Materialize a pinned Python runtime plus a committed app tree, never the grader or checkout."""

from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import os
import re
import selectors
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path, PurePosixPath

from .frozen import HERE, canonical, digest, parse

ROOT = HERE.parents[1]
IMAGE = "mcr.microsoft.com/playwright/python@sha256:a7f6cf3ae520c9d670ad956572c13747ed5abdbba5123a01526f873ed1662528"
DOCKER = ("docker", "--host=unix:///var/run/docker.sock")
ASSET = "membership-v1-596d35055680d64f"
FIRST = "a51e07b524299e309dd2b88d48b0cfa2bd9ec598"
SECOND = "a150876415327c80daeff35ca6f68f5ed8cf5c24"
MODEL = {
    f"{FIRST}/model_quantized.onnx": "4fcd879d3433e2fff506ac86221b4656f6a960653752ee87d087efd3a64cc128",
    f"{SECOND}/tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
    f"{SECOND}/model_quint8_avx2.onnx": "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
    f"{FIRST}/tokenizer.json": "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30",
}
WORKER = ("supervisor.py", "worker.py", "components.py", "workflows.py", "browser.py")
LIMITS = {"cpus": 2, "memory_mib": 2304, "pids": 192, "tmp_mib": 256, "seconds": 600, "reply_bytes": 8 << 20}


def git(*args, body=None):
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", ROOT, *args],
        input=body,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=60,
    ).stdout


def checkout(app: Path, sha: str):
    """Only regular files from a full immutable commit. No Git archive attributes or symlinks."""
    if not re.fullmatch("[a-f0-9]{40}", sha) or git("cat-file", "-t", sha) != b"commit\n":
        raise ValueError("Supply the full commit SHA")
    entries, total = [], 0
    for line in git("ls-tree", "-lr", "-z", sha, "--", "backend/app").split(b"\0"):
        if not line:
            continue
        meta, raw = line.decode().split("\t", 1)
        mode, kind, blob, size = meta.split()
        path = PurePosixPath(raw).relative_to("backend")
        if (
            mode != "100644"
            or kind != "blob"
            or ".." in path.parts
            or path.parts[0] != "app"
            or not re.fullmatch(r"app/[a-zA-Z0-9_/.-]+\.(py|json)", str(path))
        ):
            raise ValueError("Unsupported candidate file type")
        total += int(size)
        entries.append((path, blob, int(size)))
    if not entries or len(entries) > 5000 or total > 64 << 20:
        raise ValueError("Invalid app bundle size")
    content = git("cat-file", "--batch", body="".join(f"{b}\n" for _, b, _ in entries).encode())
    pos = 0
    for path, blob, size in entries:
        header = f"{blob} blob {size}\n".encode()
        if not content.startswith(header, pos):
            raise ValueError("Git content framing error")
        pos += len(header)
        target = app / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content[pos : pos + size])
        target.chmod(0o444)
        pos += size + 1
    if pos != len(content):
        raise ValueError("Unexpected candidate bytes")
    return git("rev-parse", f"{sha}:backend/app").decode().strip()


def _copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink() or not src.is_file() or dst.exists():
        raise ValueError("Invalid runtime entry")
    shutil.copyfile(src, dst)
    dst.chmod(0o555 if os.access(src, os.X_OK) else 0o444)
    with dst.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def runtime(libs: Path, prefix: Path | None):
    """Copy only listed distributions from a trusted Linux CPython 3.12 installation."""
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Staging needs a Linux CPython 3.12 venv compatible with the pinned image")
    locked = [(HERE / "runtime.lock", Path(sys.prefix))]
    if prefix:
        locked.append((HERE / "semantic.lock", prefix))
    records = []
    for manifest, root in locked:
        site = (root / "lib/python3.12/site-packages").resolve(strict=True)
        available = {d.name: d for d in importlib.metadata.distributions(path=[str(site)])}
        for requirement in manifest.read_text().splitlines():
            name, version = requirement.split("==")
            dist = available.get(name)
            if not dist or dist.version != version or not dist.files:
                raise ValueError(f"Install the pinned distribution {requirement}")
            for path in dist.files:
                if (
                    ".." in path.parts
                    or path.is_absolute()
                    or path.suffix in {".pth", ".pyc", ".env"}
                    or path.name in {"direct_url.json", "RECORD", "INSTALLER", "REQUESTED"}
                ):
                    continue
                if not path.hash or path.hash.mode != "sha256":
                    raise ValueError("Missing wheel file hash")
                src = Path(dist.locate_file(path))
                if not src.resolve().is_relative_to(site):
                    raise ValueError("Invalid wheel file path")
                got = _copy(src, libs / path)
                if base64.urlsafe_b64encode(got).decode().rstrip("=") != path.hash.value:
                    raise ValueError(f"Wheel record mismatch in {name}")
                records.append([str(path), got.hex()])
    if prefix:
        for path, expected in MODEL.items():
            src = prefix / "share/adbot" / ASSET / path
            if _copy(src, libs.parent / "asset" / path).hex() != expected:
                raise ValueError("Offline model verification failed")
        (libs.parent / "asset/installed").touch(mode=0o444)
    return digest(canonical(sorted(records)))


def command(folder: Path, name: str, semantic: bool):
    args = [
        *DOCKER,
        "--config",
        str(folder / "empty"),
        "run",
        "--name",
        name,
        "--interactive",
        "--rm",
        "--pull=never",
        "--read-only",
        "--network=none",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--log-driver=none",
        f"--pids-limit={LIMITS['pids']}",
        f"--cpus={LIMITS['cpus']}",
        f"--memory={LIMITS['memory_mib']}m",
        f"--memory-swap={LIMITS['memory_mib']}m",
        "--tmpfs",
        f"/tmp:rw,nosuid,nodev,noexec,size={LIMITS['tmp_mib']}m,mode=1777",
    ]
    mounts = {"libs": "/libs", "submission": "/submission"}
    if semantic:
        mounts["asset"] = f"/usr/share/adbot/{ASSET}"
    for source, destination in mounts.items():
        args.extend(["--mount", f"type=bind,source={folder / source},target={destination},readonly"])
    return [
        *args,
        IMAGE,
        "/usr/bin/env",
        "-i",
        "PATH=/usr/local/bin:/usr/bin:/bin",
        "HOME=/tmp",
        "PLAYWRIGHT_BROWSERS_PATH=/ms-playwright",
        "OMP_NUM_THREADS=1",
        "OPENBLAS_NUM_THREADS=1",
        "TOKENIZERS_PARALLELISM=false",
        "HF_HUB_OFFLINE=1",
        "LANG=C.UTF-8",
        "python3",
        "-I",
        "-B",
        "/submission/supervisor.py",
        canonical(LIMITS).decode(),
    ]


def stage(folder: Path, revision: str, semantic: Path | None):
    if "," in str(folder):
        raise ValueError("Invalid staging path")
    (folder / "empty").mkdir()
    app = folder / "submission"
    tree = checkout(app, revision)
    sources = {name: _copy(HERE / name, app / name).hex() for name in WORKER}
    libs = runtime(folder / "libs", semantic)
    # Docker resolves each bind mount as the current user. The temporary parent
    # remains private, while the non-root container user can traverse each mount.
    for root in ["submission", "libs", *(["asset"] if semantic else [])]:
        for directory, _, _ in os.walk(folder / root):
            Path(directory).chmod(0o755)
    return {
        "revision": revision,
        "app_tree": tree,
        "image": IMAGE,
        "worker": digest(canonical(sources)),
        "libraries": libs,
        "asset": MODEL if semantic else None,
        "limits": LIMITS,
    }


def isolated(folder, requests, *, semantic=False):
    """One isolated process per trial/split. A bounded pipe prevents output floods."""
    name = "gym4-" + uuid.uuid4().hex
    env = {"PATH": os.defpath + ":/usr/local/bin", "HOME": str(folder / "empty")}
    data = canonical(requests)
    if len(data) > 4 << 20:
        raise ValueError("Input too large")
    start = time.monotonic()
    deadline = start + LIMITS["seconds"]
    # Only the submission projection is sent through stdin. The private corpus,
    # original paths, CLI arguments and parent process environment stay on host.
    stream = folder / "requests"
    stream.write_bytes(data)
    with stream.open("rb") as stdin, selectors.DefaultSelector() as selector:
        child = subprocess.Popen(
            command(folder, name, semantic), stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env
        )
        try:
            selector.register(child.stdout, selectors.EVENT_READ)
            response = bytearray()
            while True:
                seconds = deadline - time.monotonic()
                if seconds <= 0 or not selector.select(seconds):
                    raise TimeoutError("Worker expired")
                part = os.read(child.stdout.fileno(), 65536)
                if not part:
                    break
                response.extend(part)
                if len(response) > LIMITS["reply_bytes"]:
                    raise ValueError("Untrusted worker exceeded output limit")
            status = child.wait(timeout=max(0.01, deadline - time.monotonic()))
            if status:
                raise RuntimeError(f"Worker failed with status {status}")
        except BaseException:
            child.kill()
            child.wait()
            subprocess.run(
                [*DOCKER, "--config", str(folder / "empty"), "rm", "-f", name],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
            )
            raise
        finally:
            child.stdout.close()
    return parse(bytes(response)), round(time.monotonic() - start, 4)
