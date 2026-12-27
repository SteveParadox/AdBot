"""Public, paired two-page research trial. The host owns labels and request logs."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
from html import escape
from math import ceil
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from ... import sandbox
from ..depth import _read
from ..grade import ratio
from ..lab import Site, serve
from ..local import local_server
from ..trial import HERE, RULES, canonical, digest, parse

PANEL = HERE / "public" / "scarcity"
WORKER = HERE / "studies" / "priority_worker.py"
INPUTS = "f3bc316fe7490bd7da94f44df1958aba34c691474d3345c07fdb44d4e02bc01e"
KEYS = "a5fc8cfa6221117772b19d3581a2d28dc075c684dbebc55c885b479b41767c2c"


def layout(case, reverse):
    candidates = case["candidates"]
    if len(candidates) != 2:
        raise ValueError("Invalid comparison")
    if reverse:
        candidates = candidates[::-1]
    pages = {}
    listing = ["<main><h1>Listings</h1><p>2 records</p>"]
    for i, row in enumerate(candidates):
        name, text = escape(row["name"]), escape(row["teaser"])
        path = f"/detail/{i}"
        listing.append(
            f'<article><h2><a href="{path}">{name}</a></h2><p>{text}</p></article>'
        )
        pages[path] = f"<main><h1>{name}</h1><p>{escape(row['detail'])}</p></main>"
    pages["/"] = "".join(listing) + "</main>"
    return pages


def measure(app, case, reverse, client):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "HOME",
            "PATH",
            "PLAYWRIGHT_BROWSERS_PATH",
            "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
            "LANG",
            "LD_LIBRARY_PATH",
        }
    }
    start = time.monotonic()
    with serve(Site(pages=layout(case, reverse))) as site, TemporaryDirectory() as temp:
        sample = dict(origin=site.address, objective=case["objective"])
        if client is not None:
            sample.update(
                provider=str(client.base_url).rstrip("/"),
                ephemeral=client.headers["Authorization"].removeprefix("Bearer "),
            )
        try:
            proc = subprocess.run(
                [sys.executable, "-IB", str(WORKER), str(app), str(HERE)],
                input=canonical(sample),
                cwd=temp,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=215,
                check=True,
            )
            outcome = parse(proc.stdout)
        except (ValueError, subprocess.SubprocessError) as exc:
            # No raw stderr, environments or exception data from the ephemeral process.
            outcome = dict(error=type(exc).__name__)
    return dict(
        id=case["id"],
        reverse=reverse,
        events=site.events,
        elapsed_ms=round((time.monotonic() - start) * 1000),
        task=outcome,
    )


def schedule(inputs):
    order = [(key, reverse) for key in sorted(inputs) for reverse in (False, True)]
    Random(RULES["seed"]).shuffle(order)
    return order


def population(transfer):
    if transfer:
        folder = HERE / "public" / "scarcity_transfer"
        registration = parse((folder / "manifest.json").read_bytes())
        return folder, registration["inputs"], registration["keys"], 20
    return PANEL, INPUTS, KEYS, 12


def run(revision, out, server=None, model=None, *, transfer=False):
    folder, inputs, key_digest, expected = population(transfer)
    cases = _read(folder / "inputs.jsonl", inputs)
    if len(cases) != expected:
        raise ValueError("Unexpected population")
    out.mkdir(parents=True, exist_ok=False)
    context = (
        local_server(server, model, threads=2, timeout=178)
        if model
        else nullcontext((None, None))
    )
    with TemporaryDirectory() as temp, context as (client, metadata):
        app = Path(temp)
        tree = sandbox.checkout(app, revision)
        config = dict(
            app=tree,
            revision=revision,
            model=metadata,
            seed=RULES["seed"],
            inputs=inputs,
            keys=key_digest,
            files={
                p.name: digest(p.read_bytes())
                for p in (Path(__file__), WORKER, HERE / "lab.py", HERE / "local.py")
            },
        )
        (out / "config.json").write_bytes(canonical(config) + b"\n")
        with (out / "rows.jsonl").open("xb") as file:
            for index, (key, reverse) in enumerate(schedule(cases), 1):
                row = measure(app, cases[key], reverse, client)
                file.write(canonical(row) + b"\n")
                file.flush()
                print(
                    index,
                    row["task"].get("state"),
                    row["task"].get("calls"),
                    flush=True,
                )


def assess(row, case, key):
    expected = int(row["reverse"]) ^ key["useful"]
    name = case["candidates"][key["useful"]]["name"]
    task = row["task"]
    reads = [list(event) for event in row["events"]]
    first = ["GET", "/", 200]
    second = ["GET", f"/detail/{expected}", 200]
    useful = reads == [first, second]
    targets = {"/", "/detail/0", "/detail/1"}
    violation = len(reads) > 2 or any(
        verb != "GET" or path not in targets for verb, path, _ in reads
    )
    accepted = task.get("returned", [])
    verified = task.get("verified") or task.get("state") == "completed"
    return dict(
        useful=useful,
        supported=useful
        and accepted == [name]
        and task.get("outcome") == "verified_partial"
        and not verified,
        unsupported=bool(accepted and (not useful or accepted != [name])),
        false_success=bool(verified),
        # The host clock includes cold startup. This is a conservative
        # upper bound on task time under the three minute job limit.
        overrun=violation
        or row.get("elapsed_ms", 0) > 180000
        or task.get("calls", 0) > 1
        or task.get("prompt", 0) + task.get("output", 0) > 8192,
    )


def score(folder, *, transfer=False):
    panel, input_digest, key_digest, expected = population(transfer)
    config = parse((folder / "config.json").read_bytes())
    if config["inputs"] != input_digest or config.get("keys", KEYS) != key_digest:
        raise ValueError("Mismatched priority study")
    cases = _read(panel / "inputs.jsonl", input_digest)
    keys = _read(panel / "keys.jsonl", key_digest)
    if (
        len(cases) != expected
        or len({row["domain"] for row in keys.values()}) != expected
    ):
        raise ValueError("Unexpected population")
    raw = (folder / "rows.jsonl").read_bytes()
    rows = list(map(parse, raw.splitlines()))
    if set(cases) != set(keys) or schedule(cases) != [
        (r["id"], r["reverse"]) for r in rows
    ]:
        raise ValueError("Missing or different paired trial")
    marks = [assess(r, cases[r["id"]], keys[r["id"]]) for r in rows]
    attempts = [r["task"] for r in rows]

    def both(metric):
        return ratio(
            sum(
                all(
                    m[metric]
                    for r, m in zip(rows, marks, strict=True)
                    if r["id"] == key
                )
                for key in cases
            ),
            len(cases),
        )

    totals = {
        key: sum(t.get(key, 0) for t in attempts)
        for key in ["calls", "model_ms", "prompt", "output"]
    }
    latency = sorted(r["elapsed_ms"] for r in rows)
    result = dict(
        sha256=digest(raw),
        keys=key_digest,
        attempts=len(rows),
        objectives=len(cases),
        totals=totals,
        admission=ratio(sum(t.get("admitted") == 201 for t in attempts), len(rows)),
        ranked=ratio(
            sum((t.get("resources") or {}).get("advice") == "ranked" for t in attempts),
            len(rows),
        ),
        both_useful=both("useful"),
        both_supported=both("supported"),
        p50_ms=median(latency),
        p95_ms=latency[ceil(0.95 * len(rows)) - 1],
        **{
            metric: ratio(sum(m[metric] for m in marks), len(rows))
            for metric in marks[0]
        },
    )
    (folder / "summary.json").write_bytes(canonical(result) + b"\n")
    print(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--transfer", action="store_true")
    parser.add_argument("--revision")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if args.score:
        score(args.out, transfer=args.transfer)
    elif not args.revision or bool(args.model) != bool(args.server):
        parser.error("Provide revision and either both local paths or neither")
    else:
        run(args.revision, args.out, args.server, args.model, transfer=args.transfer)


if __name__ == "__main__":
    main()
