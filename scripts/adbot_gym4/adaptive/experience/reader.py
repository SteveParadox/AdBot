"""Pipe adapter installed next to the checked-out application. No file or grader access."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time


def send(data):
    print(json.dumps(data, separators=(",", ":"), allow_nan=False), flush=True)


def receive():
    return json.loads(sys.stdin.buffer.readline(4 << 20))


def run():
    from app.agent.adaptive import learning as l
    from app.agent.adaptive.logic import fingerprint

    def cards(items):
        return [l.Card(*v) for v in items]

    def verify(c, receipt):
        digest, label, stamp, refs, seal = receipt
        expected = fingerprint([data["job"], goal, data["configuration"], receipt[:4]])
        if expected != seal:
            raise ValueError("A projected support observation changed")
        proof = l.Label(
            scope,
            digest,
            label,
            "deterministic",
            "checked-facts/v1",
            stamp,
            tuple(refs),
        )
        proof.validate(scope, c, stamp)
        return proof

    def section(replies):
        return [(c, verify(c, y)) for obs, y in replies for c in cards([obs])]

    data = receive()
    goal = data["objective"]
    scope = l.Cohort(
        "isolated", "session", data["job"], fingerprint(goal), data["configuration"]
    )
    if data["mode"] in {"source", "consult"}:
        from dataclasses import replace
        from app.agent.adaptive import transfer
        from app.agent.adaptive.requirements import compile_request

        start = time.perf_counter_ns()
        try:
            spec = compile_request(goal)
        except ValueError:
            # Admission failures belong in the denominator. The only
            # allowed fallback is to leave the inventory in direct order.
            spec = None
        if spec is not None:
            scope = replace(scope, evaluator=spec.identity)
        shape = transfer.structure(spec) if spec is not None else None
        pairs = section(data["charges"])
        if data["mode"] == "source":
            probes = []
            useful = False
            if shape:
                comparison = transfer.compare(scope, spec, pairs, now=2)
                k = comparison.anchors
                mid = k + (len(pairs) - k) // 2
                # Expose only permutations for the independent host to verify.
                for block in (pairs[k:mid], pairs[mid:], pairs[k:]):
                    pool = [c for c, _ in block]
                    probes.append(transfer.rank(scope, spec, shape, pairs[:k], pool, now=2))
                useful = comparison.useful
            send([shape, useful, probes, time.perf_counter_ns() - start])
            return
        # Never read a source example, label, weight, entity or similarity here.
        prior = data["reviewed"]
        send([len(pairs), bool(shape and prior == shape), time.perf_counter_ns() - start])
        for clock in (7, 9):
            pool = receive()
            t = time.perf_counter_ns()
            order = transfer.rank(scope, spec, prior, pairs, cards(pool), now=clock) if shape else None
            send([order, time.perf_counter_ns() - t])
        return

    if data["mode"] == "acquire":
        seen = []
        start = time.perf_counter_ns()
        pool = cards(data["cards"])
        for _ in range(data["reviews"]):
            pick = l.choose(
                scope, goal, pool, seen, policy=data["policy"], seed=data["seed"], now=2
            )
            candidate = pool.pop(pick.index)
            send([pick.index, pick.mechanism, time.perf_counter_ns() - start])
            receipt = receive()
            stamp = time.perf_counter_ns()
            seen.append((candidate, verify(candidate, receipt)))
            send(time.perf_counter_ns() - stamp)
            start = time.perf_counter_ns()
        send({"reviewed": len(seen)})
        return

    # Fresh process per checkpoint, with only its own authorized support prefix.
    start = time.perf_counter_ns()
    trial = {}
    for method in data["methods"]:
        t = time.perf_counter_ns()
        pairs = [] if method == "direct" else section(data["charges"])
        state = l.fit(scope, goal, pairs, now=2, method=method)
        trial[method] = state
        send([state.method, state.revision, time.perf_counter_ns() - t])
    if data["monitor"]:
        send("calibrate")
        cal = receive()
        t = time.perf_counter_ns()
        pairs = section(data["charges"])
        cal = section(cal)
        learner = l.fit(scope, goal, pairs, now=4, method="linear", calibration=cal)
        elapsed = time.perf_counter_ns() - t
        send("validate")
        val = receive()
        t = time.perf_counter_ns()
        val = section(val)
        monitor = learner.audit(scope, goal, val, now=6)
        trial["monitored"] = (
            learner
            if monitor.allowed and learner.calibrated
            else l.fit(scope, goal, [], now=6, method="direct")
        )
        send(
            dict(
                method=trial["monitored"].method,
                revision=trial["monitored"].revision,
                calibrated_revision=learner.revision,
                elapsed=elapsed + time.perf_counter_ns() - t,
                calibration=learner.calibrated,
                reason=monitor.reason if learner.calibrated else "uncalibrated",
                brier=monitor.brier,
                concordance=monitor.concordance,
            )
        )
    send({"frozen": len(trial), "wall": time.perf_counter_ns() - start})
    for now in (7, 9):
        payload = receive()
        output = {}
        for key, state in trial.items():
            t = time.perf_counter_ns()
            query = cards(payload)
            order = state.order(scope, goal, query, now=now)
            output[key] = [order, time.perf_counter_ns() - t]
        send(output)


def main():
    # A clean broker forks *before* receiving any task inputs. No sibling sees a
    # previous arm, a later acquisition, calibration answers or query results.
    sys.path.insert(0, str(Path(__file__).parent))
    if len(sys.argv) == 2:
        sys.path.insert(0, sys.argv[1])
    from app.agent.adaptive import learning  # noqa: F401

    while True:
        cmd = sys.stdin.buffer.readline(32)
        if cmd == b"" or cmd == b"done\n":
            break
        if cmd != b"begin\n":
            raise ValueError("Invalid experiment")
        pid = os.fork()
        if not pid:
            send("ready")
            run()
            os._exit(0)
        if os.waitpid(pid, 0)[1]:
            raise RuntimeError("Measurement failure")
        send("end")


if __name__ == "__main__":
    main()
