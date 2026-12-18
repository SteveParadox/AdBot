"""Summarize the SQL and private Redis comparisons without folding them into worker throughput."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from grade import aggregate, assess


def read(path):
    for line in path.read_text().splitlines():
        yield json.loads(line)


def queue(path):
    rows = []
    expected = {(m, n) for m in ("domain", "multi", "agent", "browser") for n in (0, 55, 250, 900)}
    for trial in read(path):
        metrics = trial["readings"]
        assert len(metrics) == len(expected) and {(x["mode"], x["n"]) for x in metrics} == expected
        assert all(set(x["checks"]) == {"selection", "leases", "renewed", "delivery", "backlog"} for x in metrics)
        for kind in ("domain", "multi", "agent", "browser"):
            selected = sorted((x for x in metrics if x["mode"] == kind), key=lambda x: x["n"])
            rows.append(dict(revision=trial["sha"], mode=kind, passed=sum(
                sum(x["checks"].values()) for x in selected), conditions=20,
                sql=[sum(x["sql"].values()) for x in selected],
                cpu_s=[round(x["cpu_s"], 5) for x in selected],
                wall_s=[round(x["elapsed_s"], 5) for x in selected]))
    return rows


def redis(path):
    batches = defaultdict(list)
    for row in read(path):
        assert row["profile"] == "burst" and row["workers"] == 1 and row["slots"] == 2
        assert all(row["checks"][k] == v for k, v in assess(row)["checks"].items())
        before, after = row["before"], row["after"]
        assert row["checks"]["single_connection"] == (after["connections"] == before["connections"] + 1)
        assert row["checks"]["no_wakeup"] == (not (before["waiting"] or after["waiting"]))
        assert row["checks"]["released_read"] == (not after["blocked"])
        batches[row["sha"]].append(row)
    assert len(batches) == 2 and all([x["block"] for x in rows] == [0, 1] for rows in batches.values())
    return [
        dict(revision=sha, server=items[0]["version"], image=items[0]["image"],
             extra_connections=[x["after"]["connections"] - x["before"]["connections"] for x in items],
             blocked_after=[x["after"]["blocked"] for x in items],
             trial_checks=[all(x["checks"].values()) for x in items],
             reader_and_heartbeat=[
                 x["roles"]["readers"] == x["roles"]["publishers"] == 1 and not x["roles"]["shared"]
                 and not x["roles"]["errors"] and x["after"]["connections"] == x["before"]["connections"] + 2
                 for x in items
             ], **aggregate(items))
        for sha, items in batches.items()
    ]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("profile", choices=("queue", "redis"))
    cli.add_argument("path", type=Path)
    args = cli.parse_args()
    print(json.dumps((queue if args.profile == "queue" else redis)(args.path), indent=2, allow_nan=False))
