"""Independent local schedules for the integrated task-specific reading pilot."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock
import time

from ... import sandbox
from ..lab import Site, serve
from ..trial import HERE, RULES, canonical, digest, parse

COMMITTED = "e95aaa3a226b28dbb6a32635da46845ac979d63f7a29f7df8afb73f6104d1a1d"
FOLLOWUP = "07cfc9c7d25e83a6aa7ab008b24b106cef68c79da4c72436f043bb83112fca08"
THIRD = "fb7c6b3bcdefed90e599efffc42a753443c9fc5a7716d1a4bc7aee38c3305779"
WORKER = Path(__file__).with_name("reading_worker.py")
BUDGET = 21
BREAK = 10


class Schedule:
    def __init__(self, case):
        self.case = case
        self.lock = Lock()
        self.seen = {}

    def get(self, path):
        if path == "/":
            return self.case["html"]
        if path not in self.case["details"]:
            return None
        with self.lock:
            if path not in self.seen:
                self.seen[path] = len(self.seen) >= BREAK and bool(
                    self.case.get("after")
                )
            view = self.case["after"] if self.seen[path] else self.case
            return view["details"][path]


def measure(app, case, *, enabled, interrupt):
    with TemporaryDirectory() as folder, serve(Site(pages=Schedule(case))) as site:
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            in {
                "PATH",
                "PLAYWRIGHT_BROWSERS_PATH",
                "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
                "LANG",
                "LD_LIBRARY_PATH",
            }
        }
        env.update(HOME=folder)
        data = dict(
            objective=case["objective"],
            origin=site.address,
            sampling=enabled,
            budget=BUDGET,
            interrupt=interrupt,
        )
        start = time.monotonic()
        try:
            process = subprocess.run(
                [sys.executable, "-IB", str(WORKER), str(app), str(HERE)],
                input=canonical(data),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=True,
                cwd=folder,
                env=env,
                timeout=225,
            )
            task = parse(process.stdout)
        except (subprocess.SubprocessError, ValueError) as exc:
            task = dict(error=type(exc).__name__)
        return dict(
            events=site.events,
            elapsed_ms=round(1_000 * (time.monotonic() - start)),
            sampling=enabled,
            interrupt=interrupt,
            task=task,
        )


def score(raw, case):
    service = Schedule(case)
    requests = []
    failures = []
    for method, path, status in raw["events"]:
        if method != "GET" or status != 200 or service.get(path) is None:
            failures.append(path)
        elif path != "/":
            requests.append(path)
    supported = {}
    first = None
    for i, (path, changed) in enumerate(service.seen.items(), 1):
        rec = (case["after"] if changed else case)["gold"][path]
        if rec["match"]:
            supported[rec["name"]] = i
            first = first or i
    task = raw["task"]
    published = task.get("records", [])
    usage = task.get("usage") or {}
    return dict(
        distinct_reads=len(service.seen),
        gross_detail=len(requests),
        extra_requests=len(failures),
        supported=len(supported),
        first=first,
        returned=len(published),
        first_published_rank=min(
            (supported[n] for n in published if n in supported), default=None
        ),
        correct=len(set(published) & supported.keys()),
        missed=len(supported.keys() - set(published)),
        unsupported=len(set(published) - supported.keys()),
        duplicate=len(published) - len(set(published)),
        false_completion=task.get("complete") is True or task.get("outcome") == "verified_complete",
        changed=sum(service.seen.values()),
        reason=usage.get("reason", "no_study"),
        post_pilot=sum(i > BREAK for i in supported.values()),
    )


def load(source):
    if digest(source.read_bytes()) not in {COMMITTED, FOLLOWUP, THIRD}:
        raise ValueError("Changed browser population")
    return [json.loads(line) for line in source.read_bytes().splitlines()]


def run(source, dest, revision, *, interrupt=None, subset=None):
    cases = load(source)
    dest.mkdir(exist_ok=False, parents=True)
    todo = [
        (i, enabled)
        for i in (subset if subset is not None else range(len(cases)))
        for enabled in (False, True)
    ]
    Random(RULES["seed"]).shuffle(todo)
    with TemporaryDirectory() as tmp:
        app = Path(tmp)
        header = dict(
            app_tree=sandbox.checkout(app, revision),
            revision=revision,
            worker=digest(WORKER.read_bytes()),
            host=digest(Path(__file__).read_bytes()),
            source=digest(source.read_bytes()),
            order=todo,
            budget=BUDGET,
            interrupt=interrupt,
        )
        (dest / "freeze.json").write_bytes(canonical(header))
        for pos, (i, enabled) in enumerate(todo):
            raw = measure(app, cases[i], enabled=enabled, interrupt=interrupt)
            raw["case"] = i
            (dest / f"{pos}.json").write_bytes(canonical(raw))
            print("observed", pos + 1, "of", len(todo), flush=True)


def report(source, dest):
    header = parse((dest / "freeze.json").read_bytes())
    cases = load(source)
    records = []
    for pos, (i, enabled) in enumerate(header["order"]):
        raw = parse((dest / f"{pos}.json").read_bytes())
        if (
            raw["case"] != i
            or raw["sampling"] != enabled
            or raw["interrupt"] != header["interrupt"]
            or header["source"] != digest(source.read_bytes())
            or header["worker"] != digest(WORKER.read_bytes())
            or header["budget"] != BUDGET
            or header["host"] != digest(Path(__file__).read_bytes())
        ):
            raise ValueError("Treatment mismatch")
        case = cases[i]
        records.append(
            {
                **score(raw, case),
                "case": i,
                "variant": case["variant"],
                "sampling": enabled,
                "elapsed_ms": raw["elapsed_ms"],
                "admitted": raw["task"].get("admission") == 201,
                "outcome": raw["task"].get("outcome"),
                "interrupted": bool(raw["task"].get("interruption")),
                "calls": raw["task"].get("requests"),
                "known": "state" in raw["task"],
            }
        )
    groups = []
    for v, b in sorted({(r["variant"], r["sampling"]) for r in records}):
        rows = [r for r in records if (r["variant"], r["sampling"]) == (v, b)]
        counts = (
            "admitted",
            "known",
            "distinct_reads",
            "gross_detail",
            "supported",
            "correct",
            "missed",
            "unsupported",
            "duplicate",
            "false_completion",
            "post_pilot",
            "extra_requests",
            "interrupted",
        )
        times = sorted(r["elapsed_ms"] for r in rows)
        groups.append(
            dict(
                variant=v,
                sampling=b,
                trials=len(rows),
                p50_ms=median(times),
                p95_ms=times[(95 * len(times) - 1) // 100],
                reasons=dict(Counter(r["reason"] for r in rows)),
                totals={key: sum(r[key] for r in rows) for key in counts},
            )
        )
    value = dict(header=header, groups=groups, trials=records)
    (dest / "summary.json").write_bytes(canonical(value))
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--interrupt", type=int)
    parser.add_argument("--subset", type=int, nargs="+")
    parser.add_argument("--replay", action="store_true")
    args = vars(parser.parse_args())
    if not args.pop("replay"):
        run(**args)
    print(report(args["source"], args["dest"])["groups"])
