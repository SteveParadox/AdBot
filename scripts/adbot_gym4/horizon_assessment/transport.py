"""Application checkout boundary for one supplemental workflow per container."""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile

from .. import frozen, sandbox, three_models

HERE = Path(__file__).resolve().parent
BRIDGE = {
    "application.py": HERE / "application.py",
    "simulation.py": HERE / "simulation.py",
    "worker.py": HERE / "worker.py",
    "supervisor.py": HERE / "monitor.py",
    "bounded_supervisor.py": frozen.HERE / "supervisor.py",
}
MAIN = "ff02191853056399a96a5e8b033ed2bd6a4c2821"


def require(assertion, reason):
    if not assertion:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bridge_fingerprint():
    return digest(frozen.canonical({name: digest(path.read_bytes()) for name, path in BRIDGE.items()}))


def prepare(root, revision):
    require(len(revision) == 40 and set(revision) <= set("0123456789abcdef"), "Bad revision")
    # Historical submissions do not include WordNet. Modern ones must
    # include both approved notices with exactly the registered bytes.
    listing = sandbox.git("ls-tree", "-r", "--name-only", revision, "--", "backend/app").decode().splitlines()
    notices = set(listing) & set(three_models.NOTICES)
    if notices:
        _, build = three_models.stage(root, revision, None, False)
    else:
        build = sandbox.stage(root, revision, None)
    require(build["libraries"] == three_models.BASE_LIBRARIES and build["asset"] is None, "Unexpected runtime")
    submission = root / "submission"
    for name in sandbox.WORKER:
        (submission / name).unlink()
    for name, source in BRIDGE.items():
        sandbox._copy(source, submission / name)
    files = {p.name: digest(p.read_bytes()) for p in submission.iterdir() if p.is_file()}
    build["worker"] = digest(frozen.canonical(files))
    require(build["worker"] == bridge_fingerprint(), "Unexpected mounted worker")
    return build


def validate(build):
    require(build["libraries"] == three_models.BASE_LIBRARIES, "Dependency mismatch")
    require(build["worker"] == bridge_fingerprint(), "Worker changed")
    require(build["image"] == sandbox.IMAGE and build["asset"] is None, "Unexpected environment")
    require(frozen.canonical(build["limits"]) == frozen.canonical(sandbox.LIMITS), "Different sandbox limits")
    sha = build["revision"]
    require(len(sha) == 40 and set(sha) <= set("0123456789abcdef"), "Bad revision")
    require(build["app_tree"] == sandbox.git("rev-parse", sha + ":backend/app").decode().strip(), "Tree mismatch")


def attempt(root, request):
    reply, seconds = sandbox.isolated(root, request)
    require(set(reply) == {"worker", "supervisor"}, "Unexpected output envelope")
    return {"reply": reply, "container_s": seconds}


def smoke(revision, cases):
    with tempfile.TemporaryDirectory(prefix="horizon-smoke-") as directory:
        root = Path(directory).resolve()
        build = prepare(root, revision)
        validate(build)
        diagnostics = {}
        for name, value in cases.items():
            print("starting", name, flush=True)
            try:
                diagnostics[name] = attempt(root, value)
            except (RuntimeError, TimeoutError) as exc:
                print("apparatus", name, str(exc)[:60], flush=True)
                diagnostics[name] = {"reply": {"worker": {"error": type(exc).__name__}}, "container_s": None}
            print("finished", name, flush=True)
        return {"build": build, "diagnostics": diagnostics}
