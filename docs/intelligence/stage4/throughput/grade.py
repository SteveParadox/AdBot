"""Pure replay over load projections. Never imports application modules."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
LOAD = ("burst", "mixed")
END = {"completed", "failed", "cancelled"}


def accepted(job):
    n = {"csv": 100, "json": 100, "agent": 12, "extraction": 9}[job["kind"]]
    if not (job["state"] == "completed" and job["http"] == 200 and job["other_http"] == 404
            and job["correct"] == job["rows"] == job["expected"] == n and job["duplicates"] == 0):
        return False
    if job["kind"] == "agent":
        return (job["complete"] is True and job["pending"] is False and job["agrees"] is True
                and job["partial"] is False and job["final_step"] == "succeeded"
                and job["unknown"] == job["calls"] == job["input_tokens"] == job["output_tokens"] == 0
                and job["claims"] == job["evidence"] == job["citations"] == n
                and bool(job["steps"]) and job["steps"][-1] == "VERIFY_COLLECTION")
    if job["kind"] == "extraction":
        return (job["source"] is True and job["visited"] == 1 and job["extracted"] == n
                and job["extraction_status"] == "completed")
    return job["saved"] is True and job["artifact"] is True and job["bytes"] > 0


def assess(trial):
    jobs, events, profile = trial["jobs"], trial["events"], trial["profile"]
    checks = {"no_writes": not trial["writes"], "released": not (
        trial["assignments"] or trial["live_leases"] or any(j["active_lease"] for j in jobs.values())),
        "visible_files": not (trial["missing"] or trial["unreferenced"]),
        "boundaries": all(j["other_http"] == 404 for j in jobs.values()),
        "worker_health": all(not w["worker_errors"] for w in trial["costs"]["meters"])}
    if profile not in LOAD:
        job = jobs["file00"]
        expected = {"cancelled": "cancelled", "overdue": "failed", "persisted": "completed",
                    "abandoned": "completed"}[profile]
        positive = expected == "completed"
        checks.update(
            recovered_once=job["retries"] == sum(ev == "recovered" for _, ev, t in events) == 1,
            stale_silent=trial["fault"]["stale_silent"], status=job["state"] == expected,
            file_count=trial["files"] == int(positive),
            outcome=accepted(job) if positive else job["http"] == 409 and not job["saved"],
            preserved=profile != "persisted" or trial["fault"]["existing_before"] and trial["fault"]["reused"])
        return {"checks": checks}
    expected = {f"file{i:02}" for i in range(16)}
    if profile == "mixed":
        expected.update({"table0", "table1", "stock"})
    assert expected == jobs.keys()
    starts, ends, active = {}, {}, {}
    peak = off_domain = duplicates = bad_events = 0
    for name, kind, t in events:
        if kind == "started":
            duplicates += int(name in starts)
            off_domain += int(jobs[name]["group"] in active.values())
            active[name] = jobs[name]["group"]
            starts[name] = t
            peak = max(peak, len(active))
        elif kind in END:
            if name in ends or name not in active or kind != jobs[name]["state"]:
                bad_events += 1
            ends[name] = t
            active.pop(name, None)
        else:
            bad_events += 1
    verified = {k for k, j in jobs.items() if accepted(j)}
    wanted = {"/stock/0", "/stock/0?page=2", "/stock/1", "/stock/1?page=2", "/batch"} if profile == "mixed" else set()
    reads = [x for x in trial["reads"] if x != "/robots.txt"]
    checks.update(
        aged_first=next(iter(starts), None) == "file15",
        dependency=ends.get("file02", math.inf) <= starts.get("file08", -1) and "file02" in verified,
        both_owners={jobs[k]["owner"] for k in verified} == {0, 1},
        no_overlap=not off_domain and peak <= trial["slots"],
        one_delivery=not (duplicates or bad_events or active) and starts.keys() == ends.keys() == expected,
        outcomes=verified == expected, files=trial["files"] == 16, sources=set(reads) == wanted)
    return {"checks": checks, "verified": len(verified), "failed_jobs": sorted(expected - verified),
            "peak": peak, "duplicate_starts": duplicates, "domain_collisions": off_domain,
            "repeat_reads": len(reads) - len(set(reads)),
            "times": {name: [starts[name], ends[name] - starts[name], ends[name]] for name in ends if name in starts}}


def interval(values):
    return {"median": round(median(values), 4), "p95": round(sorted(values)[math.ceil(.95 * len(values)) - 1], 4)}


def aggregate(rows):
    checks = [assess(t) for t in rows]
    costs = [t["costs"] for t in rows]
    count = sum(len(t["jobs"]) for t in rows)
    duration = sum(c["drain_s"] for c in costs)
    slots = rows[0]["slots"]
    times = [times for result in checks for times in result["times"].values()]
    verified = sum(c["verified"] for c in checks)
    cpu = sum(w["cpu_s"] + w["child_cpu_s"] for c in costs for w in c["meters"])
    busy = sum(x[1] for x in times)
    return dict(
        attempts=count, verified=verified, all_checks=sum(all(r["checks"].values()) for r in checks),
        trials=len(rows), job_s=round(verified / duration, 4), worker_cpu_s=round(cpu, 4),
        cpu_per_verified_s=round(cpu / verified, 5) if verified else None, occupancy=round(busy / (slots * duration), 4),
        busy_s=round(busy, 4), charged_slot_s=round(slots * duration, 4),
        sql=sum(sum(w["sql"].values()) for c in costs for w in c["meters"]),
        peak_workers_mib=round(max(c["sampled_workers_rss_kib"] or 0 for c in costs) / 1024, 1),
        peak_child_mib=round(max(w["child_rss_kib"] for c in costs for w in c["meters"]) / 1024, 1),
        peak_delivery=max(c["peak"] for c in checks),
        wait_s=interval([x[0] for x in times]), service_s=interval([x[1] for x in times]),
        total_s=interval([x[2] for x in times]),
        agent_steps=sum(len(j.get("steps", [])) for t in rows for j in t["jobs"].values()),
        table_reads=sum(x != "/robots.txt" for t in rows for x in t["reads"]),
        idle_before_first_s=[min(x[0] for x in r["times"].values()) for r in checks],
        last_completion_s=[max(x[2] for x in r["times"].values()) for r in checks],
        drain_s=[round(c["drain_s"], 5) for c in costs],
        jobs_by_owner={str(group): sum(j["owner"] == group and bool(accepted(j)) for t in rows for j in t["jobs"].values())
                       for group in (0, 1)},
        issues={k: sum(not r["checks"][k] for r in checks) for k in checks[0]["checks"] if any(
            not r["checks"][k] for r in checks)})


def summarize(path):
    metadata, *rows = [json.loads(x) for x in path.read_text().splitlines()]
    for name in ("run.py", "probe.py", "fixtures.py", "meter.py", "PROTOCOL.md"):
        assert metadata["harness"][name] == hashlib.sha256((HERE / name).read_bytes()).hexdigest()
    bins = defaultdict(list)
    for row in rows:
        key = (row["sha"], row["profile"], row["workers"], row["slots"])
        assert not any(x["block"] == row["block"] for x in bins[key])
        bins[key].append(row)
    result = []
    for (sha, profile, workers, slots), entries in bins.items():
        label = dict(revision=sha, profile=profile, workers=workers, slots=slots)
        if any("failure" in r for r in entries):
            label["unavailable"] = [r.get("failure") for r in entries]
        elif profile in LOAD:
            label.update(aggregate(entries))
        else:
            label["checks"] = [assess(t)["checks"] for t in entries]
        result.append(label)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("measurements", type=Path)
    print(json.dumps(summarize(parser.parse_args().measurements), indent=2, allow_nan=False))
