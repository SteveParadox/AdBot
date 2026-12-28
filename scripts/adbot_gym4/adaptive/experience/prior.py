"""Isolated structural transfer at equal current review budgets.

This is a component comparison with independently verified registry
measurements. See history.py for short tasks, persistence and browser
publication. No source examples reach a later task.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import re
from statistics import mean
import time

from ..grade import RULES, interval
from . import audit
from . import experiment as e
from .outcomes import rank_stats, timing

ROLES = ("cold", "prior", "irrelevant")
CHARGE = 104  # Three sections of 24, 40 and 40. Each source group has eight.
SUPPORT = 24
CHANGES = 3


def measured(n):
    timing(n)
    return n


def permutation(order, n):
    if (
        type(order) is not list or len(order) != n
        or any(type(i) is not int for i in order)
        or sorted(order) != list(range(n))
    ):
        raise ValueError("Not a permutation")


def useful(labels, permutations):
    """Independently check both source probes before any later task."""
    half = len(labels) // 2
    if half % 2 or len(labels) != half * 2 or len(permutations) != 2:
        raise ValueError("Incomplete probe")
    gained = False
    for order, answers in zip(permutations, [labels[:half], labels[half:]], strict=True):
        if order is None or set(answers) != {"match", "nonmatch"}:
            return False
        permutation(order, half)
        new = [answers[i] for i in order]
        before = answers[:half // 2].count("match")
        after = new[:half // 2].count("match")
        if after < before or new.index("match") > answers.index("match"):
            return False
        gained |= after > before
    return gained


def monitor(preference, gold):
    """Replay a frozen order. Stop on the first unverified displacement."""
    permutation(preference, len(gold))
    pending = list(range(len(gold)))
    result = []
    actions = 0
    for i in preference:
        if actions == CHANGES:
            break
        displacement = pending[0] != i
        pending.remove(i)
        result.append(i)
        if displacement:
            actions += 1
            if gold[i] != "match":
                return result + pending, actions, True
    return result + pending, actions, False


def accepts(orders, truth):
    probes = useful(truth, orders[:2])
    if not probes or orders[2] is None:
        return False
    plan, _, _ = monitor(orders[2], truth)
    guided = [truth[i] for i in plan]
    before = [i for i, a in enumerate(truth) if a == "match"]
    after = [i for i, a in enumerate(guided) if a == "match"]
    return after != before and all(x <= y for x, y in zip(after, before, strict=True))


def options(i, role, goal, seed):
    return dict(job=audit.stamp([i, seed, role]), objective=goal,
                configuration=audit.stamp([role, seed, CHARGE, SUPPORT, CHANGES]))


def review(pipe, i, data):
    task, key = data["support", "inputs"], data["support", "keys"]
    shared = options(i, "source", task["objective"], 0)
    source = [r for r in task["records"] if r["partition"] == "acquisition"][:CHARGE]
    seen = set()
    for block in (source[:24], source[24:64], source[64:]):
        groups = {r["group"] for r in block}
        if groups & seen:
            raise ValueError("A related group spans two source probes")
        seen.update(groups)
    if len(source) != CHARGE:
        raise ValueError("Too few acquisition observations")
    start = time.perf_counter_ns()
    verified = [e.bind(shared, v) for v in e.costing(task, key, source, 1)]
    cost = time.perf_counter_ns() - start
    pipe.begin(dict(**shared, mode="source", charges=verified))
    shape, nominated, orders, elapsed = pipe.read()
    pipe.expect("end")
    if type(nominated) is not bool or shape is not None and not re.fullmatch("[0-9a-f]{64}", shape):
        raise ValueError("Unexpected review response")
    approved = False
    if shape:
        approved = accepts(orders, [y[1] for _, y in verified[SUPPORT:]])
    if nominated != approved or shape is None and orders:
        raise ValueError("Review mismatch")
    return dict(approved=approved, compatible=bool(shape), reads=CHARGE, verify_ns=cost, app_ns=measured(elapsed)), (
        shape if approved else None
    )


def consult(pipe, data, shared, acquired, decision):
    # Use only previously selected support, bounded like the browser strategy.
    prefix = acquired[:SUPPORT]
    pipe.begin(dict(**shared, mode="consult", charges=prefix, reviewed=decision))
    count, compatible, elapsed = pipe.read()
    if count != len(prefix) or type(compatible) is not bool or compatible and not decision:
        raise ValueError("Unbound transfer")
    rows = {}
    for view, clock in (("query", 7), ("shift", 9)):
        records = data[view, "inputs"]["records"]
        pipe.send([e.card(r, clock) for r in records])
        order, cost = pipe.read()
        ranked = order is not None
        if ranked and (not compatible or count < 4):
            raise ValueError("Advice outside review")
        if order is None:
            order = list(range(len(records)))
        permutation(order, len(records))
        rows[view] = dict(order=order, ranked=ranked, score_ns=measured(cost))
    pipe.expect("end")
    return dict(compatible=compatible, prepare_ns=measured(elapsed), views=rows)


def score(data, evidence, acquisition, report, n):
    """Independent adjudication is offline. Never send a monitoring outcome to the reader."""
    role_cost = (report or {}).get("reads", 0)
    work = (
        sum(x[2] + x[3] for x in acquisition[:n]) + evidence["prepare_ns"]
        + ((report["app_ns"] + report["verify_ns"]) if report else 0)
    )
    stats = {}
    for view in ("query", "shift"):
        entries, book = data[view, "inputs"], data[view, "keys"]
        base = data["support", "inputs"]
        if entries["id"] != base["id"] or entries["objective"] != base["objective"] or book["id"] != base["id"]:
            raise ValueError("Mixed cohorts")
        response = evidence["views"][view]
        ranked = response["ranked"]
        if ranked and (not report or not report["approved"] or not evidence["compatible"] or n < 4):
            raise ValueError("A prior without supporting history")
        truth = [
            item["label"]
            for record, item in zip(entries["records"], book["records"], strict=True)
            if record["id"] == item["id"]
        ]
        if len(truth) != len(entries["records"]):
            raise ValueError("Query mismatch")
        if not ranked and response["order"] != list(range(len(truth))):
            raise ValueError("Unreviewed displacement")
        order, changed, stopped = monitor(response["order"], truth)
        results = rank_stats(order, truth, None)
        results.pop("same")
        pending = list(range(len(order)))
        n_changes = 0
        miss = False
        for depth, index in enumerate(order, 1):
            if index != pending[0]:
                n_changes += 1
                miss |= truth[index] != "match"
            pending.remove(index)
            if str(depth) in results["at"]:
                results["at"][str(depth)].update(displaced=n_changes, adverse=miss)
        stats[view] = dict(
            ranked=ranked, eligible=evidence["compatible"], proposed=changed, adverse=stopped,
            setup_reads=n + role_cost, work_ns=work + response["score_ns"], **results,
        )
    return stats


def summary(rows):
    bins = defaultdict(list)
    for row in rows:
        for view, value in row["stats"].items():
            for depth, details in value["at"].items():
                bins[(row["role"], row["support"], view, depth)].append((row, value, details))

    def average(values):
        eligible = [v for v in values if v is not None]
        return mean(eligible) if eligible else None

    def entry(group, members):
        role, n, view, depth = group
        first = [v["first"] for _, v, _ in members if v["first"] is not None]
        ref = {(r["task"], r["seed"]): x["match"] for r, v, x in bins["cold", n, view, depth]}
        diffs, per_pair = [], defaultdict(list)
        for r, v, x in members:
            delta = x["match"] - ref[r["task"], r["seed"]]
            diffs.append(delta)
            per_pair[r["pair"]].append(delta)
        units = [mean(g) for g in per_pair.values()]
        rng = Random(RULES["seed"])
        samples = [sum(rng.choices(units, k=len(units))) / len(units) for _ in range(2000)]
        return dict(
            role=role, support=n, view=view, depth=int(depth), seeds=len(RULES["order_seeds"]),
            trials=len(members), pairs=len(units), signal=sum(v["ranked"] for _, v, _ in members),
            applicable=sum(v["eligible"] for _, v, _ in members),
            suggested=sum(x["displaced"] for _, _, x in members),
            adverse=sum(x["adverse"] for _, _, x in members),
            first_reads=average(first), with_positives=len(first),
            mean_reads=average(v["setup_reads"] + x["reads"] for _, v, x in members),
            mean_ms=average(v["work_ns"] / 1e6 for _, v, _ in members),
            known_hits=sum(x["match"] for _, _, x in members),
            unresolved=sum(x["unresolved"] for _, _, x in members),
            precision=average(x["precision"] for _, _, x in members),
            recall=average(x["recall"] for _, _, x in members),
            wins=sum(d > 0 for d in diffs), losses=sum(d < 0 for d in diffs),
            delta=mean(diffs), paired95=interval(samples) if len(units) >= 2 else None,
        )

    return [entry(g, v) for g, v in bins.items()]


def sources():
    return dict(e.fingerprints(), prior=sha256(Path(__file__).read_bytes()).hexdigest())


def execute(folder, path, revision, local):
    if local and folder.name != "phase6":
        raise ValueError("Development workers require the public phase six panel")
    streams, hashes = e.load(folder, e.DEFAULT)
    stats = audit.audit(folder)
    if stats["high_trigram_jaccard"]:
        raise ValueError("Overlapping partitions")
    tasks = streams["support", "inputs"]
    indices = {task["id"]: i for i, task in enumerate(tasks)}
    pairs = [(indices[t["prior"]], indices[t["irrelevant"]]) for t in tasks]
    if any(len({i, a, b}) != 3 or pairs[a][0] != i for i, (a, b) in enumerate(pairs)):
        raise ValueError("Prior identity or pairing mismatch")
    path.mkdir(exist_ok=False, parents=True)
    with e.broker(revision, local) as (pipe, runtime):
        header = dict(inputs=hashes, sources=sources(), runtime=runtime,
                      acquisition="mixed", seeds=RULES["order_seeds"], checks=RULES["checkpoints"])
        (path / "source.json").write_bytes(audit.encoded(header))
        readings = [review(pipe, i, e.packet(streams, i)) for i in range(len(tasks))]
        reviews = [record for record, _ in readings]
        (path / "studies.json").write_bytes(audit.encoded(reviews))
        print("reviewed", len(tasks), "eligible", sum(s["approved"] for s in reviews), flush=True)
        for i, task in enumerate(tasks):
            data = e.packet(streams, i)
            query = task["objective"]
            prior, irrelevant = pairs[i]
            rows = []
            for seed in RULES["order_seeds"]:
                shared = options(i, "current", query, seed)
                selected, spent = e.acquire(
                    pipe, task, data["support", "keys"], shared, seed, "mixed", max(header["checks"])
                )
                cells = []
                for n in header["checks"]:
                    arms = list(zip(ROLES, (None, prior, irrelevant), strict=True))
                    Random(seed + n + i).shuffle(arms)
                    checkpoint = {}
                    for role, which in arms:
                        decision = None if which is None else readings[which][1]
                        checkpoint[role] = consult(pipe, data, shared, selected[:n], decision)
                    cells.append(checkpoint)
                rows.append(dict(seed=seed, spent=spent, cells=cells))
            (path / f"{i}.json").write_bytes(audit.encoded(rows))
            print("task", i, "done", flush=True)
    files = ["source.json", "studies.json", *(f"{i}.json" for i in range(len(tasks)))]
    (path / "measurement.json").write_bytes(audit.encoded({
        name: sha256((path / name).read_bytes()).hexdigest() for name in files
    }))


def evaluate(folder, path, revision, local):
    if local and folder.name != "phase6":
        raise ValueError("Private panel")
    streams, hashes = e.load(folder, e.DEFAULT)
    tasks = streams["support", "inputs"]
    indices = {task["id"]: i for i, task in enumerate(tasks)}
    files = ["source.json", "studies.json", *(f"{i}.json" for i in range(len(tasks)))]
    if {name: sha256((path / name).read_bytes()).hexdigest() for name in files} != json.loads(
        (path / "measurement.json").read_bytes()
    ):
        raise ValueError("Changed measurement")
    header = json.loads((path / "source.json").read_bytes())
    meta = header["runtime"]
    if (
        header["sources"] != sources() or header["inputs"] != hashes or meta["revision"] != revision
        or (not local and ("isolation" in meta or meta["image"] != e.sandbox.IMAGE))
        or header["seeds"] != RULES["order_seeds"] or header["checks"] != RULES["checkpoints"]
    ):
        raise ValueError("Incompatible evaluation")
    reviews = json.loads((path / "studies.json").read_bytes())
    if len(reviews) != len(tasks) or any(r["reads"] != CHARGE or type(r["approved"]) is not bool for r in reviews):
        raise ValueError("Missing reviews")
    rows = []
    for i, task in enumerate(tasks):
        data = e.packet(streams, i)
        source, unrelated = indices[task["prior"]], indices[task["irrelevant"]]
        trials = json.loads((path / f"{i}.json").read_bytes())
        for seed, result in zip(RULES["order_seeds"], trials, strict=True):
            spent = result["spent"]
            if result["seed"] != seed or len(spent) != max(RULES["checkpoints"]):
                raise ValueError("Seed or charge mismatch")
            pool = [r for r in task["records"] if r["partition"] == "acquisition"]
            observed = []
            for index, mechanism, app_cost, verify_cost in spent:
                if type(index) is not int or not 0 <= index < len(pool) or e.mechanism("mixed", observed) != mechanism:
                    raise ValueError("Invalid support acquisition")
                receipt, = e.costing(task, data["support", "keys"], [pool.pop(index)], 1)
                observed.append(receipt[1][1])
                timing(app_cost)
                timing(verify_cost)
            for n, checkpoint in zip(RULES["checkpoints"], result["cells"], strict=True):
                for role, report in zip(ROLES, (None, reviews[source], reviews[unrelated]), strict=True):
                    rows.append(dict(
                        task=i, seed=seed, pair=min(i, source), role=role, support=n,
                        stats=score(data, checkpoint[role], spent, report, n),
                    ))
    (path / "summary.json").write_bytes(audit.encoded(dict(
        header=header, studies=reviews, summary=summary(rows), trials=rows,
    )))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("path", type=Path)
    cli.add_argument("revision")
    cli.add_argument("--local", action="store_true")
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    if not args.replay:
        execute(args.folder, args.path, args.revision, args.local)
    evaluate(args.folder, args.path, args.revision, args.local)
