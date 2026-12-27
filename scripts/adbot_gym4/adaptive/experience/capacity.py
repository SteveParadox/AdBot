"""Public component load check. Controlled readings, no sockets or model calls."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import resource
from statistics import median
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

from app.agent.adaptive import learning, priority, samples
from app.agent.adaptive.inventory import AttributedDirectory, bind_step
from app.agent.adaptive.logic import fingerprint
from app.agent.adaptive.observe import _seal, field_offsets
from app.agent.adaptive.requirements import compile_request
from app.security import Policy


SITE = "https://capacity.invalid/"
PER_PAGE = 200
MAX_READS = 64


def row(name, text, *, fields, links, role):
    quote = " ".join([name, text, *[f"{k} {v}" for k, v in fields.items()]]).strip()
    return dict(
        name=name, text=text, quote=quote, fields=fields, role=role,
        links=links, truncated=False, offsets=field_offsets(role, fields.items(), quote),
    )


def observe(book, step, address, title, lines, pages):
    read = _seal(
        dict(version=1, generation=step, total=len(lines), uncertain=[],
             truncated=False, heading=title, pages=pages, rows=lines),
        address,
    )
    envelope = bind_step(
        step, "local",
        dict(url=address, visit_id=step, evaluator_digest=book.digest, inventory=read,
             captured_at=step, http_status=200),
    )
    book.record(step, envelope)


def start(size):
    spec = compile_request("Find all meters with width at most 12 cm.")
    book = AttributedDirectory(spec, SITE, Policy(["capacity.invalid"]), max_rows=size, max_bytes=8_000_000)
    scope = learning.Cohort("example", "one", "local", spec.identity, fingerprint("capacity"))
    address = SITE
    for i in range(0, size, PER_PAGE):
        rows = []
        stop = min(size, i + PER_PAGE)
        for n in range(i, stop):
            quality = "quiet low blush" if n % 2 else "high rush sharp"
            rows.append(row(f"Item {n}", f"This meter has a {quality} finish.", fields={},
                            links=[f"{SITE}{n}/"], role="article"))
        next_page = f"{SITE}next/{stop}"
        observe(book, i // PER_PAGE + 1, address, "Meters", rows, [next_page] if stop < size else [])
        if stop < size:
            book.issued(next_page)
            address = next_page
    assert len(book.available({})) == size == len(book.items)
    return scope, book


def workload(size, cache):
    cpu = process_time_ns()
    start_time = perf_counter_ns()
    scope, book = start(size)
    initialization = (perf_counter_ns() - start_time) // 1000
    # High fixed read cost to exercise all ranking positions in both arms.
    # The figure is a fixture input, never used as a measured timing.
    book._active_read_us = (10_000_000,) * 4
    state = dict(mode="direct", reason="unavailable", observations=[], selections=[], elapsed_us=0)
    durations = []
    cr = 0
    measurement = samples.observation

    def count(*args):
        nonlocal cr
        cr += 1
        return measurement(*args)

    base = len(book.sheets)
    with patch.object(samples, "observation", count):
        for i in range(MAX_READS + 1):
            now = base + i
            if not cache:
                book._training_checks = {}
            leads = book.available({})
            started = perf_counter_ns()
            action = priority.advise(scope, book, state, leads, step=now, capacity=MAX_READS - i, now=now)
            elapsed = (perf_counter_ns() - started) // 1000
            durations.append(elapsed)
            state["elapsed_us"] += elapsed
            if not action:
                break
            book.issued(action.url)
            width = "10" if int(action.subject.split()[-1]) % 2 else "15"
            detail = row(action.subject, "", fields={"Width": width + " cm"}, links=[], role="profile")
            observe(book, now + 1, action.url, action.subject, [detail], [])
    visits = len(state["observations"])
    assert visits == MAX_READS and len(book.available({})) == size - visits
    assert cr == (visits if cache else visits * (visits + 1) // 2)
    return dict(
        size=size, checks=cr, visits=visits, mode=state["mode"], cache=cache,
        selection_path=fingerprint([state["selections"], state["observations"]]),
        initialization_us=initialization, advice_us=durations, median_us=median(durations),
        p95_us=sorted(durations)[(95 * len(durations) - 1) // 100],
        total_advice_us=sum(durations), process_us=(process_time_ns() - cpu) // 1000,
        elapsed_us=(perf_counter_ns() - start_time) // 1000,
        high_water_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, choices=(200, 1000), required=True)
    parser.add_argument("--without-cache", action="store_true")
    args = parser.parse_args()
    result = workload(args.size, not args.without_cache)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
