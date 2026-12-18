"""Supplementary independent interruption scenarios. The original 36 gates remain unchanged."""

import argparse
import asyncio
import hashlib
import io
import json
import pathlib
import resource
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from compare import BASELINE, CANDIDATE, EXPECTED, REFUSAL, grade, git

CANCELLED = "CancelledError"
EXTRA = {
    "slow_rejected_ledger": ("AA", "zr", "ok"),
    "slow_rejected_quota": ("AA", "zr", "ok"),
    "slow_validation_ledger": ("AA", "er", "ok"),
    "slow_health": ("AB", "rr", "ok"),
    "cancel_after_success_sql": ("A", "r", CANCELLED),
    "cancel_after_rejection_sql": ("A", "z", CANCELLED),
    "native_generated_alias": ("AB", "er", "ok"),
    "mixed_gateway_decline": ("A", "e", REFUSAL),
    "mixed_gateway_decline_secondary": ("A", "r", REFUSAL),
    "success_low_quota": ("AB", "rr", "ok ok"),
}


async def worker():
    import probe

    before = probe.concurrency.database_call
    invalid = (422, probe.BAD_FEATURE)
    cases = {
        "slow_rejected_ledger": dict(replies=[invalid], delay="ledger"),
        "slow_rejected_quota": dict(replies=[invalid], delay="settle"),
        "slow_validation_ledger": dict(
            replies=[(400, {"error": {"code": "json_validate_failed", "failed_generation": probe.MARKER}})],
            delay="ledger",
        ),
        "slow_health": dict(replies=[(200, probe.valid(content="{}"))], delay="cooldown"),
        "cancel_after_success_sql": dict(replies=["ok"]),
        "cancel_after_rejection_sql": dict(replies=[invalid]),
        "native_generated_alias": dict(native=True, replies=[(400, {"response": probe.MARKER})]),
        "mixed_gateway_decline": dict(
            replies=[(400, {"choices": [{"message": {"status": "refused"}}], **probe.BAD_FEATURE})],
        ),
        "mixed_gateway_decline_secondary": dict(
            replies=[(200, probe.valid(message={"refusal": probe.MARKER}))],
        ),
        "success_low_quota": dict(replies=[(200, probe.valid(), probe.LIMIT)], another="purpose"),
    }
    assert list(cases) == list(EXTRA)
    samples = []
    for name, scenario in cases.items():
        applied = []
        current = None

        async def interrupt(function, *args, **kwargs):
            result = await before(function, *args, **kwargs)
            if function is probe.provider_quota.settle and name.startswith("cancel_") and not applied:
                # Real SQL commit has completed. Exercise the interval before receipt delivery.
                applied.append("after_sql_commit")
                current.cancel()
                await asyncio.sleep(0)
            return result

        with patch.object(probe.concurrency, "database_call", interrupt):
            current = asyncio.create_task(probe.episode(name, **scenario))
            sample = await current
            sample["cancel_trigger"] = applied
            samples.append(sample)
    print(json.dumps({"samples": samples, "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}))


def run(sha):
    sha = git("rev-parse", "--verify", sha + "^{commit}").decode().strip()
    with tempfile.TemporaryDirectory() as root:
        archive = git("archive", "--format=tar", sha, "backend/app")
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(root, filter="data")
        result = subprocess.run([sys.executable, "-IB", __file__, "--worker"], cwd=root,
                                timeout=60, capture_output=True, text=True,
                                env={"LANG": "C.UTF-8", "HOME": root, "OPENBLAS_NUM_THREADS": "1",
                                     "OMP_NUM_THREADS": "1"})
    if result.returncode:
        print("worker failed", [line[:120] for line in result.stderr.splitlines()
                                if line.startswith("  File ") or line.startswith("ModuleNotFoundError")][-8:])
        raise RuntimeError("worker failure")
    report = json.loads(result.stdout)
    assert [sample["name"] for sample in report["samples"]] == list(EXTRA)
    EXPECTED.update(EXTRA)
    for sample in report["samples"]:
        checks = grade(sample)
        name = sample["name"]
        if name.startswith("cancel_") and sample["cancel_trigger"] != ["after_sql_commit"]:
            checks.append("interrupt")
        if name != "success_low_quota" and sample["sql"]["A"][2] != 0:
            checks.append("broad_suppression")
        if name == "success_low_quota" and sample["sql"]["A"][2] != 62.5:
            checks.append("reset")
        if name.startswith("slow_") and name != "slow_health":
            if [row[1] for row in sample["wire"]] != ["json_schema", "json_object"]:
                checks.append("compatibility")
        sample["failed_checks"] = checks
        if checks:
            print(name, checks)
    passed = sum(not sample["failed_checks"] for sample in report["samples"])
    print(sha, passed, "of", len(EXTRA))
    return dict(revision=sha, app_tree=git("rev-parse", sha + ":backend/app").decode().strip(),
                passed=passed, total=len(EXTRA), **report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("revision", nargs="*", default=[BASELINE, CANDIDATE])
    args = parser.parse_args()
    if args.worker:
        asyncio.run(worker())
    else:
        result = dict(
            protocol="provider-interruptions-v1",
            source_sha256={f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
                           for f in ("probe.py", "compare.py", "interruptions.py")},
            results=[run(rev) for rev in args.revision],
        )
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=1)
            stream.write("\n")


if __name__ == "__main__":
    main()
