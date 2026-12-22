"""Replay saved outcomes. Imports neither backend modules nor inference clients."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE
BEFORE = "2649b5c2aee6506b517ee066173e5b4e7f41775c"
FIRST = "3de8d6082ae10d8dabf72ce6873545b840569431"
EXISTS = "970bb4e16d773b82befc9cb15d011b321f139191"
SECOND = "78634d457bb0b86b59f6b344a7575fb92762059e"
TREES = {BEFORE: "4af52b9c6972f7eb82d3df9e81133ecdeaa2a50b",
         FIRST: "67e9c21513e4c122d40f6c996be5319b9407aa5c",
         EXISTS: "c9c15254740c58c41be0b3d14128dceca64a1f18",
         SECOND: "dd57c506956e53b8534c1a6af5ab1a44a08cae97"}
VARIANTS = {"pair1": FIRST, "pair2": SECOND}
PROBES = {"sqlwork1": EXISTS, "sqlwork2": SECOND}
FILES = ("initial", *PROBES, *(f"{v}-{m}" for v in VARIANTS for m in ("paired", "interruptions", "queues")))
EXPECTED = {
    **{(n, "json", "all"): n for n in (0, 1, 99, 100, 101, 200, 201, 2000)},
    (100, "csv", "all"): 100, (501, "csv", "all"): 501,
    (201, "json", "sorted"): 100, (201, "json", "empty"): 0, (5, "json", "revisions"): 5,
}


def read(name):
    rows = [json.loads(x) for x in (DATA / (name + ".jsonl")).read_text().splitlines()]
    for row in rows[1:] if name.endswith("queues") else rows:
        assert TREES[row["sha"]] == row["app"]
    return rows


def validate(job, expected):
    assert all(type(job[k]) is int for k in ("expected", "unique", "returned", "recorded", "saved", "downloaded"))
    assert expected == job["expected"] == job["unique"] == job["returned"] == job["recorded"]
    assert all(job[k] is True for k in ("files", "released", "receipt", "ordered", "revisions"))
    assert job["saved"] == job["downloaded"] > 0
    assert job["owner"] == 200 and job["other"] == 404 and job["state"] == "completed"
    assert all(math.isfinite(job[k]) and job[k] > 0 for k in ("wall_s", "cpu_s", "peak_kib"))
    for column in ("calls", "exporter"):
        assert job[column] and all(type(v) is int and v > 0 for v in job[column].values())
    assert Counter(job["exporter"]) <= Counter(job["calls"])


def summarize(jobs):
    wall = sorted(row["wall_s"] for row in jobs)
    return dict(count=len(jobs), records=sum(row["returned"] for row in jobs),
                in_exporter=sum(sum(row["exporter"].values()) for row in jobs),
                all_calls=sum(sum(row["calls"].values()) for row in jobs),
                cpu_s=round(sum(row["cpu_s"] for row in jobs), 5),
                peak_kib=max(row["peak_kib"] for row in jobs),
                median_s=round(median(wall), 5), p95_s=round(wall[math.ceil(.95 * len(wall)) - 1], 5))


def direct(name):
    from statements import checks

    rows = read(name)
    pairing = [(0, (BEFORE,))]
    if name != "initial":
        after = VARIANTS[name.removesuffix("-paired")]
        pairing = [(0, (BEFORE, after)), (1, (after, BEFORE))]
    assert [(r["block"], r["mode"], r["sha"]) for r in rows] == [
        (b, m, s) for b, versions in pairing for m in ("statement", "matrix") for s in versions]
    summary = {}
    for key in pairing[0][1]:
        samples = [r["data"] for r in rows if r["sha"] == key and r["mode"] == "statement"]
        assert all(all(checks(r).values()) for r in samples)
        batches = [r["data"] for r in rows if r["sha"] == key and r["mode"] == "matrix"]
        for batch in batches:
            assert [tuple(r["case"]) for r in batch] == list(EXPECTED)
            for job in batch:
                validate(job, EXPECTED[tuple(job["case"])])
        jobs = sum(batches, [])
        summary[key] = dict(statement=[sum(row["totals"].values()) for row in samples],
                            repeated=[sum(row["repeated"].values()) for row in samples],
                            rounds=[summarize(batch) for batch in batches], pooled=summarize(jobs),
                            cases={f"{kind}-{name}-{n}": summarize([j for j in jobs if tuple(j["case"]) == (n, kind, name)])
                                   for n, kind, name in EXPECTED})
    return summary


def loss(tag):
    from restart import checks

    rows = read(tag + "-interruptions")
    after = VARIANTS[tag]
    assert [(r["block"], r["mode"], r["sha"]) for r in rows] == [
        (0, mode, sha) for mode in ("claim", "scratch", "receipt")
        for sha in ((after, BEFORE) if mode == "scratch" else (BEFORE, after))]
    results = []
    for row in rows:
        raw = row["data"]
        assert row["mode"] == raw["profile"]
        verdict = checks(raw)
        assert all(verdict.values())
        when, = [t for _, ev, t in raw["events"] if ev == "recovered"]
        results.append(dict(revision=row["sha"], profile=row["mode"], checks=verdict,
                            expire_delay_s=round(when - raw["expires_at_s"], 4),
                            files=raw["files"], http=raw["jobs"]["file00"]["http"]))
    return results


def queues(tag):
    from grade import assess, interval
    from traces import report

    metadata, *raw = read(tag + "-queues")
    after = VARIANTS[tag]
    assert [(r["block"], r["profile"], r["workers"], r["slots"], r["sha"]) for r in raw] == [
        (b, m, w, n, s) for b in (0, 1) for m in ("burst", "abandoned", "persisted", "cancelled", "overdue")
        for w, n in ([(1, 1), (1, 2), (1, 4), (2, 2)] if m == "burst" else [(2, 2)])
        for s in ((after, BEFORE) if b else (BEFORE, after))]
    scores = report(DATA / (tag + "-queues.jsonl"))
    assert len(scores) == 16
    result = {}
    for key in (BEFORE, after):
        bursts = [s for s in scores if s["revision"] == key and s["profile"] == "burst"]
        faults = [s for s in scores if s["revision"] == key and s["profile"] != "burst"]
        assert len(bursts) == len(faults) == 4
        for score in bursts:
            assert score["trials"] == score["all_checks"] == 2 and score["verified"] == score["attempts"] == 32
            assert score["export_rows"] == 3200 and not any(score[k] for k in (
                "duplicate_rows", "duplicate_starts", "owner_read_exceptions", "worker_errors", "writes", "model_calls",
                "tokens"))
        assert all(len(s["checks"]) == 2 and all(all(c.values()) for c in s["checks"]) for s in faults)
        trials = [r for r in raw if r["sha"] == key and r["profile"] == "burst"]
        times = [t for trial in trials for t in assess(trial)["times"].values()]
        assert len(times) == 128
        calls = [sum(sum(w["sql"].values()) for w in trial["costs"]["meters"]) for trial in trials]
        assert sum(calls) == sum(s["sql"] for s in bursts)
        result[key] = dict(total_sql=sum(calls), trial_sql=calls,
                           verified_per_s=round(len(times) / sum(t["costs"]["drain_s"] for t in trials), 4),
                           service_s=interval([t[1] for t in times]), total_s=interval([t[2] for t in times]),
                           worker_cpu_s=round(sum(s["worker_cpu_s"] for s in bursts), 4),
                           peak_workers_mib=max(s["peak_workers_mib"] for s in bursts),
                           burst=bursts, recovery=faults)
    return dict(environment=metadata, results=result)


def sqlwork(tag):
    after = PROBES[tag]
    rows = read(tag)
    orders = ["descending", "ascending", "shuffled"]
    cases = [[100, "csv", "all"], [2000, "json", "all"], [100, "json", "revisions"]]
    assert [(r["order"], r["sha"]) for r in rows] == [
        (order, sha) for order in orders for sha in ((after, BEFORE) if order == "ascending" else (BEFORE, after))]
    result = []
    for row in rows:
        assert [job["case"] for job in row["data"]] == cases
        totals = []
        for case, job in zip(cases, row["data"]):
            validate(job, case[0])
            steps = job["steps"]
            assert {"page", "other"} <= steps.keys() <= {"page", "other", "tail"}
            assert all(type(v) is int and v > 0 for v in steps.values())
            totals.append(sum(steps.values()))
        result.append(dict(revision=row["sha"], order=row["order"], steps=totals))
    return dict(cases=cases, results=result)


def main():
    global DATA
    if not __debug__:
        raise SystemExit("Regrade with Python assertions enabled")
    cli = argparse.ArgumentParser()
    cli.add_argument("--input", type=Path, default=HERE)
    DATA = cli.parse_args().input
    sys.path.insert(0, str(HERE.parent / "throughput"))
    data = dict(digests={f: sha256((DATA / (f + ".jsonl")).read_bytes()).hexdigest() for f in FILES},
                trees=TREES, initial=direct("initial"), diagnostics={p: sqlwork(p) for p in PROBES},
                comparisons={tag: dict(direct=direct(tag + "-paired"), interruptions=loss(tag), queues=queues(tag))
                             for tag in VARIANTS})
    print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
