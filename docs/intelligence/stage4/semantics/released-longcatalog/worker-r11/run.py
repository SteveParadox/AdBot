"""Host-side provenance, isolated worker invocation and offline adjudication."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
MANIFEST = "c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205"
PROJECTION = "450750c031237d297d291d19478d8991b58ae36ec1882e55df46d117a696cce1"
IMAGE = "sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482"
STAGE = runpy.run_path(str(BASE / "stage.py"))
REV, TREE, BUNDLE = (STAGE[k] for k in ("REV", "TREE", "ASSETS"))
DOCKER = ["/usr/local/bin/docker", "--host=unix:///var/run/docker.sock"]
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent", "LANG": "C.UTF-8"}
SCOPE = ["run", "-i", "--rm", "--pull=never", "--network=none", "--read-only", "--user=1000:1000",
         "--ipc=none", "--cap-drop=ALL", "--security-opt=no-new-privileges",
         "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",
         "--ulimit", "cpu=1190:1190", "--ulimit", "nproc=64:64", "--ulimit", "core=0:0", "--workdir=/tmp"]
MOUNTS = {"adapter/entry.py": "/entry.py", "source": "/payload", "bundle": "/opt/runtime/share/adbot/" + BUNDLE}
LOCK = BASE / "worker.lock.json"


def ensure(ok, why):
    if not ok:
        raise RuntimeError(why)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(x):
    return (json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def write(path, raw):
    with path.open("xb") as dest:
        dest.write(raw)
    path.chmod(0o400)


def commitment():
    manifest = (ROOT / "development.manifest.json").read_bytes()
    ensure(sha(manifest) == MANIFEST, "manifest pin")
    for k, h in json.loads(manifest).items():
        ensure(STAGE["sha"](ROOT / k) == h, "panel file")
    pin = subprocess.check_output(DOCKER + ["image", "inspect", "--format", "{{.Id}}", IMAGE],
                                  env=ENV, timeout=30).decode().strip()
    ensure(pin == IMAGE, "local image identity")
    paths = [BASE / p for p in ("run.py", "stage.py", "canary.json", "adapter/entry.py", "METHODS.md")]
    for sub in ("source", "bundle"):
        folder = BASE / sub
        ensure(not folder.is_symlink() and folder.is_dir(), "bad mount")
        for p in folder.rglob("*"):
            ensure(not p.is_symlink() and (p.is_dir() or p.is_file()), "non-regular export")
            if p.is_file():
                paths.append(p)
    hashes = {p.relative_to(BASE).as_posix(): [p.stat().st_size, STAGE["sha"](p)] for p in paths}
    ensure(sum(k.startswith("source/app/") for k in hashes) == 130, "app export")
    ensure(sum(k.startswith("bundle/") for k in hashes) == 7, "bundle export")
    assets = {k[7:]: v for k, v in hashes.items() if k.startswith("bundle/") and k != "bundle/installed"}
    ensure(sha(json.dumps(assets, sort_keys=True, separators=(",", ":")).encode()) == STAGE["EXPECTED"], "model hashes")
    return encode({"manifest_sha256": MANIFEST, "projection_sha256": PROJECTION, "revision": REV, "app_tree": TREE,
                   "image": IMAGE, "bundle": BUNDLE, "local_provider": "installed", "generators": "disabled",
                   "policies": ["membership-v11", "paired-v22"], "batch": 64, "pairs_per_item": 8,
                   "batch_budget": [512, 180], "wall_limit_seconds": 1200, "nice": 12, "max_active_containers": 1, "docker_flags": SCOPE,
                   "readonly_mounts": MOUNTS, "sha256_and_sizes": hashes})


def verify(pin):
    lock = LOCK.read_bytes()
    ensure(sha(lock) == pin and commitment() == lock, "worker pin")


def invoke(payload, folder, canary):
    name = "independent-local-" + os.urandom(12).hex()
    cmd = DOCKER + SCOPE + ["--name", name]
    for src, dest in MOUNTS.items():
        cmd += ["--mount", "type=bind,src=" + str(BASE / src) + ",dst=" + dest + ",readonly"]
    cmd += [IMAGE, "/entry.py"]
    if canary:
        cmd.append("--canary")
    before = time.monotonic()
    try:
        result = subprocess.run(cmd, input=payload, capture_output=True, env=ENV, timeout=1200)
        elapsed = time.monotonic() - before
        write(folder / "stdout.json", result.stdout)
        write(folder / "stderr.log", result.stderr)
        write(folder / "runtime.json", encode({"wall_seconds": elapsed, "exit_code": result.returncode}))
        ensure(result.returncode == 0, "worker failed")
        return result.stdout
    except subprocess.TimeoutExpired as error:
        write(folder / "stdout.partial", error.stdout or b"")
        write(folder / "stderr.partial", error.stderr or b"")
        # Clean up only this runner's own uniquely named temporary worker.
        subprocess.run(DOCKER + ["kill", name], env=ENV, capture_output=True, timeout=30)
        raise RuntimeError("worker timeout") from None


def run(pin, canary):
    verify(pin)
    if canary:
        payload = (BASE / "canary.json").read_bytes()
        folder = BASE / "receipts" / ("synthetic-" + str(time.time_ns()))
    else:
        # Only the host reads references. The name of this directory and its
        # complete contents remain outside all guest mounts.
        grade = runpy.run_path(str(ROOT / "grade.py"))
        cases, annotations = grade["load_panel"](MANIFEST)
        payload = grade["encode"](grade["project"](cases))
        ensure(sha(payload) == PROJECTION, "projection")
        folder = BASE / "receipts" / "trial-001"
    folder.mkdir(mode=0o700, exist_ok=False)
    origin = {"worker_sha256": pin, "input_sha256": sha(payload), "synthetic_only": canary,
              "revision": REV, "started_unix_ns": time.time_ns()}
    write(folder / "start.json", encode(origin))
    ok = False
    try:
        raw = invoke(payload, folder, canary)
        verify(pin)
        report = json.loads(raw) if canary else grade["decode"](raw)
        ensure(report["input_sha256"] == sha(payload), "guest input pin")
        env = report["environment"]
        ensure(env["nice"] == 12, "worker priority")
        ensure(env["assets"] == BUNDLE and env["provider"] == env["fallback"] == "disabled", "runtime mode")
        ensure(("canary_probes" in env) == canary, "unexpected warmup")
        public = json.loads(payload)
        results = report["results"]
        ensure([r["id"] for r in public] == [r["id"] for r in results], "prediction ordering")
        ensure(all(set(r) == {"id", "prediction", "method", "evidence"} for r in results), "prediction schema")
        ensure([b["rows"] for b in report["batches"]] == [len(public[i:i+64]) for i in range(0, len(public), 64)],
               "batch shape")
        if canary:
            ensure(not sum(b["unavailable"] for b in report["batches"]), "unavailable canary")
            ensure(env["canary_probes"]["pairs"] == 3, "missing models")
            ensure([r["prediction"] for r in results[-2:]] == ["match", "nonmatch"], "literal canary")
            print("Synthetic interfaces and all model preflights succeeded.")
        else:
            verdicts = [{k: row[k] for k in ("id", "prediction")} for row in results]
            write(folder / "predictions.json", encode(verdicts))
            grade["main"](["score", "development", MANIFEST, "--out", str(folder / "report.json"),
                           "--predictions", str(folder / "predictions.json"), "--candidate", REV, "--config-sha256", pin])
            (folder / "report.json").chmod(0o400)
        ok = True
    finally:
        write(folder / "finish.json", encode({"finished_unix_ns": time.time_ns(), "accepted": ok,
              "files": {f.name: STAGE["sha"](f) for f in folder.iterdir() if f.is_file()}}))


def main():
    os.umask(0o077)
    os.setpriority(os.PRIO_PROCESS, 0, 12)
    ensure(os.getpriority(os.PRIO_PROCESS, 0) == 12, "host priority")
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["freeze", "verify", "canary", "trial"])
    parser.add_argument("pin", nargs="?")
    opts = parser.parse_args()
    if opts.command == "freeze":
        output = commitment()
        write(LOCK, output)
        print(sha(output))
    elif opts.command == "verify":
        verify(opts.pin)
        print("Pins verified.")
    else:
        fd = os.open(BASE / "receipts", os.O_DIRECTORY | os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(opts.pin, opts.command == "canary")
        finally:
            os.close(fd)


if __name__ == "__main__":
    main()
