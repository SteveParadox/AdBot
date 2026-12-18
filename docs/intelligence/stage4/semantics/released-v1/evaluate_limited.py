"""Run a committed AdBot application with no network, grader access, model credentials, or tests."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tarfile
import tempfile
import time

import controls
from compose import emit
from grade import ROOT, attach, digest, grade, open_panel, parse, project, require

PANEL_PINS = {
    "development": "28dc25638575dd7cfd337bc82137cb5dd120eda2a070e6bc8e8d1a0e73055943",
    "blind": "e9e21a5679a5ebc5a1cb3e11c257a88a3f454491621e983fc0cc466b0c52f233",
    "reserve": "84898ad8164aadbc80298134be6fdd7abcf682b85f08b42db8aa4ef19c30d286",
    "controls": "1730e4b0506c06b4706f50691c3cc10a16fbd10505731f420ea9748223ef55c1",
}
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
DOCKER_ENV = {k: v for k, v in os.environ.items() if not k.upper().startswith("ADBOT_") and
              k not in {"DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"}}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], env=DOCKER_ENV)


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
    return git(repo, "rev-parse", revision + ":backend/app").decode().strip()


def launch(args, projected):
    worker = ROOT / "worker_limited.py"
    image, model_dir = args.image, args.asset_dir.resolve()
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", image), "expected immutable Docker image ID")
    protocol_sha = sha(worker)
    if args.worker_sha256 is not None or args.panel != "development":
        require(protocol_sha == args.worker_sha256, "worker must be pinned")
    if args.panel != "development":
        require(sha(Path(__file__)) == args.evaluator_sha256, "evaluator must be pinned")
    metrics = {
        "panel": args.panel, "panel_sha256": PANEL_PINS[args.panel], "revision": args.revision,
        "evaluation_harness_sha256": sha(Path(__file__)), "worker_sha256": protocol_sha, "image": image,
        "mode": args.mode, "input_sha256": digest(projected), "limits": {
            "cpus": 1.0, "per_process_as_mib": 2048, "per_uid_nproc": 64, "tmpfs_mib": 128, "seconds": TIMEOUT,
            "enforcement": "worker_affinity_and_hard_rlimits", "max_batch_size": 64, "network": "none", "user": 1000, "root_read_only": True,
        },
        "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    name = "adbot-heldout-" + secrets.token_hex(8)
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
            emit(args.out / "failure.json", metrics)
            # Only the adapter's source locations are public diagnostics. Never emit model or environment content.
            tail = result.stderr.decode("utf-8", errors="replace")
            if re.fullmatch(r'\{"type": "[A-Za-z]+", "locations": \[(?:\["[\w.]+", [0-9]+\](?:, )?)*\]\}', tail):
                print(tail)
            raise RuntimeError("isolated worker failed; no score")
        output = parse(result.stdout)
        require(set(output) == {"metrics", "rows"}, "invalid worker response")
        observed = output["metrics"]["limits_observed"]
        require(len(observed["logical_cpu_affinity"]) == 1, "expected one logical CPU")
        require(observed["hard_rlimits"] == {"virtual_bytes": 2048 << 20, "cpu_seconds": 1190,
                                               "user_processes": 64, "core_bytes": 0}, "resource limits missing")
    return metrics, output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=PANEL_PINS)
    p.add_argument("revision")
    p.add_argument("mode", choices=("legacy", "disabled", "installed"))
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--image", default=IMAGE)
    p.add_argument("--asset-dir", type=Path, default=Path("/workspace/stage4/nli/share/adbot") / ASSET_ID)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--worker-sha256")
    p.add_argument("--evaluator-sha256")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    pin = PANEL_PINS[args.panel]
    rows, annotations = controls.load(pin) if args.panel == "controls" else open_panel(args.panel, pin)
    projected = json.dumps(project(rows), ensure_ascii=False, separators=(",", ":")).encode()
    metadata, result = launch(args, projected)
    predictions = [{k: row[k] for k in ("id", "prediction")} for row in result["rows"]]
    annotated = attach(rows, annotations, predictions)
    require(all(set(row) <= {"id", "prediction", "method", "evidence"} for row in result["rows"]), "extra output")
    facts = {row["id"]: row for row in rows}
    cited = 0
    for row in result["rows"]:
        require(re.fullmatch(r"[A-Za-z0-9_. -]{1,64}", row.get("method", "")), "invalid method identifier")
        excerpt = row.get("evidence")
        if not excerpt:
            continue
        source = facts[row["id"]]
        texts = [source["name"], source["description"], source.get("label", ""), source.get("record_type", ""), *source.get("tags", [])]
        texts.append(" ".join(v for v in (source["name"], source.get("label"), source["description"]) if v))
        if isinstance(excerpt, str) and any(excerpt in t for t in texts):
            cited += 1
        else:
            row["evidence"] = None
            row["unmatched_excerpt"] = True
    result["verbatim_evidence_count"] = cited
    emit(args.out / "answers.json", predictions)
    emit(args.out / "receipts.json", result)
    report = grade(annotated)
    if args.panel == "controls":
        mandatory = [x for x in annotated if x["stratum"] == "generic_control"]
        report["designated_negative_predictions"] = {
            key: sum(x["prediction"] == key for x in mandatory) for key in ("match", "nonmatch", "unknown")
        }
    metadata["predictions_sha256"] = sha(args.out / "answers.json")
    metadata["receipts_sha256"] = sha(args.out / "receipts.json")
    emit(args.out / "score.json", {**metadata, **report})
    print(json.dumps({"evaluated": len(rows), "panel": args.panel, "mode": args.mode,
                      "primary": report["summary"]["primary_semantic_macro_f1"],
                      "score_sha256": sha(args.out / "score.json")}, sort_keys=True))


if __name__ == "__main__":
    main()
