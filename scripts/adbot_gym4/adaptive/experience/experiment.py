"""Select, freeze and rank against a custodian's ordered support stream.

The process that loads records and verifies their facts never imports the
candidate. Support, validation and final outcomes are separate channels.
"""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json
import os
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import uuid

from ... import sandbox
from ..grade import RULES
from . import audit

HERE = Path(__file__).parent
DEFAULT = HERE / "manifest.json"
CHECKS = ("calibration", "validation")
DEPTHS = (3, 10, 25)


class Pipe:
    def __init__(self, child):
        self.child = child
        self.remaining = b""
        os.set_blocking(child.stdin.fileno(), False)

    def send(self, data):
        content = data if isinstance(data, bytes) else audit.encoded(data)
        if len(content) >= 4 << 20:
            raise ValueError("Application packet is too large")
        until = time.monotonic() + 60
        buf = memoryview(content + b"\n")
        handle = self.child.stdin.fileno()
        while buf:
            remaining = until - time.monotonic()
            if remaining <= 0 or not select.select([], [handle], [], remaining)[1]:
                raise TimeoutError("Application stopped accepting observations")
            try:
                buf = buf[os.write(handle, buf) :]
            except BlockingIOError:
                continue

    def read(self):
        deadline = time.monotonic() + 60
        while b"\n" not in self.remaining:
            if (
                len(self.remaining) > 65536
                or not select.select(
                    [self.child.stdout], [], [], max(deadline - time.monotonic(), 0)
                )[0]
            ):
                raise TimeoutError("Unresponsive application")
            add = os.read(self.child.stdout.fileno(), 65536)
            if not add:
                raise RuntimeError("Missing worker response")
            self.remaining += add
        data, self.remaining = self.remaining.split(b"\n", 1)
        if len(data) > 65536:
            raise ValueError("Oversize worker response")
        return json.loads(data)

    def expect(self, message):
        if self.read() != message:
            raise RuntimeError("Out of sequence response")

    def begin(self, data):
        self.send(b"begin")
        self.expect("ready")
        self.send(data)


@contextmanager
def broker(sha, local):
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        app = folder / "submission"
        env = {
            "HOME": temp,
            "PATH": os.defpath + ":/usr/local/bin",
            "HF_HUB_OFFLINE": "1",
        }
        name = "reading-" + uuid.uuid4().hex
        if local:
            tree = sandbox.checkout(app, sha)
            metadata = dict(revision=sha, app_tree=tree, isolation="development")
            cmd = [sys.executable, "-IB", str(app / "reader.py")]
        else:
            metadata = sandbox.stage(folder, sha, None)
            cmd = sandbox.command(folder, name, False)[:-2] + [
                "/submission/reader.py",
                "/libs",
            ]
        metadata["reader"] = sandbox._copy(HERE / "reader.py", app / "reader.py").hex()
        with subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, cwd=temp
        ) as proc:
            pipe = Pipe(proc)
            try:
                yield pipe, metadata
                pipe.send(b"done")
                if proc.wait(timeout=15) != 0:
                    raise RuntimeError("Worker aborted")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    if not local:
                        subprocess.run(
                            [
                                *sandbox.DOCKER,
                                "--config",
                                str(folder / "empty"),
                                "rm",
                                "-f",
                                name,
                            ],
                            env=env,
                            cwd=temp,
                            timeout=30,
                            check=False,
                        )


def card(row, clock):
    (snippet,) = row["passages"]
    # The group fixes both the presentation and source in this fixture.
    return [
        row["entity"],
        snippet["source"],
        row["group"],
        row["group"],
        snippet["text"],
        clock,
    ]


def checked(task, row, key, details, clock):
    if task["id"] != key["id"] or clock not in (1, 3, 5):
        raise ValueError("Wrong registry or role")
    required = {1: "acquisition", 3: "calibration", 5: "validation"}[clock]
    if row["partition"] != required or row["id"] != details["id"]:
        raise ValueError("Support authorization mismatch")
    status = audit.verify_label(task, row, key["requirements"], details)
    if status not in ("match", "nonmatch"):
        raise ValueError("Unresolved training record")
    obs = card(row, clock)
    reference = sha256(
        json.dumps(obs, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    return [obs, [reference, status, clock + 1, [details["receipt"]]]]


def load(folder, manifest):
    if not __debug__:
        raise ValueError("Turn Python assertion checking on")
    hashes = json.loads(manifest.read_text())
    by_split, commitments = {}, {}
    for view in audit.VIEWS:
        for which in ("inputs", "keys"):
            name = f"{view}.{which}.jsonl"
            if folder.name in ("smoke", "phase5", "phase6"):
                expected = hashes["public"][f"{folder.name}/{name}"]
            else:
                expected = hashes["sealed"][f"final/{name}"]["sha256"]
            p = folder / name
            if sha256(p.read_bytes()).hexdigest() != expected:
                raise ValueError("Registry commitment mismatch")
            commitments[name] = expected
            by_split[view, which] = audit.read_jsonl(p)
    return by_split, commitments


def packet(by_split, task):
    return {k: rows[task] for k, rows in by_split.items()}


def costing(task, key, items, clock):
    lookup = {r["id"]: r for r in key["records"]}
    return [checked(task, row, key, lookup[row["id"]], clock) for row in items]


def bind(shared, verified):
    obs, receipt = verified
    context = [shared["job"], shared["objective"], shared["configuration"], receipt]
    binding = sha256(
        json.dumps(
            context, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    return [obs, [*receipt, binding]]


def mechanism(policy, observed):
    """Independently check the pre-registered strategy, including cold starts."""
    if policy not in RULES["acquisition"]:
        raise ValueError("Unknown acquisition policy")
    if not observed:
        return "random"
    if policy == "mixed":
        schedule = (
            "random",
            "diversity",
            "positive",
            "negative",
            "uncertainty",
            "disagreement",
        )
        policy = schedule[len(observed) % len(schedule)]
    if policy in {"uncertainty", "disagreement"} and len(set(observed)) < 2:
        return "diversity"
    return policy


def acquire(worker, task, key, shared, seed, policy, n):
    if shared["objective"] != task["objective"]:
        raise ValueError("Unbound goal")
    pool = [r for r in task["records"] if r["partition"] == "acquisition"]
    acquired, spent = [], []
    worker.begin(
        dict(
            **shared,
            mode="acquire",
            seed=seed,
            policy=policy,
            reviews=n,
            cards=[card(r, 1) for r in pool],
        )
    )
    for _ in range(n):
        idx, mode, elapsed = worker.read()
        if (
            type(idx) is not int
            or not 0 <= idx < len(pool)
            or mode != mechanism(policy, [y[1] for _, y in acquired])
            or type(elapsed) is not int
            or elapsed < 0
        ):
            raise ValueError("Invalid application selection")
        row = pool.pop(idx)
        start = time.perf_counter_ns()
        (verified,) = costing(task, key, [row], 1)
        verified = bind(shared, verified)
        cost = time.perf_counter_ns() - start
        worker.send(verified[1])
        receipt_time = worker.read()
        if type(receipt_time) is not int or receipt_time < 0:
            raise ValueError("Invalid reading time")
        acquired.append(verified)
        spent.append([idx, mode, elapsed + receipt_time, cost])
    worker.expect({"reviewed": n})
    worker.expect("end")
    return acquired, spent


def section(worker, task, key, clock, name, shared):
    if shared["objective"] != task["objective"]:
        raise ValueError("Unbound review")
    worker.expect("calibrate" if name == "calibration" else "validate")
    start = time.perf_counter_ns()
    labels = costing(
        task, key, [r for r in task["records"] if r["partition"] == name], clock
    )
    message = [bind(shared, row) for row in labels]
    cost = time.perf_counter_ns() - start
    worker.send(message)
    return [len(labels), cost, audit.stamp(labels)]


def snapshot(worker, data, shared, acquired):
    task, key = data["support", "inputs"], data["support", "keys"]
    if shared["objective"] != task["objective"]:
        raise ValueError("Unbound checkpoint")
    balance = Counter(y[1] for _, y in acquired)
    monitor = len(balance) == 2
    methods = RULES["fit"]
    worker.begin(
        dict(**shared, mode="rank", charges=acquired, methods=methods, monitor=monitor)
    )
    states = {}
    for method in methods:
        effective, revision, elapsed = worker.read()
        if effective not in (method, "direct"):
            raise ValueError("Unexpected task model")
        states[method] = dict(method=effective, revision=revision, elapsed=elapsed)
    charges = {}
    if monitor:
        for clock, part in zip((3, 5), CHECKS, strict=True):
            charges[part] = section(worker, task, key, clock, part, shared)
        states["monitored"] = worker.read()
    if worker.read()["frozen"] != len(states):
        raise ValueError("Unfrozen methods")
    reply = {}
    for clock, view in ((7, "query"), (9, "shift")):
        target = data[view, "inputs"]
        if target["id"] != task["id"] or target["objective"] != task["objective"]:
            raise ValueError("Wrong task stream")
        cards = [card(r, clock) for r in target["records"]]
        worker.send(cards)
        raw = worker.read()
        if states.keys() != raw.keys():
            raise ValueError("Missing task ranks")
        for order, elapsed in raw.values():
            if (
                any(type(i) is not int for i in order)
                or sorted(order) != list(range(len(cards)))
                or type(elapsed) is not int
                or elapsed < 0
            ):
                raise ValueError("Lost candidates")
        reply[view] = raw
    worker.expect("end")
    if not monitor:
        states["monitored"] = {**states["direct"], "reason": "no_class_contrast"}
        for ranks in reply.values():
            ranks["monitored"] = ranks["direct"]
    return dict(
        count=len(acquired),
        balance=dict(balance),
        states=states,
        charges=charges,
        ranks=reply,
    )


def fingerprints():
    return {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in (
            HERE / "experiment.py",
            HERE / "reader.py",
            HERE / "audit.py",
            HERE / "outcomes.py",
            HERE.parent / "grade.py",
            HERE.parent / "protocol.json",
            Path(sandbox.__file__),
            DEFAULT,
        )
    }


def measurements(out):
    return {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in [out / "source.json", *sorted(out.glob("*.json.gz"))]
    }


def study(folder, out, revision, *, local, manifest=DEFAULT, indices=None):
    if local and folder.name not in ("smoke", "phase5", "phase6"):
        raise ValueError("Use isolated execution for independent work")
    streams, hashes = load(folder, manifest)
    checksums = audit.audit(folder)
    if checksums["high_trigram_jaccard"] and folder.name != "smoke":
        raise ValueError("Cross-partition near duplicates")
    out.mkdir(exist_ok=False, parents=True)
    checks = RULES["checkpoints"]
    if folder.name == "smoke":
        checks = checks[:3]
    chosen = (
        indices if indices is not None else range(len(streams["support", "inputs"]))
    )
    with broker(revision, local) as (worker, metadata):
        sources = fingerprints()
        header = dict(hashes=hashes, sources=sources, metadata=metadata, checks=checks)
        (out / "source.json").write_bytes(audit.encoded(header))
        for i in chosen:
            data = packet(streams, i)
            task, key = data["support", "inputs"], data["support", "keys"]
            start = time.monotonic()
            rows = []
            for policy in RULES["acquisition"]:
                for seed in RULES["order_seeds"]:
                    shared = dict(
                        objective=task["objective"],
                        configuration=audit.stamp([seed, policy, RULES["fit"]]),
                        job=audit.stamp([i, seed, policy]),
                    )
                    selected, spent = acquire(
                        worker, task, key, shared, seed, policy, max(checks)
                    )
                    runs = [
                        snapshot(worker, data, shared, selected[:n]) for n in checks
                    ]
                    rows.append(dict(policy=policy, seed=seed, spent=spent, runs=runs))
            content = audit.encoded(dict(subject=i, rows=rows))
            (out / f"{i}.json.gz").write_bytes(
                gzip.compress(content, compresslevel=6, mtime=0)
            )
            print("task", i, "seconds", round(time.monotonic() - start, 3), flush=True)
    (out / "measurement.json").write_bytes(audit.encoded(measurements(out)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--indices", type=int, nargs="+")
    study(**vars(parser.parse_args()))
