"""Credential-free catalog classification adapter. No labels, grader, or application credentials."""
from __future__ import annotations

import importlib.metadata
import json
import math
import os
from pathlib import Path
import resource
import secrets
import sys
import time


def check(condition):
    if not condition:
        raise ValueError("Worker contract violation")


def legacy():
    from app.agent.directory import _classify
    from app.agent.routing import directory_intent
    try:
        from app.agent.routing import inventory_subject
    except ImportError:
        inventory_subject = None

    def evaluate_legacy(items):
        results = []
        for item in items:
            query = "List all " + item["subject"] if item["operation"] == "semantic" else item["objective"]
            entity = inventory_subject(query) if inventory_subject else directory_intent(query, {})
            used_fallback = not entity
            entity = entity or "semantic:" + item["subject"].casefold()
            row = {
                "name": item["name"], "description": item["description"],
                "category": item.get("label", ""), "topics": item.get("tags", []),
                "quote": " ".join(value for value in (item["name"], item.get("label"), item["description"]) if value),
            }
            if item.get("record_type"):
                row["collection_kind"] = item["record_type"]
            verdict, excerpt = _classify(entity, row)
            results.append({
                "id": item["id"], "prediction": "nonmatch" if verdict == "excluded" else verdict,
                "evidence": excerpt,
                "method": "legacy_fallback_entity" if used_fallback else "legacy_routed_entity",
            })
        return results

    return evaluate_legacy


def constrain():
    """Independent of nested Docker cgroup support. Limits apply before importing any app code."""
    allowed = os.sched_getaffinity(0)
    check(allowed)
    cpu = min(allowed)
    os.sched_setaffinity(0, {cpu})
    hard_limits = {
        "virtual_bytes": (resource.RLIMIT_AS, 2048 << 20),
        "cpu_seconds": (resource.RLIMIT_CPU, 1190),
        "user_processes": (resource.RLIMIT_NPROC, 64),
        "core_bytes": (resource.RLIMIT_CORE, 0),
    }
    for limit, value in hard_limits.values():
        resource.setrlimit(limit, (value, value))

    def summary():
        check(os.sched_getaffinity(0) == {cpu})
        check(all(resource.getrlimit(k) == (v, v) for k, v in hard_limits.values()))
        resource_usage = {}
        for line in Path("/proc/self/status").read_text().splitlines():
            key, sep, value = line.partition(":")
            if key in ("VmPeak", "VmHWM", "Threads"):
                resource_usage[key] = int(value.split()[0])
        cgroup = {}
        for name in ("cpu.max", "memory.max", "pids.max"):
            path = Path("/sys/fs/cgroup") / name
            if path.is_file():
                cgroup[name] = path.read_text().strip()
        return {
            "logical_cpu_affinity": [cpu],
            "hard_rlimits": {k: v for k, (_, v) in hard_limits.items()},
            "visible_cgroup": cgroup, "peak_virtual_kib": resource_usage.get("VmPeak"),
            "peak_resident_kib": resource_usage.get("VmHWM"), "end_threads": resource_usage.get("Threads"),
        }
    summary()
    return summary


def run():
    limits = constrain()
    begin = time.perf_counter()
    check(len(sys.argv) == 2)
    mode = sys.argv[1]
    check(mode in {"installed", "disabled", "legacy"})
    check(os.getuid() == 1000)
    check([p.name for p in Path("/sys/class/net").iterdir()] == ["lo"])
    check(set(os.environ) <= {"PATH", "HOME", "LANG", "LC_CTYPE"})
    check(set(x.name for x in Path("/engine").iterdir()) == {"app"})
    check(not Path("/workspace").exists())
    os.environ.update(
        ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_DATABASE_URL="sqlite:///:memory:",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ", ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AGENT_VISUAL_REASONING="false", ADBOT_OFFLINE_SEMANTICS="installed" if mode == "installed" else "disabled",
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false",
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
    )
    sys.path.insert(0, "/engine")
    if mode == "legacy":
        dispatch = legacy()
    else:
        from app.agent.membership import evaluate

        def dispatch(items):
            return evaluate(items, use_installed=mode == "installed")
    from app.config import settings
    check(settings().ai_provider == "disabled")
    ready = time.perf_counter()
    raw = sys.stdin.buffer.read(4_000_001)
    check(len(raw) <= 4_000_000)
    rows = json.loads(raw.decode("utf-8"))
    check(type(rows) is list and 0 < len(rows) <= 1000)
    check(all(type(row) is dict and not set(row) & {"domain", "truth", "stratum", "annotation", "catalog"}
              for row in rows))
    start = time.perf_counter()
    batches = []
    outputs = []
    for pos in range(0, len(rows), 64):
        batch = rows[pos:pos + 64]
        t0 = time.perf_counter()
        predictions = dispatch(batch)
        elapsed = time.perf_counter() - t0
        check(isinstance(predictions, (list, tuple)) and len(predictions) == len(batch))
        outputs.extend({key: p[key] for key in ("id", "prediction", "evidence", "method") if key in p}
                       for p in predictions)
        batches.append({"n": len(batch), "seconds": elapsed})
    elapsed = time.perf_counter() - start
    usage = resource.getrusage(resource.RUSAGE_SELF)
    durations = sorted(b["seconds"] for b in batches)
    center = (durations[(len(durations) - 1) // 2] + durations[len(durations) // 2]) / 2
    metrics = {
        "bootstrap_seconds": ready - begin, "batch_seconds": elapsed, "batches": batches, "batch_median_s": center,
        "batch_p95_s": durations[math.ceil(len(durations) * .95) - 1], "rows_per_second": len(rows) / elapsed,
        "user_seconds": usage.ru_utime, "system_seconds": usage.ru_stime, "peak_rss_kib": usage.ru_maxrss,
        "python": sys.version.split()[0], "libraries": {
            key: importlib.metadata.version(key) for key in ("numpy", "onnxruntime", "tokenizers", "pydantic")
        },
        "limits_observed": limits(),
        "model_provider": "disabled", "network": "loopback_only", "process_uid": os.getuid(),
    }
    payload = json.dumps({"metrics": metrics, "rows": outputs}, separators=(",", ":"), allow_nan=False)
    check(len(payload) < 4_000_000)
    sys.stdout.write(payload)


if __name__ == "__main__":
    try:
        run()
    except BaseException as exc:
        tb = exc.__traceback__
        stack = []
        while tb:
            stack.append([Path(tb.tb_frame.f_code.co_filename).name, tb.tb_lineno])
            tb = tb.tb_next
        sys.stderr.write(json.dumps({"type": type(exc).__name__, "locations": stack[-6:]}))
        sys.exit(2)
