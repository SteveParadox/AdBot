"""One sealed submission arm. Crash-safe append-only receipts, then host-only replay."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import tempfile

from .. import frozen, runner
from . import grading, protocol, report, transport
from .transport import digest, require


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def save(path, value):
    """Publish only complete files. Never replace a prior result or started marker."""
    payload = frozen.canonical(value) + b"\n"
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)
    return digest(payload)


def read(path, limit=10 << 20):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, "Invalid receipt")
    blob = path.read_bytes()
    data = frozen.parse(blob)
    require(frozen.canonical(data) + b"\n" == blob, "Noncanonical receipt")
    return data, digest(blob)


@contextmanager
def exclusive(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def binding(build, cases):
    return {
        "profile": protocol.PROFILE,
        "code": protocol.check_lock(),
        "build": build,
        "order": [c.id for c in cases],
        "payloads": [digest(frozen.canonical(c.request())) for c in cases],
    }


def retained(folder, index, manifest):
    marked, receipt = (folder / f"{index:02d}.{part}.json" for part in ("start", "receipt"))
    if receipt.exists():
        validate_record(marked, receipt, manifest, index)
        return True
    if marked.exists():
        # A host interruption is a counted miss. Never try a sealed case twice.
        start, fingerprint = read(marked)
        require(start["index"] == index and start["manifest"] == manifest, "Interrupted attempt mismatch")
        save(receipt, {"start": fingerprint, "finished": timestamp(), "raw": {"apparatus": "interrupted"}})
        return True
    return False


def validate_record(marked, receipt, manifest, index):
    attempted, target = read(marked, 2048)
    record, initial = read(receipt)
    require(
        set(attempted) == {"index", "manifest", "at"}
        and attempted["manifest"] == manifest
        and attempted["index"] == index,
        "Invalid attribution",
    )
    require(record["start"] == target and set(record) == {"start", "finished", "raw"}, "Invalid record")
    raw = record["raw"]
    if "apparatus" in raw:
        require(set(raw) == {"apparatus"} and isinstance(raw["apparatus"], str), "Invalid error")
    else:
        require(
            set(raw) == {"reply", "container_s"} and set(raw["reply"]) == {"worker", "supervisor"}, "Invalid transport"
        )
        resources = raw["reply"]["supervisor"]
        limits = transport.sandbox.LIMITS
        require(
            0 < resources["cpu_affinity"] <= limits["cpus"]
            and 0 < resources["peak_sampled_rss_kib"] <= limits["memory_mib"] * 1024
            and 0 < resources["peak_sampled_threads"] <= limits["pids"]
            and 0 < resources["wall_seconds"] <= limits["seconds"] + 2
            and resources["wall_seconds"] <= raw["container_s"] <= limits["seconds"] + 2,
            "Sandbox control missing",
        )
    return initial, raw


def run(materials: Path, folder: Path, revision: str, resume=False):
    cases = protocol.panel(materials)
    protocol.check_lock()
    folder.mkdir(mode=0o700, parents=True, exist_ok=resume)
    with exclusive(folder), tempfile.TemporaryDirectory(prefix="horizon-arm-") as staging:
        require(not (folder / "sealed.json").exists(), "Completed arms are replay-only")
        root = Path(staging).resolve()
        build = transport.prepare(root, revision)
        transport.validate(build)
        expected = binding(build, cases)
        manifest = folder / "manifest.json"
        if manifest.exists():
            stored, identifier = read(manifest)
            require(resume and frozen.canonical(stored) == frozen.canonical(expected), "Wrong checkpoint")
        else:
            require(not list(folder.iterdir()), "Unrecognized result folder")
            identifier = save(manifest, expected)
        hashes = []
        for index, case in enumerate(cases):
            receipt = folder / f"{index:02d}.receipt.json"
            marked = folder / f"{index:02d}.start.json"
            if not retained(folder, index, identifier):
                target = save(marked, {"manifest": identifier, "index": index, "at": timestamp()})
                try:
                    result = transport.attempt(root, case.request())
                except (TimeoutError, RuntimeError, OSError, ValueError) as exc:
                    result = {"apparatus": type(exc).__name__}
                save(receipt, {"start": target, "finished": timestamp(), "raw": result})
            initial, _ = validate_record(marked, receipt, identifier, index)
            hashes.append(initial)
            print(f"Recorded {index + 1} of {len(cases)}", flush=True)
        return save(folder / "sealed.json", {"manifest": identifier, "records": hashes})


def replay(materials, folder):
    cases = protocol.panel(materials)
    fixed, seal = read(folder / "sealed.json")
    contents, identifier = read(folder / "manifest.json")
    build = contents["build"]
    transport.validate(build)
    require(frozen.canonical(contents) == frozen.canonical(binding(build, cases)), "Unregistered panel")
    require(fixed["manifest"] == identifier and len(fixed["records"]) == len(cases), "Wrong arm")
    rows = []
    for index, case in enumerate(cases):
        tag, raw = validate_record(
            folder / f"{index:02d}.start.json", folder / f"{index:02d}.receipt.json", identifier, index
        )
        require(tag == fixed["records"][index], "Changed receipt")
        rows.append(grading.grade(case, raw))
    return {"seal": seal, "manifest": identifier, "build": build, "rows": rows, "scores": report.describe(rows)}


def compare(materials, original, proposed):
    baseline, candidate = (replay(materials, folder) for folder in (original, proposed))
    left, right = baseline["build"], candidate["build"]
    require(left["revision"] == transport.MAIN and left["revision"] != right["revision"], "Unexpected baseline")
    require(all(left[k] == right[k] for k in left if k not in {"revision", "app_tree"}), "Unmatched environments")
    require([r["id"] for r in baseline["rows"]] == [r["id"] for r in candidate["rows"]], "Unmatched tasks")
    output = {"baseline": baseline["seal"], "candidate": candidate["seal"]}
    for group, primary in [("primary", True), ("controls", False)]:
        data = [[row for row in arm["rows"] if row["primary"] == primary] for arm in (baseline, candidate)]
        output[group] = report.contrast(*data)
    return output


def export(path, data):
    print("Summary SHA-256", runner.save(path, data))
