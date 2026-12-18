"""Reproduce the independent wire-boundary review without invoking any live provider."""

import argparse
import hashlib
import importlib.metadata as meta
import io
import json
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
BASELINE = "9a09ff009cc2bb5a1290d7a39f9cf33cd9446595"
CANDIDATE = "943c5f46a7879905d585d11b2206429255b66b70"
REFUSAL = "ModelRefusal"
UNCLEAR = "ModelUnclearRejection"
EXHAUSTED = "ModelProvidersUnavailable"

# Each row binds the wire order, cost by dispatch and terminal classes.
# A primary, B peer. r reported, e reserved estimate, z token refund, p partial receipt.
EXPECTED = {
    "exact_receipt": ("A", "r", "ok"),
    "native_exact": ("A", "r", "ok"),
    "partial_receipt": ("A", "p", "ok"),
    "inconsistent": ("ABA", "err", "ok ok"),
    "bad_counter": ("ABA", "err", "ok ok"),
    "bad_counter_refusal": ("A", "e", REFUSAL),
    "refusal_gateway": ("A", "r", REFUSAL),
    "native_refusal_gateway": ("A", "r", REFUSAL),
    "refusal_rejection": ("A", "e", REFUSAL),
    "declined_throttle": ("A", "e", REFUSAL),
    "ambiguous_accepted": ("AB", "er", "ok"),
    "invalid_shape_purpose": ("ABA", "rrr", "ok ok"),
    "invalid_shape_schema": ("ABA", "rrr", "ok ok"),
    "invalid_shape_same": ("ABB", "rrr", "ok ok"),
    "validation_control": ("AAA", "err", "ok ok"),
    "downgrade_control": ("AA", "zr", "ok"),
    "generated_diagnostic": ("ABA", "err", "ok ok"),
    "generated_compatible": ("ABA", "err", "ok ok"),
    "generated_subcount": ("ABA", "err", "ok ok"),
    "generated_native_tool": ("AB", "er", "ok"),
    "generated_native_text": ("AB", "er", "ok"),
    "generated_over_size": ("AB", "er", "ok"),
    "throttle": ("ABB", "zrr", "ok ok"),
    "large_rejection": ("A", "e", UNCLEAR),
    "partial_rejection": ("A", "e", UNCLEAR),
    "lost_reply": ("AB", "er", "ok"),
    "bounded": ("A", "e", EXHAUSTED),
    "zero": ("", "", EXHAUSTED),
    "both_unusable": ("AB", "ee", EXHAUSTED),
    "bounded_rpm": ("AB", "zr", "ok"),
    "cancel_inflight": ("A", "e", "CancelledError"),
    "cancel_admission": ("", "", "CancelledError"),
    "abort_notification": ("A", "r", "ModelAccountingError"),
    "slow_ledger": ("A", "r", "ok"),
    "slow_sql": ("A", "r", "ok"),
    "slow_throttle": ("A", "e", "ModelDeadlineExceeded"),
}


def grade(sample):
    name = sample["name"]
    order, costs, expected = EXPECTED[name]
    wire = sample["wire"]
    reserved = sample["reserved"]
    sql = sample["sql"]
    checks = {
        "outcome": expected.split() == sample["outcomes"],
        "dispatch": order == "".join(row[0] for row in wire),
        "admission": len(reserved) == len(order),
        "isolation": not sample["exposed"],
    }
    amounts = {"r": [17, 6], "z": [0, 0], "p": [17, 5983]}
    receipts = [[i, *amounts.get(label, receipt)]
                for i, (label, receipt) in enumerate(zip(costs, reserved), start=1)]
    checks["charges"] = sample["charged"] == receipts and len(receipts) == len(costs)
    for peer in "AB":
        totals = sum(x + y for (i, x, y) in receipts if order[i - 1] == peer)
        checks["sql_" + peer] = sql[peer][:2] == [order.count(peer), totals]
    usage = sample["usage"]
    reported = (costs.count("r") + costs.count("p")) * 17, costs.count("r") * 6
    for dim, k in enumerate(["input", "output"]):
        amount = sum(receipt[dim + 1] for receipt in receipts)
        checks["usage_" + k] = (
            sum(row["reported_" + k] for row in usage) == reported[dim]
            and sum(row["estimated_" + k] for row in usage) == amount - reported[dim]
        )
    if name == "exact_receipt":
        checks["subsets"] = usage[0]["cached_tokens"] == 7 and usage[0]["reasoning_tokens"] == 3
    if name in {"throttle", "declined_throttle", "partial_rejection", "slow_throttle"}:
        checks["longest_reset"] = 62.49 <= sql["A"][2] <= 62.51
    if name.startswith(("generated_", "invalid_shape", "validation_", "slow_ledger", "slow_sql")):
        checks["scope"] = sql["A"][2] == 0
    if name.startswith("slow_"):
        checks["local_io_finished"] = len(sample["delays"]) == 1 and sample["delays"][0][1]
    if name in {"validation_control", "downgrade_control", "generated_diagnostic",
                "generated_compatible", "generated_subcount"}:
        expected_formats = ["json_schema", "json_object", "json_schema"]
        if name.startswith("generated_"):
            expected_formats[1] = "json_schema"
        checks["request_shape"] = [row[1] for row in wire] == expected_formats[:len(order)]
    return [name for name, passed in checks.items() if not passed]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE.parents[4])


def evaluate(sha):
    sha = git("rev-parse", "--verify", sha + "^{commit}").decode().strip()
    subtree = git("rev-parse", sha + ":backend/app").decode().strip()
    archive = git("archive", "--format=tar", sha, "backend/app")
    with tempfile.TemporaryDirectory() as root:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(root, filter="data")
        start = time.perf_counter()
        command = [sys.executable, "-IB", str(HERE / "probe.py")]
        result = subprocess.run(command, cwd=root, timeout=60, capture_output=True, text=True,
                                env={"LANG": "C.UTF-8", "HOME": root, "OPENBLAS_NUM_THREADS": "1",
                                     "OMP_NUM_THREADS": "1"})
        if result.returncode:
            print("worker failed", [line[:120] for line in result.stderr.splitlines()
                                    if line.startswith("  File ") or line.startswith("ModuleNotFoundError")][-8:])
            raise RuntimeError("worker failure")
        report = json.loads(result.stdout)
        elapsed_ms = (time.perf_counter() - start) * 1000
    assert [sample["name"] for sample in report["samples"]] == list(EXPECTED)
    for sample in report["samples"]:
        sample["failed_checks"] = grade(sample)
        if sample["failed_checks"]:
            print(sample["name"], sample["failed_checks"])
    passed = sum(not row["failed_checks"] for row in report["samples"])
    print(sha, passed, "of", len(EXPECTED))
    return {
        "revision": sha, "app_tree": subtree, "worker_ms": round(elapsed_ms, 2),
        "passed": passed, "total": len(EXPECTED), **report,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision", nargs="*", default=[BASELINE, CANDIDATE])
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    result = {
        "protocol": "provider-handoff-v1",
        "source_sha256": {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest()
                          for f in ("probe.py", "compare.py")},
        "python": sys.version.split()[0],
        "dependencies": {key: meta.version(key) for key in ("pydantic", "httpx", "sqlalchemy")},
        "results": [evaluate(rev) for rev in args.revision],
    }
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=1)
        stream.write("\n")


if __name__ == "__main__":
    main()
