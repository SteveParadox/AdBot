"""Blind projection, bounded result validation and independently reproducible grading."""

from __future__ import annotations

import datetime as dt
import re
import tempfile
from pathlib import Path

from . import grade, metrics, sandbox
from .frozen import HERE, MANIFEST, Case, canonical, digest, load, manifest, parse

TELEMETRY = {
    "before_us",
    "unreviewed_us",
    "approved_us",
    "retired_us",
    "stale_rejected",
    "simulated_calls",
    "wire_bytes",
    "simulated_reported_input",
    "simulated_reported_output",
    "simulated_estimated_input",
    "simulated_estimated_output",
    "simulated_cached_tokens",
    "simulated_reasoning_tokens",
    "browser_actions",
    "action_errors",
    "document_reads",
    "recovery_actions",
    "observations",
    "resolution_checks",
    "blocked_requests",
}
GRADER = ("frozen.py", "grade.py", "metrics.py", "runner.py", "sandbox.py")


def code_digest(files):
    return digest(canonical({name: digest((HERE / name).read_bytes()) for name in files}))


def schedule(cases: list[Case], trial: int):
    """Counterbalance treatment order without sharing stable IDs with the candidate."""
    result = []
    for case in cases:
        modes = ["primary"]
        if case.task in {"review", "portfolio"}:
            modes.extend(["analyst", "parallel"])
        if case.task == "recall":
            modes.append("cold")
        result.extend((case, mode) for mode in modes)
    return sorted(result, key=lambda pair: digest(canonical([MANIFEST, trial, pair[0].id, pair[1]])))


def _require(condition):
    if not condition:
        raise ValueError("Invalid or inconsistent benchmark artifact")


def _safe_value(value, depth=0):
    _require(depth <= 10)
    if type(value) is list:
        _require(len(value) <= 500)
        for item in value:
            _safe_value(item, depth + 1)
    elif type(value) is dict:
        _require(len(value) <= 100)
        for name, item in value.items():
            _require(re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", name))
            _safe_value(item, depth + 1)
    elif type(value) is str:
        _require(len(value) <= 8192)
    else:
        _require(value is None or type(value) in (int, bool, float))


def validate(row):
    """Reject forged grade fields, errors disguised as nulls and unreasonable telemetry."""
    _require(type(row) is dict and len(canonical(row)) <= 96 << 10)
    fields = {"metrics", "elapsed_us"}
    if "error" not in row:
        fields.add("actual")
        _require("actual" in row)
        _safe_value(row["actual"])
    elif row["error"] == "unavailable":
        fields.add("error")
    else:
        fields.update({"error", "exception", "adapter_lines"})
        _require(
            row["error"] == "exception"
            and isinstance(row.get("exception"), str)
            and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,79}", row["exception"])
        )
        lines = row.get("adapter_lines")
        _require(type(lines) is list and len(lines) <= 3)
        for line in lines:
            _require(
                type(line) is list
                and len(line) == 2
                and line[0] in sandbox.WORKER
                and type(line[1]) is int
                and 0 < line[1] < 10000
            )
    _require(set(row) == fields)
    _require(type(row["elapsed_us"]) is int and 0 <= row["elapsed_us"] <= sandbox.LIMITS["seconds"] * 10**6)
    _require(type(row["metrics"]) is dict and row["metrics"].keys() <= TELEMETRY)
    for value in row["metrics"].values():
        _require(type(value) is int and 0 <= value <= 10**10)


def graded(cases, trial, response):
    _require(type(response) is dict and set(response) == {"worker", "supervisor"})
    worker, supervisor = response["worker"], response["supervisor"]
    _require(type(worker) is dict and set(worker) == {"environment", "rows"})
    _require(
        type(supervisor) is dict
        and set(supervisor) == {"peak_sampled_rss_kib", "peak_sampled_threads", "cpu_affinity", "wall_seconds"}
    )
    _require(all(type(v) in (float, int) and v > 0 for v in supervisor.values()))
    _require(0 < supervisor["cpu_affinity"] <= sandbox.LIMITS["cpus"])
    _require(supervisor["peak_sampled_rss_kib"] <= sandbox.LIMITS["memory_mib"] * 1024)
    _require(supervisor["peak_sampled_threads"] <= sandbox.LIMITS["pids"])
    env = worker["environment"]
    _require(type(env) is dict and set(env) == {"python", "chromium", "peak_parent_kib", "cpu_seconds"})
    _require(all(type(env[k]) is str and re.fullmatch(r"[0-9.]{3,25}", env[k]) for k in ("python", "chromium")))
    _require(
        type(env["peak_parent_kib"]) is int
        and env["peak_parent_kib"] > 0
        and type(env["cpu_seconds"]) in (float, int)
        and env["cpu_seconds"] >= 0
    )
    rows = []
    _require(type(worker["rows"]) is list)
    for (case, mode), row in zip(schedule(cases, trial), worker["rows"], strict=True):
        validate(row)
        rows.append(dict(id=case.id, mode=mode, passed=grade.grade(case, row), **row))
    return {"environment": env, "supervisor": supervisor, "rows": rows, "metrics": metrics.metrics(cases, rows)}


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def run(revision: str, split: str, trials: int, output: Path, sealed: Path | None, assets: Path | None):
    if not 1 <= trials <= 10:
        raise ValueError("Specify one to ten independent trials")
    cases = load(split, sealed if split == "heldout" else None)
    recorded = {"manifest": MANIFEST, "split": split, "grader": code_digest(GRADER), "started": now(), "trials": []}
    if output.exists():
        raise FileExistsError("Use a new result file")
    with tempfile.TemporaryDirectory(prefix="gym4-") as temporary:
        folder = Path(temporary).resolve()
        recorded["build"] = sandbox.stage(folder, revision, assets)
        for trial in range(1, trials + 1):
            requests = [dict(**case.submission(), mode=mode) for case, mode in schedule(cases, trial)]
            response, elapsed = sandbox.isolated(folder, requests, semantic=assets is not None)
            item = graded(cases, trial, response)
            item.update(container_seconds=elapsed)
            recorded["trials"].append(item)
            print(f"{split} trial {trial}  {item['metrics']['primary']['pass']}  {elapsed}s", flush=True)
    recorded["finished"] = now()
    return save(output, recorded)


def save(path, data):
    raw = canonical(data) + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
    return digest(raw)


def replay(path, sealed=None):
    if path.stat().st_size > 100 << 20:
        raise ValueError("Oversized result")
    raw = path.read_bytes()
    report = parse(raw)
    _require(set(report) == {"manifest", "split", "grader", "build", "trials", "started", "finished"})
    _require(report["manifest"] == MANIFEST and report["grader"] == code_digest(GRADER))
    _require(type(report["trials"]) is list and 1 <= len(report["trials"]) <= 10)
    split = report["split"]
    cases = load(split, sealed if split == "heldout" else None)
    build = report["build"]
    _require(set(build) == {"app_tree", "revision", "worker", "image", "limits", "asset", "libraries"})
    _require(build["worker"] == code_digest(sandbox.WORKER) and build["image"] == sandbox.IMAGE)
    _require(grade.exact(build["limits"], sandbox.LIMITS) and build["asset"] in (None, sandbox.MODEL))
    _require(re.fullmatch(r"[a-f0-9]{40}", build["revision"]) and re.fullmatch(r"[a-f0-9]{64}", build["libraries"]))
    tree = sandbox.git("rev-parse", f"{build['revision']}:backend/app").decode().strip()
    _require(tree == build["app_tree"])
    for trial, item in enumerate(report["trials"], 1):
        elapsed = item["container_seconds"]
        _require(type(elapsed) in (int, float) and 0 < elapsed <= sandbox.LIMITS["seconds"] + 1)
        rows = [{k: v for k, v in r.items() if k not in {"id", "mode", "passed"}} for r in item["rows"]]
        response = {"supervisor": item["supervisor"], "worker": {"environment": item["environment"], "rows": rows}}
        rebuilt = graded(cases, trial, response)
        rebuilt.update(container_seconds=elapsed)
        _require(grade.exact(rebuilt, item))
    return report, digest(raw)


def compare(left: Path, right: Path, sealed: Path | None = None):
    a, a_id = replay(left, sealed)
    b, b_id = replay(right, sealed)
    _require(a["split"] == b["split"])
    changes = sorted(key for key in a["build"] if a["build"][key] != b["build"][key])
    pairs = []
    for first, second in zip(a["trials"], b["trials"], strict=True):
        one = {r["id"]: r for r in first["rows"] if r["mode"] == "primary"}
        two = {r["id"]: r for r in second["rows"] if r["mode"] == "primary"}
        common = [i for i in one if all(data[i].get("error") != "unavailable" for data in (one, two))]
        pairs.append(
            {
                "all": metrics.paired(one, two),
                "shared_interfaces": metrics.paired({i: one[i] for i in common}, {i: two[i] for i in common}),
            }
        )
    return {
        "split": a["split"],
        "left_sha256": a_id,
        "right_sha256": b_id,
        "manifest": MANIFEST,
        "unique_tasks": manifest()["splits"][a["split"]]["count"],
        "changed_factors": changes,
        "trials": pairs,
    }
