"""Check archived comparison completeness independently of whether the jobs passed."""
import argparse
from functools import cache
import json
from pathlib import Path

from controls import queue, read, redis
from restart import checks
from run import BASE, CANDIDATE, FAULTS, GROUPS, MIXED, git
from traces import report

REFILL = "8aec5bfab291ea9141c375401d5bd74598a5a07e"
RECOVERY = "3162cc1d17b794c1d19009965f5082fb39a24f67"
QUEUE = "56f5dd4d4bc31c5fa9654ae7cdb86df2511e0fa7"
IDLE = "fed13905aad86af724b766c45c503aeb55840771"
JOINT = "6a1165556c9dbbd5d5c7d657c803e6ec2157e358"


@cache
def tree(revision):
    return git("rev-parse", "--verify", revision + ":backend/app").decode().strip()


def compare(path, revisions, profiles):
    expected = [(block, profile, group, sha, tree(sha))
                for block in (0, 1)
                for profile in profiles
                for group in (GROUPS if profile in MIXED else ("2:2",))
                for sha in revisions[::1 - 2 * block]]
    _, *rows = read(path)
    actual = [(r["block"], r["profile"], f'{r["workers"]}:{r["slots"]}', r["sha"], r["app"]) for r in rows]
    assert actual == expected, f"Unexpected run order, count or revision in {path.name}"
    assert not any("failure" in r for r in rows), f"Unavailable case in {path.name}"
    return report(path)


def validate(root):
    from statements import checks as statement_checks

    results = {}

    def record(name, summary):
        assert json.loads((root / f"{name}.summary.json").read_text()) == summary, name
        results[name] = len(summary)

    for name, revisions, profiles in (
        ("paired", (BASE, CANDIDATE), MIXED + FAULTS),
        ("refill", (CANDIDATE, REFILL), MIXED),
        ("recovery", (RECOVERY,), FAULTS),
        ("combined", (JOINT,), MIXED + FAULTS),
        ("burst", (BASE, JOINT), ("burst",)),
    ):
        record(name, compare(root / f"{name}.jsonl", revisions, profiles))
    for name, correction in (("redis", REFILL), ("redis-after", IDLE)):
        path = root / f"{name}.jsonl"
        assert [r["sha"] for r in read(path)] == [CANDIDATE, correction, correction, CANDIDATE]
        record(name, redis(path))
    for name, revisions in (("backlog", [BASE, CANDIDATE, RECOVERY]), ("backlog-after", [QUEUE, RECOVERY])):
        path = root / f"{name}.jsonl"
        assert [r["sha"] for r in read(path)] == revisions
        results[name] = len(queue(path))
    rows = list(read(root / "restart.jsonl"))
    assert [(r["profile"], r["sha"]) for r in rows] == [
        ("claim", CANDIDATE), ("claim", RECOVERY), ("receipt", RECOVERY), ("receipt", CANDIDATE)]
    assert all(checks(r) == r["checks"] for r in rows)
    results["restart"] = len(rows)
    intermediate, = read(root / "scratch.jsonl")
    assert intermediate["profile"] == "scratch" and intermediate["sha"] == JOINT
    assert checks(intermediate) == intermediate["checks"]
    results["scratch"] = 1
    statements = list(read(root / "statements.jsonl"))
    assert [r["sha"] for r in statements] == [BASE, CANDIDATE, RECOVERY, JOINT]
    assert all(statement_checks(r) == r["checks"] for r in statements)
    results["statements"] = len(statements)
    return results


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run validation with Python assertions enabled")
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path, default=Path(__file__).resolve().parent, nargs="?")
    print(json.dumps(validate(cli.parse_args().root)))
