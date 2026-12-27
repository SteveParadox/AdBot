"""Host-side recall, errors, paired losses and work accounting for reading order."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, median
import argparse
import gzip
import json
import re

from ..grade import RULES, interval, rate
from . import audit, experiment


def rank_stats(order, gold, reference):
    if (
        any(type(i) is not int for i in order)
        or sorted(order) != list(range(len(gold)))
        or set(gold) - {"match", "nonmatch", "unknown"}
    ):
        raise ValueError("Incomplete ranking")
    hits = [i + 1 for i, index in enumerate(order) if gold[index] == "match"]
    positional = [gold[i] for i in order]
    stats = {}
    for k in experiment.DEPTHS:
        viewed = positional[:k]
        tp = viewed.count("match")
        stats[str(k)] = dict(
            reads=len(viewed),
            match=tp,
            unresolved=viewed.count("unknown"),
            precision=rate(tp, len(viewed)),
            recall=rate(tp, len(hits)),
        )
    return dict(
        positives=len(hits),
        first=hits[0] if hits else None,
        same=hits[reference - 1] if reference else 0,
        at=stats,
    )


def timing(n):
    if type(n) is not int or n < 0:
        raise ValueError("Impossible resource measurement")


def validate_state(
    name, state, ranked, direct, contrast, *, linear=None, contrasted=None
):
    order, elapsed = ranked
    timing(elapsed)
    timing(state["elapsed"])
    actual = state.get("method")
    expected = name if contrast else "direct"
    if name == "monitored" and contrast:
        calibration = state.get("calibration")
        reason = state.get("reason")
        auc = state.get("concordance")
        brier = state.get("brier")

        def valid(x):
            return type(x) in (int, float) and 0 <= x <= 1

        if (
            type(calibration) is not bool
            or not re.fullmatch(r"[a-f0-9]{64}", state.get("calibrated_revision", ""))
            or (not valid(brier) if calibration else brier is not None)
            or (not valid(auc) if contrasted else auc is not None)
            or reason
            not in {
                "ranking_only",
                "no_class_contrast",
                "adverse_ordering",
                "uncalibrated",
            }
            or (reason == "uncalibrated") == calibration
            or calibration
            and (reason == "no_class_contrast") != (auc is None)
            or reason == "ranking_only"
            and (
                auc < 0.5
                or order != linear
                or state.get("revision") != state["calibrated_revision"]
            )
        ):
            raise ValueError("Invalid validation or calibration result")
        expected = "linear" if calibration and reason == "ranking_only" else "direct"
    elif name == "monitored" and state.get("reason") != "no_class_contrast":
        raise ValueError("An empty or single-class sample cannot fit a binary model")
    if (
        not re.fullmatch(r"[0-9a-f]{64}", state.get("revision", ""))
        or actual != expected
        or actual == "direct"
        and order != direct
        or any(type(i) is not int for i in order)
        or sorted(order) != list(range(len(direct)))
    ):
        raise ValueError("Invalid model revision or fallback")


def check_manifest(source, context, size, *, local):
    from ... import sandbox

    files = json.loads((source / "measurement.json").read_bytes())
    meta = context.get("metadata", {})
    if (
        files != experiment.measurements(source)
        or set(files) != {"source.json", *(f"{i}.json.gz" for i in range(size))}
        or json.loads((source / "source.json").read_bytes()) != context
        or not re.fullmatch("[a-f0-9]{40}", meta.get("revision", ""))
        or not re.fullmatch("[a-f0-9]{40}", meta.get("app_tree", ""))
        or context.get("sources") != experiment.fingerprints()
        or meta.get("reader") != context["sources"]["reader.py"]
        or not local
        and (meta.get("image") != sandbox.IMAGE or "isolation" in meta)
    ):
        raise ValueError("Unbound or changed measurements")


def rows_for(task, ctx, index, prior, source):
    subjects, key = task["support", "inputs"], task["support", "keys"]
    contrast = (
        len(
            {
                r["label"]
                for a, r in zip(subjects["records"], key["records"], strict=True)
                if a["partition"] == "validation"
            }
        )
        == 2
    )
    measurements = json.loads(
        gzip.decompress((source / f"{index}.json.gz").read_bytes())
    )
    expected = list(product(RULES["acquisition"], RULES["order_seeds"]))
    if (
        measurements["subject"] != index
        or [(r["policy"], r["seed"]) for r in measurements["rows"]] != expected
    ):
        raise ValueError("Missing arm or seed")
    baseline = {}
    views = ("query", "shift")
    labels = {}
    for view in views:
        inputs, book = task[view, "inputs"], task[view, "keys"]
        if (
            inputs["id"] != subjects["id"]
            or inputs["objective"] != subjects["objective"]
            or book["id"] != inputs["id"]
        ):
            raise ValueError("Task changed")
        labels[view] = [
            audit.verify_label(inputs, card, book["requirements"], item)
            for card, item in zip(inputs["records"], book["records"], strict=True)
        ]
    for measurement in measurements["rows"]:
        policy, seed = measurement["policy"], measurement["seed"]
        support = [r for r in subjects["records"] if r["partition"] == "acquisition"]
        seen, costs, mechanisms = [], [], []
        for slot, kind, elapsed, ns in measurement["spent"]:
            if type(slot) is not int or not 0 <= slot < len(support):
                raise ValueError("Repeated or out of bounds label")
            timing(elapsed)
            timing(ns)
            if kind != experiment.mechanism(policy, seen):
                raise ValueError("Incorrect acquisition mechanism")
            req = support.pop(slot)
            (pair,) = experiment.costing(subjects, key, [req], 1)
            seen.append(pair[1][1])
            costs.append(ns + elapsed)
            mechanisms.append(kind)
        if len(seen) != max(ctx["checks"]):
            raise ValueError("Different support budget")
        for run, n in zip(measurement["runs"], ctx["checks"], strict=True):
            if (
                run["count"] != n
                or run["balance"] != Counter(seen[:n])
                or set(run["states"]) != {*RULES["fit"], "monitored"}
                or bool(run["charges"]) != (len(run["balance"]) == 2)
            ):
                raise ValueError("Invalid checkpoint")
            for part, (count, cost, digest) in run["charges"].items():
                charged = experiment.costing(
                    subjects,
                    key,
                    [r for r in subjects["records"] if r["partition"] == part],
                    {"calibration": 3, "validation": 5}[part],
                )
                timing(cost)
                if (
                    type(count) is not int
                    or count != len(charged)
                    or digest != audit.stamp(charged)
                ):
                    raise ValueError("Unauthorized secondary observations")
            if run["charges"] and set(run["charges"]) != set(experiment.CHECKS):
                raise ValueError("Invalid secondary review budget")
            for view, truth in labels.items():
                orders = run["ranks"][view]
                if set(orders) != set(run["states"]):
                    raise ValueError("Dropped a method")
                vanilla = orders["direct"][0]
                if baseline.setdefault(view, vanilla) != vanilla:
                    raise ValueError("Support leaked into direct control")
                reference = sum(truth[k] == "match" for k in vanilla[:25])
                random_order = list(range(len(truth)))
                Random(seed).shuffle(random_order)
                # These nonadaptive orders are independent of acquisition and pay
                # no support costs. Emit one direct control per task and seed.
                if n == 0 and policy == RULES["acquisition"][0]:
                    for name, order in (
                        ("ordered", list(range(len(truth)))),
                        ("random", random_order),
                    ):
                        yield dict(
                            task=index,
                            pair=prior,
                            seed=seed,
                            policy="none",
                            method=name,
                            n=0,
                            view=view,
                            verify=0,
                            label_cost=0,
                            rank_cost=None,
                            active=False,
                            stats=rank_stats(order, truth, reference),
                        )
                for method, (order, cost) in orders.items():
                    validate_state(
                        method,
                        run["states"][method],
                        (order, cost),
                        vanilla,
                        len(run["balance"]) == 2,
                        linear=orders["linear"][0],
                        contrasted=contrast,
                    )
                    if method == "direct" and (n or policy != RULES["acquisition"][0]):
                        continue
                    state = run["states"][method]
                    extras = (
                        list(run["charges"].values()) if method == "monitored" else []
                    )
                    yield dict(
                        task=index,
                        pair=prior,
                        seed=seed,
                        policy="none" if method == "direct" else policy,
                        method=method,
                        n=n,
                        view=view,
                        active=state["method"] != "direct",
                        calibrated=bool(state.get("calibration")),
                        reason=state.get("reason"),
                        brier=state.get("brier"),
                        selected=mechanisms[:n],
                        positive_support=run["balance"].get("match", 0),
                        verify=n + sum(c for c, _, _ in extras),
                        rank_cost=cost + state["elapsed"],
                        label_cost=sum(costs[:n]) + sum(cost for _, cost, _ in extras),
                        stats=rank_stats(order, truth, reference),
                    )


def mean_or_null(values):
    usable = [x for x in values if x is not None]
    return round(mean(usable), 6) if usable else None


def paired(grouped):
    if len(grouped) < 2:
        return None
    rng = Random(RULES["seed"])
    effects = [(sum(items), len(items)) for items in grouped.values()]
    draws = []
    for _ in range(RULES["bootstrap"]):
        sample = rng.choices(effects, k=len(effects))
        draws.append(sum(x for x, _ in sample) / sum(n for _, n in sample))
    return [round(x, 6) for x in interval(draws)]


def summarize(rows, control):
    stats = [r["stats"] for r in rows]
    totals = defaultdict(list)
    for r in rows:
        totals[r["task"]].append(r)
    depths = {}
    by_task = []
    for k in map(str, experiment.DEPTHS):
        actual = [s["at"][k] for s in stats]
        pos = sum(s["positives"] for s in stats)
        tp, reads = sum(s["match"] for s in actual), sum(s["reads"] for s in actual)
        grouped = defaultdict(list)
        comparisons = Counter()
        for task, subset in totals.items():
            opportunities = subset[0]["stats"]["positives"]
            successes = sum(r["stats"]["at"][k]["match"] for r in subset)
            difference = successes - len(subset) * control[task]["at"][k]["match"]
            comparisons[
                "improved" if difference > 0 else "lost" if difference < 0 else "tied"
            ] += 1
            if opportunities:
                grouped[subset[0]["pair"]].append(
                    difference / (opportunities * len(subset))
                )
            if k == "25":
                by_task.append([task, opportunities, successes, difference])
        depths[k] = dict(
            found=tp,
            positives=pos,
            reads=reads,
            precision=rate(tp, reads),
            recall=rate(tp, pos),
            recall_task=mean_or_null(r["recall"] for r in actual),
            delta=sum(by for items in grouped.values() for by in items)
            / sum(map(len, grouped.values()))
            if grouped
            else None,
            delta95=paired(grouped),
            vs_direct=dict(comparisons),
            clusters=len(grouped),
            unresolved=sum(r["unresolved"] for r in actual),
        )
    comparable = [r for r in rows if control[r["task"]]["at"]["25"]["match"]]
    times = sorted(
        r["rank_cost"] + r["label_cost"] for r in rows if r["rank_cost"] is not None
    )
    return dict(
        totals=depths,
        tasks=len(totals),
        calibrated_repeats=sum(bool(r.get("calibrated")) for r in rows),
        brier_validation=mean_or_null(r.get("brier") for r in rows),
        decisions=dict(Counter(r["reason"] for r in rows if r.get("reason"))),
        acquisitions=dict(Counter(m for r in rows for m in r.get("selected", ()))),
        positive_support=sum(r.get("positive_support", 0) for r in rows),
        repeats=len(rows),
        with_positive=sum(bool(rs[0]["stats"]["positives"]) for rs in totals.values()),
        active_repeats=sum(r["active"] for r in rows),
        first=mean_or_null(s["first"] for s in stats),
        first_with_support=mean_or_null(
            r["stats"]["first"] + r["verify"] for r in rows if r["stats"]["positives"]
        ),
        matched_repeats=len(comparable),
        reads_to_same_count=mean_or_null(r["stats"]["same"] for r in comparable),
        total_same=mean_or_null(r["stats"]["same"] + r["verify"] for r in comparable),
        support_reads=sum(r["verify"] for r in rows),
        support_verifications=sum(r["verify"] for r in rows),
        median_cost_us=median(times) / 1000 if times else None,
        p95_cost_us=times[(95 * len(times) - 1) // 100] / 1000 if times else None,
        per_task=by_task,
    )


def report(folder, source):
    data, hashes = experiment.load(folder, experiment.DEFAULT)
    context = json.loads((source / "source.json").read_bytes())
    if hashes != context["hashes"] or context["checks"] != (
        RULES["checkpoints"][:3] if folder.name == "smoke" else RULES["checkpoints"]
    ):
        raise ValueError("Different data or checkpoint specification")
    tasks = data["support", "inputs"]
    check_manifest(
        source, context, len(tasks), local=folder.name in ("smoke", "phase5", "phase6")
    )
    from ... import sandbox

    meta = context["metadata"]
    if (
        sandbox.git("rev-parse", meta["revision"] + ":backend/app").decode().strip()
        != meta["app_tree"]
    ):
        raise ValueError("The application tree is not from the measured commit")
    indices = {c["id"]: i for i, c in enumerate(tasks)}
    if len(indices) != len(tasks):
        raise ValueError("Repeated task")
    groups = defaultdict(list)
    for i, case in enumerate(tasks):
        prior = min(indices[case["prior"]], i)
        for r in rows_for(experiment.packet(data, i), context, i, prior, source):
            groups[r["view"], r["method"], r["policy"], r["n"]].append(r)
    result = []
    prior = {}
    controls = {
        v: {r["task"]: r["stats"] for r in groups[v, "direct", "none", 0]}
        for v in ("query", "shift")
    }
    for (v, method, policy, n), samples in sorted(groups.items()):
        outcome = summarize(samples, controls[v])
        r = outcome["totals"]["25"]["recall_task"]
        cost = outcome["support_reads"] / outcome["repeats"]
        then, previous, last_cost = prior.get((v, method, policy), (0, r, 0))
        improvement = (
            rate(r - previous, n - then)
            if r is not None and previous is not None
            else None
        )
        result.append(
            dict(
                view=v,
                method=method,
                policy=policy,
                n=n,
                per_training_label=improvement,
                marginal=rate(r - previous, cost - last_cost)
                if r is not None and previous is not None
                else None,
                **outcome,
            )
        )
        prior[v, method, policy] = (n, r, cost)
    return dict(
        edition=RULES["edition"],
        source=sha256((source / "source.json").read_bytes()).hexdigest(),
        measurements=sha256((source / "measurement.json").read_bytes()).hexdigest(),
        tasks=len(tasks),
        seeds=RULES["order_seeds"],
        calls=0,
        rows=result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.write_bytes(audit.encoded(report(args.folder, args.source)))
