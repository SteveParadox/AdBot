"""Private nonacceptance evaluation. Use only after independent explicit release of a frozen candidate."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import secrets
import subprocess
import tarfile
import tempfile
import time

from grade import ROOT, attach, digest, grade, parse, require
from verify import validate, check_bytes, contract_tests, encoded, no_terms

ASSET_ID = "membership-v1-596d35055680d64f"
ASSETS = {
    "a150876415327c80daeff35ca6f68f5ed8cf5c24/model_quint8_avx2.onnx": "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
    "a150876415327c80daeff35ca6f68f5ed8cf5c24/tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
    "a51e07b524299e309dd2b88d48b0cfa2bd9ec598/model_quantized.onnx": "4fcd879d3433e2fff506ac86221b4656f6a960653752ee87d087efd3a64cc128",
    "a51e07b524299e309dd2b88d48b0cfa2bd9ec598/tokenizer.json": "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30",
    "installed": hashlib.sha256(b"").hexdigest(),
}
IMAGE = "sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482"
SOCKET = "unix:///var/run/docker.sock"
DOCKER = ["docker", "--host=" + SOCKET]
TIMEOUT = 1200

DOCKER_ENV = {
    "LANG": "C.UTF-8", "PATH": os.environ["PATH"], "HOME": "/nonexistent",
    "DOCKER_CONFIG": "/nonexistent", "GIT_TERMINAL_PROMPT": "0",
    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"
}


def save(path, data):
    with path.open("xb") as f:
        f.write(data if isinstance(data, bytes) else encoded(data))


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, "-c", "protocol.allow=never", *args],
                                   stderr=subprocess.DEVNULL, env=DOCKER_ENV)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def export(repo, revision, dest):
    require(re.fullmatch(r"[a-f0-9]{40}", revision), "expected full git revision")
    require(git(repo, "rev-parse", revision + "^{commit}").decode().strip() == revision, "invalid commit")
    raw = git(repo, "archive", "--format=tar", revision, "backend/app")
    require(len(raw) < 64 * 1024**2, "application export exceeds limit")
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for member in archive.getmembers():
            require(member.name == "backend" or member.name == "backend/app" or member.name.startswith("backend/app/"),
                    "unexpected export path")
            require(member.isfile() or member.isdir(), "no links in export")
            require(not Path(member.name).name.startswith(".env"), "dotenv prohibited")
        archive.extractall(dest, filter="data")
    root = Path(dest) / "backend" / "app"
    root.chmod(0o755)
    for item in root.rglob("*"):
        item.chmod(0o755 if item.is_dir() else 0o644)
    return git(repo, "rev-parse", revision + ":backend/app").decode().strip()


def launch(args, projected):
    worker = ROOT / "worker_limited.py"
    image, model_dir = args.image, args.asset_dir.resolve()
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", image), "expected immutable Docker image ID")
    protocol_sha = sha(worker)
    metrics = {
        "panel": "newdev-v1", "panel_sha256": args.panel_sha256, "revision": args.revision,
        "evaluation_harness_sha256": sha(Path(__file__)), "worker_sha256": protocol_sha, "image": image,
        "mode": args.mode, "input_sha256": digest(projected), "limits": {
            "cpus": 1.0, "per_process_as_mib": 2048, "per_uid_nproc": 64, "tmpfs_mib": 128, "seconds": TIMEOUT,
            "enforcement": "worker_affinity_and_hard_rlimits", "max_batch_size": 64, "network": "none", "user": 1000, "root_read_only": True,
        },
        "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    name = "adbot-private-dev-" + secrets.token_hex(8)
    with tempfile.TemporaryDirectory(prefix="isolated-", dir=ROOT) as td:
        app = Path(td) / "backend" / "app"
        metrics["app_tree"] = export(args.repo, args.revision, td)
        params = [
            *DOCKER, "run", "--rm", "--name", name, "--pull=never", "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=1000:1000",
            "--pids-limit=64", "--memory=2048m", "--memory-swap=2048m", "--cpus=1", "--ipc=none",
            "--tmpfs=/tmp:rw,nodev,nosuid,noexec,size=128m,mode=1777",
            "--mount", f"type=bind,src={app},dst=/engine/app,readonly",
            "--mount", f"type=bind,src={worker},dst=/adapter.py,readonly",
        ]
        if args.mode == "installed":
            require(model_dir.is_dir() and model_dir.name == ASSET_ID, "wrong asset directory")
            expected_dirs = {str(Path(p).parent) for p in ASSETS if "/" in p}
            contents = {str(p.relative_to(model_dir)): p for p in model_dir.rglob("*")}
            require(set(contents) == expected_dirs | set(ASSETS), "unexpected asset paths")
            require(all(not p.is_symlink() and (p.is_dir() if name in expected_dirs else p.is_file())
                        for name, p in contents.items()), "unexpected asset types")
            for path, value in ASSETS.items():
                require(not (model_dir / path).is_symlink() and sha(model_dir / path) == value, "wrong asset hash")
            metrics["asset"] = {"version": ASSET_ID, "hashes": ASSETS,
                                "bytes": sum((model_dir / path).stat().st_size for path in ASSETS)}
            params += ["--mount", f"type=bind,src={model_dir},dst=/opt/runtime/share/adbot/{ASSET_ID},readonly"]
        params += ["-i", image, "/adapter.py", args.mode]
        save(args.out / "environment.json", metrics)
        t0 = time.perf_counter()
        try:
            result = subprocess.run(params, input=projected, capture_output=True, timeout=TIMEOUT, env=DOCKER_ENV)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            subprocess.run([*DOCKER, "stop", "--time=4", name], capture_output=True, timeout=20, env=DOCKER_ENV)
            raise
        metrics["elapsed_with_container_s"] = time.perf_counter() - t0
        metrics["exit_code"] = result.returncode
        metrics["stdout_sha256"] = digest(result.stdout)
        metrics["stderr_bytes"] = len(result.stderr)
        require(sha(worker) == protocol_sha, "worker changed during run")
        if result.returncode:
            save(args.out / "failure.json", metrics)
            # Only the adapter's source locations are public diagnostics. Never emit model or environment content.
            tail = result.stderr.decode("utf-8", errors="replace")
            if re.fullmatch(r'\{"type": "[A-Za-z]+", "locations": \[(?:\["[\w.]+", [0-9]+\](?:, )?)*\]\}', tail):
                print(tail)
            raise RuntimeError("isolated worker failed; no score")
        save(args.out / "transport.json", metrics)
        output = parse(result.stdout)
        require(set(output) == {"metrics", "rows"}, "invalid worker response")
        require(output["metrics"]["network"] == "loopback_only" and
                output["metrics"]["model_provider"] == "disabled" and
                output["metrics"]["process_uid"] == 1000, "isolation checks missing")
        observed = output["metrics"]["limits_observed"]
        require(len(observed["logical_cpu_affinity"]) == 1, "expected one logical CPU")
        require(observed["hard_rlimits"] == {"virtual_bytes": 2048 << 20, "cpu_seconds": 1190,
                                               "user_processes": 64, "core_bytes": 0}, "resource limits missing")
        save(args.out / "worker-output.json", result.stdout)
    return metrics, output


def score(args, cases, annotations, metadata, result):
    output = result["rows"]
    require(type(output) is list and all(type(x) is dict and set(x) in (
        {"id", "prediction", "method"}, {"id", "prediction", "method", "evidence"}
    ) for x in output), "invalid adapter keys")
    verdicts = [{k: item[k] for k in ("id", "prediction")} for item in output]
    joined = attach(cases, annotations, verdicts)
    by_id = {c["id"]: c for c in cases}
    cited = 0
    for item in output:
        require(re.fullmatch(r"[A-Za-z0-9_. -]{1,64}", item["method"]), "invalid method")
        c = by_id[item["id"]]
        texts = [c["name"], c["description"], c.get("label", ""), c.get("record_type", ""), *c.get("tags", [])]
        texts.append(" ".join(x for x in [c["name"], c.get("label"), c["description"]] if x))
        excerpt = item.get("evidence")
        if excerpt and isinstance(excerpt, str) and any(excerpt in t for t in texts):
            cited += 1
    save(args.out / "answers.json", verdicts)
    report = grade(joined)
    zeros = [r for r in joined if r["stratum"] == "paraphrase" and no_terms(r)]
    metadata.update({
        "freeze_sha256": args.freeze, "evaluation": "intermediate development validation only",
        "eligible_for_unseen_gate": False, "predictions_sha256": sha(args.out / "answers.json"),
        "verbatim_evidence_count": cited, "no_shared_content_token_paraphrases": len(zeros),
        "no_shared_content_token_paraphrases_correct": sum(r["prediction"] == "match" for r in zeros),
    })
    check_bytes(args.freeze)
    save(args.out / "score.json", {**metadata, **report})
    return {"status": "graded", "score_sha256": sha(args.out / "score.json"),
            "errors": len(report["errors"]), "primary": report["summary"]["primary_semantic_macro_f1"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("freeze", help="Independent SHA-256 of SHA256SUMS")
    parser.add_argument("revision", help="Full Git commit ID")
    parser.add_argument("attempt", help="Unique attempt ID")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--asset-dir", type=Path, default=Path("/workspace/stage4/nli/share/adbot") / ASSET_ID)
    parser.add_argument("--image", default=IMAGE, help="Pinned local runner image ID")
    args = parser.parse_args()
    os.umask(0o077)
    require(re.fullmatch(r"[a-f0-9]{40}", args.revision), "commit must be pinned")
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,48}", args.attempt), "invalid attempt ID")
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", args.image), "image must be pinned")
    args.mode = "installed"
    contract_tests()
    cases, annotations, args.panel_sha256, details = validate(args.freeze)
    require(not (ROOT / "attempts").is_symlink(), "unexpected attempt path")
    args.out = ROOT / "attempts" / args.attempt
    args.out.mkdir(parents=True, exist_ok=False, mode=0o700)
    started = time.perf_counter()
    save(args.out / "request.json", {**details, "attempt": args.attempt, "revision": args.revision,
         "mode": args.mode, "image": args.image, "asset_id": ASSET_ID, "asset_hashes": ASSETS,
         "eligible_for_unseen_gate": False, "utc": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    try:
        projected = (ROOT / "projection.json").read_bytes()
        require(digest(projected) == details["projection_sha256"], "projection changed")
        meta, result = launch(args, projected)
        status = score(args, cases, annotations, meta, result)
    except BaseException as exc:
        status = {"status": "failed", "type": type(exc).__name__}
        raise
    finally:
        save(args.out / "conclusion.json", {**status, "total_elapsed_seconds": time.perf_counter()-started})
    print(json.dumps(status, sort_keys=True))


if __name__ == "__main__":
    main()
