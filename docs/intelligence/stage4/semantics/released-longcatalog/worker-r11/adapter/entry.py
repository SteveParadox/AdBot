"""One-shot CPU worker. Receives only a JSON array of public fields on stdin."""
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import resource
import sys
import time


def require(value, note):
    if not value:
        raise RuntimeError(note)


def bootstrap():
    require(sys.flags.isolated and sys.dont_write_bytecode and sys.prefix == "/opt/runtime", "interpreter")
    require(set(os.environ) <= {"PATH", "HOME", "LANG", "LC_CTYPE"}, "environment")
    os.environ.clear()
    os.environ.update({
        "HOME": "/tmp", "LANG": "C.UTF-8", "PATH": "/opt/runtime/bin:/usr/bin:/bin",
        "ADBOT_AI_PROVIDER": "disabled", "ADBOT_AI_FALLBACK_PROVIDER": "disabled",
        "ADBOT_MEMORY_EMBEDDING_PROVIDER": "disabled", "ADBOT_OFFLINE_SEMANTICS": "installed",
        "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1", "TOKENIZERS_PARALLELISM": "false",
        "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
    })
    os.umask(0o077)
    require(os.getuid() == os.geteuid() == os.getgid() == 1000, "identity")
    require(os.getcwd() == "/tmp" and not Path("/workspace").exists() and not Path("/payload/.git").exists(), "scope")
    status = dict(s.split(":", 1) for s in Path("/proc/self/status").read_text().splitlines() if ":" in s)
    require(int(status["NoNewPrivs"]) == 1, "privileges")
    require(all(int(status[k], 16) == 0 for k in ("CapEff", "CapPrm", "CapInh", "CapAmb", "CapBnd")), "capabilities")
    interfaces = {s.partition(":")[0].strip() for s in Path("/proc/net/dev").read_text().splitlines()[2:]}
    require(interfaces == {"lo"}, "network")
    for path in ("/", "/payload", "/entry.py", "/opt/runtime/share/adbot/membership-v1-f7a8bc7dd0922b01"):
        require(os.statvfs(path).f_flag & os.ST_RDONLY, "writable mount")
    os.setpriority(os.PRIO_PROCESS, 0, 12)
    require(os.getpriority(os.PRIO_PROCESS, 0) == 12, "priority")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    require(os.sched_getaffinity(0) == {cpu}, "affinity")
    limits = {"AS": 2 << 30, "CPU": 1190, "NPROC": 64, "CORE": 0}
    for name, value in limits.items():
        key = getattr(resource, "RLIMIT_" + name)
        resource.setrlimit(key, (value, value))
        require(resource.getrlimit(key) == (value, value), "limits")
    packages = {n: importlib.metadata.version(n) for n in ("numpy", "tokenizers", "onnxruntime", "pydantic", "croniter", "pydantic-settings")}
    require(packages["numpy"] == "2.2.6" and packages["tokenizers"] == "0.22.2" and packages["onnxruntime"] == "1.22.1", "runtime versions")
    return {"uid": os.getuid(), "nice": os.getpriority(os.PRIO_PROCESS, 0), "cpu": cpu, "limits": limits, "network": sorted(interfaces), "packages": packages,
            "readonly": True, "no_new_privileges": True, "capabilities": 0, "python": sys.version.split()[0]}


def main():
    require(sys.argv[1:] in ([], ["--canary"]), "mode")
    canary = bool(sys.argv[1:])
    setup = bootstrap()
    raw = sys.stdin.buffer.read(4_000_001)
    require(0 < len(raw) <= 4_000_000, "size")
    batch = json.loads(raw)
    require(type(batch) is list and 0 < len(batch) <= 4096, "rows")
    fields = {"id", "operation", "objective", "subject", "name", "description", "label", "tags", "requested_label"}
    required = {"id", "operation", "objective", "subject", "name", "description"}
    require(all(type(x) is dict and required <= x.keys() <= fields and x["operation"] in
                {"semantic", "exact_label", "exact_tag"} for x in batch), "projection")
    require(len({x["id"] for x in batch}) == len(batch), "identity")
    # Startup validation needs a random one-use placeholder. No real service key is supplied.
    sys.path.insert(0, "/payload")
    os.environ["ADBOT_API_KEYS"] = os.urandom(32).hex()
    from app.config import settings
    cfg = settings()
    del os.environ["ADBOT_API_KEYS"]
    require(cfg.ai_provider == cfg.ai_fallback_provider == cfg.memory_embedding_provider == "disabled"
            and not cfg.ai_provider_order and cfg.offline_semantics == "installed", "provider configuration")
    from app.agent import membership, offline_nli
    from app.agent.classification import REVIEW_POLICY
    require(membership.POLICY_VERSION == "membership-v11" and REVIEW_POLICY == "paired-v22", "candidate policy")
    require(offline_nli.installed() and offline_nli.REVISION == "membership-v1-f7a8bc7dd0922b01", "model version")
    setup.update({"provider": "disabled", "fallback": "disabled", "embedding": "disabled", "policy": membership.POLICY_VERSION,
                  "review": REVIEW_POLICY, "assets": offline_nli.REVISION})
    if canary:
        # These fixed synthetic statements exist only in the smoke container.
        probes = offline_nli.LocalInference(3, 180)
        for asset in offline_nli.ASSETS:
            response = probes.score("A silver spoon rests beside a blue cup.", "There is a spoon near a cup.", asset)
            require(all(math.isfinite(v) for v in (response if type(response) is tuple else (response,))), "model canary")
        require(probes.usage["pairs"] == 3 and not probes.usage["unavailable"], "canary count")
        setup["canary_probes"] = probes.usage
    started = time.monotonic()
    output, usage = [], []
    for i in range(0, len(batch), 64):
        rows = batch[i:i+64]
        t = time.monotonic()
        engine = offline_nli.LocalInference(512, 180)
        values = membership.evaluate(rows, model=engine, use_installed=True)
        seconds = time.monotonic() - t
        require(len(values) == len(rows), "result count")
        require(sum(engine.usage[k] for k in ("pairs", "cache_hits")) <= 8 * len(rows), "pair budget")
        for r, answer in zip(rows, values, strict=True):
            require(r["id"] == answer["id"] and answer["prediction"] in {"match", "unknown", "nonmatch"}, "prediction")
            require(set(answer) == {"id", "prediction", "evidence", "method"}, "result fields")
        output.extend(values)
        usage.append({"rows": len(rows), "seconds": seconds, **engine.usage})
    result = {"input_sha256": hashlib.sha256(raw).hexdigest(), "environment": setup, "results": output, "batches": usage,
              "seconds": time.monotonic() - started, "process_cpu_seconds": time.process_time(),
              "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
