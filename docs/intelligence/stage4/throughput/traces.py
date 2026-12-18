"""Supplementary occupancy and handoff diagnostics for successfully drained queues."""
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path

from grade import LOAD, assess, interval, summarize


def capacity(trace):
    jobs, slots = trace["jobs"], trace["slots"]
    waiting, active, complete = set(jobs), set(), set()
    last = None
    ready_seconds = active_seconds = 0.
    gaps = []
    for name, event, timestamp in trace["events"]:
        if last is not None:
            duration = timestamp - last
            held = {jobs[k]["group"] for k in active}
            ready = {jobs[k]["group"] for k in waiting if k != "file08" or "file02" in complete} - held
            unused = min(slots - len(active), len(ready))
            ready_seconds += duration * unused
            active_seconds += duration * len(active)
            if slots == 1 and event == "started":
                gaps.append(duration)
        if event == "started":
            waiting.remove(name)
            active.add(name)
        elif event == "completed":
            active.remove(name)
            complete.add(name)
        else:
            raise ValueError("Diagnostic applies to intact traces only")
        last = timestamp
    assert not waiting and not active and complete == jobs.keys()
    return ready_seconds, active_seconds, gaps


def report(file):
    # The primary replay verifies the input hashes, uniqueness of blocks and original criteria.
    summary = summarize(file)
    samples = defaultdict(list)
    for line in file.read_text().splitlines()[1:]:
        r = json.loads(line)
        if r["profile"] in LOAD:
            samples[(r["sha"], r["profile"], r["workers"], r["slots"])].append(r)
    for s in summary:
        if s["profile"] not in LOAD or "unavailable" in s:
            continue
        rows = samples[(s["revision"], s["profile"], s["workers"], s["slots"])]
        checks = [assess(t) for t in rows]
        failures = Counter(k for c in checks for k, ok in c["checks"].items() if not ok)
        jobs = [j for t in rows for j in t["jobs"].values()]
        s.update(
            primary_failures=dict(failures), duplicate_rows=sum(j["duplicates"] for j in jobs),
            duplicate_starts=sum(c["duplicate_starts"] for c in checks),
            repeat_reads=sum(c["repeat_reads"] for c in checks),
            owner_read_exceptions=sum(j["other_http"] != 404 for j in jobs),
            model_calls=sum(j.get("calls", 0) for j in jobs),
            tokens=sum(j.get("input_tokens", 0) + j.get("output_tokens", 0) for j in jobs),
            worker_errors=sum(w["worker_errors"] for r in rows for w in r["costs"]["meters"]),
            writes=sum(r["writes"] for r in rows),
            export_rows=sum(j["rows"] for j in jobs if j["kind"] in ("csv", "json")),
            agent_rows=sum(j["rows"] for j in jobs if j["kind"] == "agent"),
            agent_citations=sum(j["citations"] for j in jobs if j["kind"] == "agent"),
            extracted_rows=sum(j["rows"] for j in jobs if j["kind"] == "extraction"))
        if failures:
            continue
        gaps, ready, occupied = [], [], []
        for t in rows:
            available, busy, intervals = capacity(t)
            ready.append(available)
            occupied.append(busy)
            gaps.extend(intervals)
        assert abs(sum(occupied) - s["busy_s"]) < .001
        s.update(ready_idle_slots_s=round(sum(ready), 5), gap_s=interval(gaps) if gaps else None,
                 first_to_last_s=[round(end - begin, 5)
                                  for end, begin in zip(s["last_completion_s"], s["idle_before_first_s"], strict=True)])
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("measurements", type=Path)
    print(json.dumps(report(parser.parse_args().measurements), allow_nan=False, indent=2))
