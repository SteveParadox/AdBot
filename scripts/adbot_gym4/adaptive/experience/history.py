"""Cold versus reviewed order, with the historical work charged in full."""

import argparse
from collections import Counter
from pathlib import Path
import os
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from ... import sandbox
from ..lab import Site, serve
from ..trial import HERE, RULES, canonical, digest, parse
from .experiment import Pipe

PANEL = "6814c0c553412683481c2fa41c62c7ea0bf4136c85db81e9ad3e7823630d7e3a"
SECOND = "961ef1c68a0a9079bdb2823362bef4044c1c5aed3c1ee17a438419cc9dc89033"
THIRD = "040897d4fce4cddc3aca1d8ed8c1f805aa44b47ae61f8b84868bb5d64cd370c9"
FOURTH = "658bb0aa2298d5c460be0db1f3b1b4ba18474cb3ac82ea02adb66ab1368aae9b"
FIFTH = "cf85b3e61b96a5aaa22009b4af8f07b5f5e55ba0b3468df0dc2cadb909370d63"
WORKER = Path(__file__).with_name("history_worker.py")
INDEX = "/catalog"
LIMIT = 6
PRIOR = 14


def verify(case, task, events, prior):
    reads = []
    correct = set()
    extras = 0
    eligible = {v["name"]: p for p, v in case["gold"].items() if v["match"]}
    for verb, path, status in events:
        if verb != "GET" or status != 200 or path != INDEX and path not in case["details"]:
            extras += 1
        else:
            reads.append(path)
    proposed = task.get("records", [])
    for name, citations in proposed:
        path = eligible.get(name)
        if (
            path in reads and [name, path] in citations and [name, INDEX] in citations
            and all(c in ([name, path], [name, INDEX]) for c in citations)
        ):
            correct.add(name)
    advertised = (
        task.get("status") == "completed" or task.get("complete") is True
        or task.get("outcome") == "verified_complete"
    )
    required = len(eligible) if prior else 3
    valid = (
        len(correct) == len(proposed) == required and not extras
        and task.get("pages") == len(reads) <= (PRIOR if prior else LIMIT)
        and len(set(reads)) == len(reads) and INDEX in reads
        and (not prior or set(reads) == set(case["details"]) | {INDEX})
    )
    done = (
        valid and task.get("status") == "completed" and task.get("complete") is True
        and task.get("outcome") == "verified_complete"
    )
    return dict(
        admitted=task.get("admission") == 201, steps=task.get("steps", 0), reads=len(reads),
        distinct=len(set(reads)), complete=done, false_completion=advertised and not done, invalid_requests=extras,
        supported=len(correct), unsupported=len(proposed) - len(correct), duplicate=len(proposed) - len({x[0] for x in proposed}),
        calls=task.get("requests"), tokens=task.get("tokens"), ms=task.get("ms"),
    )


def prepare(case):
    return {INDEX: case["html"], **case["details"]}


def measure(app, pair, warm, browser):
    start = time.monotonic()
    env = {k: os.environ[k] for k in ("PATH", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
                                      "LANG", "LD_LIBRARY_PATH") if k in os.environ}
    with TemporaryDirectory() as temp, serve(Site()) as site:
        active = pair["current"]
        with subprocess.Popen(
            [sys.executable, "-IB", str(WORKER), str(app), str(HERE)], env=dict(env, HOME=temp), cwd=temp,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                pipe = Pipe(proc)
                source = pair["source"] if warm else None
                if source:
                    site.pages = prepare(source)
                pipe.send(dict(address=site.address + INDEX, browser=browser,
                               prior=source and dict(objective=source["objective"], mode="record", limit=PRIOR)))
                previous = None
                if warm:
                    previous = pipe.read()
                    previous["events"] = list(site.events)
                    approval = previous["review"] and verify(source, previous["task"], site.events, True)["complete"]
                    pipe.send(approval)
                    previous["response"] = pipe.read()
                else:
                    pipe.expect("ready")
                site.events.clear()
                site.pages = prepare(active)
                pipe.send(dict(objective=active["objective"], mode="consult", limit=LIMIT))
                current = pipe.read()
                if proc.wait(timeout=15):
                    raise RuntimeError("Worker failed")
                return dict(prior=previous, current=current, events=site.events,
                            total_ms=round(1000 * (time.monotonic() - start)))
            finally:
                if proc.poll() is None:
                    proc.kill()


def schedule(source, browser):
    content = source.read_bytes()
    identity = digest(content)
    if identity not in (PANEL, SECOND, THIRD, FOURTH, FIFTH):
        raise ValueError("Unrecognized pair collection")
    tasks = [parse(line) for line in content.splitlines()]
    order = [[i, warm] for i in range(len(tasks)) for warm in (False, True)]
    Random(RULES["seed"]).shuffle(order)
    header = dict(panel=identity, order=order, budget=LIMIT, prior_limit=PRIOR, browser=browser, hashes={
        x.name: digest(x.read_bytes()) for x in (Path(__file__), HERE / "lab.py", WORKER, HERE / "experience/experiment.py")
    })
    return tasks, header


def run(source, output, sha, browser):
    tasks, header = schedule(source, browser)
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as temp:
        app = Path(temp)
        header.update(revision=sha, app_tree=sandbox.checkout(app, sha))
        (output / "freeze.json").write_bytes(canonical(header))
        for pos, (i, warm) in enumerate(header["order"]):
            trial = measure(app, tasks[i], warm, browser)
            (output / f"{pos}.json").write_bytes(canonical(dict(trial, index=i, warm=warm)))
            print(f"{pos + 1}/{len(header['order'])}", flush=True)


def score(source, header, trials):
    tasks, expected = schedule(source, header["browser"])
    if {k: header[k] for k in expected} != expected:
        raise ValueError("Schedule or evaluator changed")
    result = []
    for (i, warm), trial in zip(expected["order"], trials, strict=True):
        pair = tasks[i]
        if trial["index"] != i or trial["warm"] is not warm or bool(trial["prior"]) != warm:
            raise ValueError("Mixed treatments")
        current = trial["current"]
        prior = trial["prior"]
        study = (current.get("learning") or {}).get("experience") or {}
        earlier = verify(pair["source"], prior["task"], prior["events"], True) if prior else {}
        verdict = verify(pair["current"], current, trial["events"], False)
        approved = bool(prior and prior["response"]["approval"] == 200)
        if approved and not (earlier["complete"] and prior["review"]):
            raise ValueError("Approval outside policy")
        result.append(dict(
            design=i, group=pair["group"], warm=warm, earlier=earlier,
            approved=approved, reason=study.get("reason"), suggested=study.get("suggested", 0),
            all_ms=trial["total_ms"], all_reads=earlier.get("reads", 0) + verdict["reads"], **verdict,
        ))
    groups = []
    for warm in (False, True):
        arm = [r for r in result if r["warm"] == warm]
        groups.append(dict(
            warm=warm, trials=len(arm), reasons=dict(Counter(r["reason"] or "no_data" for r in arm)),
            totals={key: sum(r[key] for r in arm) for key in (
                "admitted", "reads", "complete", "supported", "unsupported", "duplicate", "invalid_requests",
                "false_completion", "all_reads", "approved", "suggested", "all_ms",
            )},
        ))
    return dict(groups=groups, observations=result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("revision")
    cli.add_argument("--browser", choices=("chromium", "firefox", "webkit"), default="chromium")
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    if not args.replay:
        run(args.source, args.output, args.revision, args.browser)
    header = parse((args.output / "freeze.json").read_bytes())
    if (header["revision"], header["browser"]) != (args.revision, args.browser):
        raise ValueError("Change of application version or browser")
    visits = [parse((args.output / f"{i}.json").read_bytes()) for i in range(len(header["order"]))]
    report = score(args.source, header, visits)
    print(report["groups"])
    (args.output / "summary.json").write_bytes(canonical(report))
