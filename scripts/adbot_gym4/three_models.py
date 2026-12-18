"""Opt-in adapter for the three-model installation. Preserve the original v1 grader and receipts."""

from __future__ import annotations

import argparse
import importlib.util
import math
import re
import stat
import tempfile
from pathlib import Path

from . import audit, frozen, grade, metrics, runner, sandbox

PROFILE = "gym4.v1.three_models"
BUNDLE = "membership-v1-f7a8bc7dd0922b01"
RERANKER = "b5c6e9da73abc3711f593f705371cdbe9e0fe422"
REVISIONS = (sandbox.FIRST, sandbox.SECOND, RERANKER)
HASHES = {
    **sandbox.MODEL,
    f"{RERANKER}/model_quantized.onnx": "15ef19a6de90be7d52b627f2c784107bd806e64826450f41fb75fa4f0179ab30",
    f"{RERANKER}/tokenizer.json": "305674b4d785287feecfb5f73f24aa75e9b57c87c579cfe24fbd207987d4b4c4",
}
SIZES = {
    f"{sandbox.FIRST}/model_quantized.onnx": 398_075_859,
    f"{sandbox.FIRST}/tokenizer.json": 3_583_228,
    f"{sandbox.SECOND}/model_quint8_avx2.onnx": 87_377_068,
    f"{sandbox.SECOND}/tokenizer.json": 8_656_624,
    f"{RERANKER}/model_quantized.onnx": 87_245_802,
    f"{RERANKER}/tokenizer.json": 8_649_139,
    "installed": 0,
}
NOTICES = {
    "backend/app/agent/lexicon/LICENSE.md": (
        "180a8c1c78db52f1ca752ee365acd8c8362840c9",
        19861,
        "59c91634cdb7f0eea7fa187ad34e883dc136b101325a7da1aa47f3659466eb39",
    ),
    "backend/app/agent/lexicon/NOTICE.md": (
        "06c2622fb2366ce557ae43155e8f06f5b9d3488f",
        2097,
        "b4ab8c7e23a8fead371163c74e54dcc69c349fdfc1e558f25063e3a8c1565a80",
    ),
}
GRADER = "112fe9ddcc5d6eff575caacc07e1094051640f84f9dfd0d812fa3ef22215415a"
WORKER = "7de2a7d0cae1ce5d7c427bdc104662331423ed44b77bf1066595ca4c4ce9323c"
BASE_LIBRARIES = "66f49bf73ef8e962ff22537b2fc5b8e7912d16a9f589a4868a9660281ec90a75"
LIBRARIES = "3db572608659822084a95b0ad2942e4c8691bfb1f6575b1cafad3c0968876dbb"
LOCKS = "b41c48496ed15e5f1127c315697664f3e838867684f233cfebce9027cb3be302"


def require(ok):
    if not ok:
        raise ValueError("Three-model provenance, measurement or installation mismatch")


def identity():
    require(runner.code_digest(runner.GRADER) == GRADER and runner.code_digest(sandbox.WORKER) == WORKER)
    require(runner.code_digest(["audit.py", "semantic.lock", "runtime.lock"]) == LOCKS)
    require("membership-v1-" + frozen.digest("".join(REVISIONS).encode())[:16] == BUNDLE)
    require(set(SIZES) == {*HASHES, "installed"})
    return {
        "profile": PROFILE,
        "manifest": frozen.MANIFEST,
        "grader": GRADER,
        "bundle": BUNDLE,
        "notices": {name: sha for name, (_, _, sha) in NOTICES.items()},
        "locks": LOCKS,
        "adapter": runner.code_digest(["three_models.py", "three_models_probe.py"]),
    }


def application_git(*args, body=None):
    """Separate only the two pinned WordNet notices from the frozen Python and JSON validation."""
    raw = sandbox.git(*args, body=body)
    if args[:3] != ("ls-tree", "-lr", "-z") or args[4:] != ("--", "backend/app"):
        return raw
    files, found = [], set()
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        header, path = entry.decode().split("\t", 1)
        if path not in NOTICES:
            files.append(entry)
            continue
        blob, size, _ = NOTICES[path]
        require(path not in found and header.split() == ["100644", "blob", blob, str(size)])
        found.add(path)
    require(found == set(NOTICES))
    return b"\0".join(files) + b"\0"


def install_notices(submission):
    for name, (blob, size, digest) in NOTICES.items():
        raw = sandbox.git("cat-file", "blob", blob)
        require(len(raw) == size and frozen.digest(raw) == digest)
        path = submission / Path(name).relative_to("backend")
        with path.open("xb") as dest:
            dest.write(raw)
        path.chmod(0o444)


def transport():
    """Configure a private instance of the pinned staging module. No global edits or grader changes."""
    identity()
    spec = importlib.util.spec_from_file_location(f"{__package__}._bundle_transport", frozen.HERE / "sandbox.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.git = application_git
    module.ASSET = BUNDLE
    module.MODEL = HASHES.copy()
    return module


def inventory(root):
    """Require three exact subdirectories and regular, singly linked files, including the empty opt-in marker."""
    for subdir in ("", *REVISIONS):
        location = root / subdir
        require(stat.S_ISDIR(location.lstat().st_mode))
        expected = {Path(p).name for p in SIZES if Path(p).parent == Path(subdir)}
        if not subdir:
            expected.update(REVISIONS)
        require({p.name for p in location.iterdir()} == expected)
    for name, size in SIZES.items():
        details = (root / name).lstat()
        require(stat.S_ISREG(details.st_mode) and details.st_nlink == 1 and details.st_size == size)


def diagnostic_worker():
    names = {"supervisor.py": "supervisor.py", "worker.py": "three_models_probe.py"}
    return frozen.digest(
        frozen.canonical({dst: frozen.digest((frozen.HERE / src).read_bytes()) for dst, src in names.items()})
    )


def mode(enabled):
    return "installed" if enabled else "no_assets"


def check_build(build, diagnostic):
    require(set(build) == {"worker", "libraries", "app_tree", "revision", "asset", "image", "limits"})
    require(build["worker"] == (diagnostic_worker() if diagnostic else WORKER))
    enabled = build["asset"] is not None
    require(grade.exact(build["asset"], HASHES if enabled else None) and build["image"] == sandbox.IMAGE)
    require(grade.exact(build["limits"], sandbox.LIMITS))
    require(
        re.fullmatch("[a-f0-9]{40}", build["revision"])
        and build["libraries"] == (LIBRARIES if enabled else BASE_LIBRARIES)
    )
    listing = application_git("ls-tree", "-lr", "-z", build["revision"], "--", "backend/app")
    for filename in ("offline_nli.py", "membership.py"):
        require(f"\tbackend/app/agent/{filename}\0".encode() in listing)
    require(build["app_tree"] == sandbox.git("rev-parse", f"{build['revision']}:backend/app").decode().strip())


def stage(root, revision, prefix, diagnostic):
    module = transport()
    if prefix is not None:
        source = prefix.resolve(strict=True) / "share" / "adbot" / BUNDLE
        require(source.resolve(strict=True) == source)
        inventory(source)
    # stage() verifies each copied graph and tokenizer against HASHES, as well as the locked wheel records.
    build = module.stage(root, revision, prefix)
    if prefix is None:
        require(build["asset"] is None and not (root / "asset").exists())
    else:
        require(build["asset"] is not None)
        inventory(root / "asset")
    submission = root / "submission"
    install_notices(submission)
    if diagnostic:
        for name in sandbox.WORKER:
            if name != "supervisor.py":
                (submission / name).unlink()
        sandbox._copy(frozen.HERE / "three_models_probe.py", submission / "worker.py")
        build["worker"] = diagnostic_worker()
    names = {"supervisor.py", "worker.py"} if diagnostic else set(sandbox.WORKER)
    require({p.name for p in submission.iterdir()} == {"app", *names})
    require(
        build["worker"]
        == frozen.digest(frozen.canonical({n: frozen.digest((submission / n).read_bytes()) for n in names}))
    )
    check_build(build, diagnostic)
    return module, build


def public_input():
    """Project one development record. The diagnostic does not even load the public answer file."""
    commitment = frozen.manifest()["splits"]["development"]["inputs"]
    raw = frozen._committed(frozen.DATA / "development.inputs.jsonl", commitment)
    for line in raw.splitlines():
        row = frozen.parse(line)
        if (
            row["task"] == "membership"
            and row["input"].get("operation") == "semantic"
            and row["input"].get("description")
        ):
            return row["input"]
    raise ValueError("No published diagnostic input")


def seconds(value):
    require(type(value) in (int, float) and 0 < value <= sandbox.LIMITS["seconds"] + 1)


def check_probe(report):
    enabled = report["build"]["asset"] is not None
    expected = identity() | {
        "kind": "unscored_installation",
        "installation": mode(enabled),
        "input_sha256": frozen.digest(frozen.canonical(public_input())),
    }
    require(set(report) == {*expected, "build", "reply", "container_seconds"})
    require(all(report[k] == v for k, v in expected.items()))
    check_build(report["build"], True)
    seconds(report["container_seconds"])
    reply = report["reply"]
    require(set(reply) == {"supervisor", "worker"})
    monitor = reply["supervisor"]
    require(set(monitor) == {"wall_seconds", "cpu_affinity", "peak_sampled_rss_kib", "peak_sampled_threads"})
    require(all(type(value) in (int, float) and value > 0 for value in monitor.values()))
    require(
        monitor["cpu_affinity"] <= sandbox.LIMITS["cpus"] and monitor["peak_sampled_threads"] <= sandbox.LIMITS["pids"]
    )
    require(monitor["peak_sampled_rss_kib"] <= sandbox.LIMITS["memory_mib"] * 1024)
    seconds(monitor["wall_seconds"])
    worker = reply["worker"]
    require(set(worker) == {"bundle", "models", "scores", "direct_usage", "decision", "access"})
    require(type(worker["scores"]) is list and len(worker["scores"]) == 3)
    require(worker["bundle"] == BUNDLE and worker["models"] == list(REVISIONS))
    require(
        grade.exact(
            worker["access"],
            {
                "directory": enabled,
                "marker": enabled,
                "onnxruntime_visible": enabled,
                "tokenizers_visible": enabled,
                "attempted": 3,
                "completed": 3 if enabled else 0,
                "refused": 0 if enabled else 3,
            },
        )
    )
    if enabled:
        first, second, rank = worker["scores"]
        require(type(second) is list and len(second) == 3)
        require(all(type(v) is float and math.isfinite(v) for v in [first, *second, rank]))
        require(all(0 <= v <= 1 for v in [first, *second]) and abs(sum(second) - 1) < 1e-6)
    else:
        require(grade.exact(worker["scores"], [None, None, None]))
    usage = worker["direct_usage"]
    require(set(usage) == {"asset", "pairs", "cache_hits", "tokens", "cpu_ms", "elapsed_ms", "unavailable"})
    require(usage["asset"] == BUNDLE and all(type(v) is int and v >= 0 for k, v in usage.items() if k != "asset"))
    require(usage["unavailable"] == usage["cache_hits"] == 0)
    if enabled:
        require(usage["pairs"] == 3 and 0 < usage["tokens"] <= 480)
    else:
        require(usage["pairs"] == usage["tokens"] == 0)
    item = worker["decision"]
    require(
        set(item) == {"method", "evidence", "prediction"} and item["prediction"] in ("match", "nonmatch", "unknown")
    )
    require(
        re.fullmatch("[a-z_]{1,64}", item["method"])
        and item["method"] not in ("unavailable", "error", "failure", "timeout")
    )
    require(type(item["evidence"]) is str and item["evidence"] in public_input()["description"])
    require(item["prediction"] == "unknown" or bool(item["evidence"].strip()))


def probe(revision, prefix):
    item = public_input()
    with tempfile.TemporaryDirectory(prefix="gym4-model-check-") as name:
        root = Path(name).resolve()
        module, build = stage(root, revision, prefix, True)
        reply, elapsed = module.isolated(root, item, semantic=prefix is not None)
    data = identity() | {
        "kind": "unscored_installation",
        "installation": mode(prefix is not None),
        "build": build,
        "input_sha256": frozen.digest(frozen.canonical(item)),
        "reply": reply,
        "container_seconds": elapsed,
    }
    check_probe(data)
    return data


def trial_data(cases, number, raw, elapsed):
    seconds(elapsed)
    item = runner.graded(cases, number, raw)
    return {**item, "container_seconds": elapsed, "postflight": audit.inspect(cases, item)}


def matching_probe(report, build):
    check_probe(report)
    expected = report["build"] | {"worker": WORKER}
    require(grade.exact(expected, build))


def read(path):
    require(path.stat().st_size <= 100 << 20)
    blob = path.read_bytes()
    return frozen.parse(blob), frozen.digest(blob)


def run(revision, split, prefix, preflight, sealed, trials):
    require(type(trials) is int and 1 <= trials <= 10)
    diagnostic = probe(revision, prefix) if preflight is None else read(preflight)[0]
    check_probe(diagnostic)
    require(diagnostic["build"]["revision"] == revision and diagnostic["installation"] == mode(prefix is not None))
    cases = frozen.load(split, sealed if split == "heldout" else None)
    data = identity() | {
        "kind": "trials",
        "installation": diagnostic["installation"],
        "preflight": diagnostic,
        "split": split,
        "started": runner.now(),
        "trials": [],
    }
    with tempfile.TemporaryDirectory(prefix="gym4-models-") as name:
        root = Path(name).resolve()
        module, build = stage(root, revision, prefix, False)
        matching_probe(diagnostic, build)
        data["build"] = build
        for number in range(1, trials + 1):
            requests = [dict(**case.submission(), mode=mode) for case, mode in runner.schedule(cases, number)]
            reply, elapsed = module.isolated(root, requests, semantic=prefix is not None)
            data["trials"].append(trial_data(cases, number, reply, elapsed))
    return data | {"finished": runner.now()}


def replay(path, sealed=None):
    report, digest = read(path)
    if "profile" not in report:
        # Historical trials always go through the original verifier with its original model allowlist.
        return runner.replay(path, sealed)
    if report.get("kind") == "unscored_installation":
        check_probe(report)
        return report, digest
    expected = identity() | {"kind": "trials", "installation": mode(report["build"]["asset"] is not None)}
    require(set(report) == {*expected, "preflight", "build", "split", "trials", "started", "finished"})
    require(all(report[k] == v for k, v in expected.items()))
    check_build(report["build"], False)
    matching_probe(report["preflight"], report["build"])
    require(type(report["trials"]) is list and 1 <= len(report["trials"]) <= 10)
    split = report["split"]
    cases = frozen.load(split, sealed if split == "heldout" else None)
    for number, item in enumerate(report["trials"], 1):
        rows = [{k: v for k, v in row.items() if k not in {"passed", "id", "mode"}} for row in item["rows"]]
        raw = {"supervisor": item["supervisor"], "worker": {"environment": item["environment"], "rows": rows}}
        require(grade.exact(trial_data(cases, number, raw, item["container_seconds"]), item))
    return report, digest


def usable(data, sealed):
    if "trials" not in data:
        return True
    cases = frozen.load(data["split"], sealed if data["split"] == "heldout" else None)
    return all(audit.inspect(cases, item)["semantic_measurement_usable"] for item in data["trials"])


def compare(left, right, sealed=None):
    before, first_id = replay(left, sealed)
    after, last_id = replay(right, sealed)
    require("trials" in before and "trials" in after and before["split"] == after["split"])
    require(first_id != last_id and usable(before, sealed) and usable(after, sealed))
    changes = sorted(key for key in before["build"] if before["build"][key] != after["build"][key])
    pairs = []
    for first, last in zip(before["trials"], after["trials"], strict=True):
        a = {row["id"]: row for row in first["rows"] if row["mode"] == "primary"}
        b = {row["id"]: row for row in last["rows"] if row["mode"] == "primary"}
        shared = [k for k in a if all(d[k].get("error") != "unavailable" for d in (a, b))]
        pairs.append(
            {
                "all": metrics.paired(a, b),
                "shared_interfaces": metrics.paired({k: a[k] for k in shared}, {k: b[k] for k in shared}),
            }
        )
    return {
        "manifest": frozen.MANIFEST,
        "split": before["split"],
        "unique_tasks": frozen.manifest()["splits"][before["split"]]["count"],
        "left_sha256": first_id,
        "right_sha256": last_id,
        "changed_factors": changes,
        "profiles": [data.get("profile", "frozen_v1") for data in (before, after)],
        "installations": [
            data.get("installation", "legacy_installed" if data["build"]["asset"] else "no_assets")
            for data in (before, after)
        ],
        "trials": pairs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    diagnostic = actions.add_parser("probe", help="Run one public development input without a grade")
    measure = actions.add_parser("run", help="Run a frozen trial in a new worker")
    for sub in (diagnostic, measure):
        sub.add_argument("--revision", required=True)
        asset = sub.add_mutually_exclusive_group(required=True)
        asset.add_argument("--assets", type=Path, help="Trusted prefix containing the pinned three-model installation")
        asset.add_argument("--no-assets", action="store_true", help="Mount no models and omit the optional packages")
    measure.add_argument("--preflight", type=Path, help="Reuse a public installation check on this exact build")
    measure.add_argument("--trials", type=int, default=1)
    measure.add_argument("--split", choices=frozen.SPLITS, required=True)
    check = actions.add_parser("replay")
    check.add_argument("artifact", type=Path)
    pair = actions.add_parser("compare")
    pair.add_argument("left", type=Path)
    pair.add_argument("right", type=Path)
    for sub in (diagnostic, measure, pair):
        sub.add_argument("--out", type=Path, required=True)
    for sub in (measure, pair, check):
        sub.add_argument("--sealed", type=Path)
    args = parser.parse_args()
    if args.action != "replay" and args.out.exists():
        raise FileExistsError("Use a new output path")
    if args.action == "probe":
        report = probe(args.revision, args.assets)
    elif args.action == "run":
        report = run(args.revision, args.split, args.assets, args.preflight, args.sealed, args.trials)
    elif args.action == "compare":
        report = compare(args.left, args.right, args.sealed)
    else:
        report, digest = replay(args.artifact, args.sealed)
    if args.action != "replay":
        digest = runner.save(args.out, report)
    print("Result SHA-256", digest)
    if args.action in {"run", "replay"} and not usable(report, args.sealed):
        raise SystemExit("Incomplete semantic measurement. Preserve the receipt and withhold performance claims.")


if __name__ == "__main__":
    main()
