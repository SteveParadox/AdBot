"""Resource-bounded, post hoc installed-model diagnostic outside all catalog trials."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CASES = runpy.run_path(str(HERE / "scope.py"))
BASELINES = {
    "membership-v12": "ac4095aa9684005dd5764388a38915a46971d042",
    "membership-v13": "c1f1adcbf9001bd432707d7255edcaf4cc518935",
}


def inputs():
    first = CASES["DISPUTED"] + CASES["SUPPORTED"]
    for i, text in enumerate(first):
        yield {"id": f"scope_{i}", "objective": CASES["REQUEST"], "name": "Two Arches",
               "subject": "electric motor repairs", "description": (CASES["CLAIM"] + " " + text).strip()}
    for prefix, body in (
        ("unsubstantiated", "We sell thread."),
        ("supported", "Our weekly lessons teach embroidery and hand stitching to beginners."),
    ):
        item = {"objective": "Find needlework classes.", "name": "Two Arches", "subject": "needlework classes"}
        yield dict(item, id=prefix, description=body)
        for key, note in CASES["ASIDES"].items():
            yield dict(item, id=f"{prefix}_{key}_before", description=f"{note} {body}")
            yield dict(item, id=f"{prefix}_{key}_after", description=f"{body} {note}")


def invoke(backend):
    os.environ.update({
        "ADBOT_AI_PROVIDER": "disabled", "ADBOT_AI_FALLBACK_PROVIDER": "disabled",
        "ADBOT_MEMORY_EMBEDDING_PROVIDER": "disabled", "ADBOT_OFFLINE_SEMANTICS": "installed",
        "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "TOKENIZERS_PARALLELISM": "false", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
    })
    try:
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
        for field, cap in ((resource.RLIMIT_AS, 2 << 30), (resource.RLIMIT_CPU, 180), (resource.RLIMIT_CORE, 0)):
            resource.setrlimit(field, (cap, cap))
    except (OSError, ValueError) as exc:
        raise RuntimeError("cannot enforce resource limits") from exc
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership, offline_nli

    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("backend path")
    git = ["git", "--no-optional-locks", "-C", str(backend)]
    revision = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if BASELINES.get(membership.POLICY_VERSION) != revision:
        raise ValueError("revision mismatch")
    if subprocess.check_output([*git, "status", "--short", "--", "app"]):
        raise ValueError("runtime changed")
    if not offline_nli.installed() or offline_nli.REVISION != "membership-v1-f7a8bc7dd0922b01":
        raise ValueError("installation mismatch")
    items = list(inputs())
    if len(items) != 54:
        raise ValueError("case set")
    digest = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
    start, cpu = time.monotonic(), time.process_time()
    model = offline_nli.LocalInference(512, 180)
    answers = membership.evaluate(items, model=model, use_installed=True)
    elapsed, spent = time.monotonic() - start, time.process_time() - cpu
    if [r["id"] for r in answers] != [r["id"] for r in items]:
        raise ValueError("case correspondence")
    if model.usage["pairs"] + model.usage["cache_hits"] > 8 * len(items):
        raise ValueError("probe budget")
    return {
        "setting": "installed_local_diagnostic", "policy": membership.POLICY_VERSION, "revision": revision,
        "input_sha256": digest, "responses": answers, "usage": model.usage,
        "elapsed_s": elapsed, "cpu_s": spent, "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", type=Path)
    print(json.dumps(invoke(parser.parse_args().backend), separators=(",", ":"), allow_nan=False))
