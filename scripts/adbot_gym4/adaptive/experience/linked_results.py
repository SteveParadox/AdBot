"""Paired per-design accounting for the linked reading schedules."""

from collections import Counter, defaultdict
from statistics import mean

from .outcomes import paired
from .reading import BREAK, BUDGET, load, report


def reviewed(source, dest):
    """Reject missing members, disjoint evidence or a changed treatment before aggregation."""
    evidence = report(source, dest)
    header = evidence["header"]
    cases = load(source)
    if (
        header["budget"] != BUDGET
        or header["interrupt"] is not None
        or len(cases) != 16
    ):
        raise ValueError("Required one full, uninterrupted population")
    order = header["order"]
    rows = evidence["trials"]
    if len(order) != len(rows) or len(rows) != 2 * len(cases):
        raise ValueError("Missing browser trials")
    grouped = defaultdict(dict)
    by_design = {}
    for i, row in enumerate(rows):
        n, enabled = order[i]
        if not 0 <= n < len(cases) or type(enabled) is not bool:
            raise ValueError("Invalid scheduled treatment")
        case = cases[n]
        key = (case["variant"], enabled)
        arm = grouped[case["domain"]]
        if (
            key in arm
            or case["variant"] not in ("stable", "shifted")
            or row["case"] != n
            or row["sampling"] != enabled
            or row["variant"] != key[0]
        ):
            raise ValueError("Unpaired or repeated treatment")
        if (
            row["gross_detail"] < row["distinct_reads"]
            or row["correct"] + row["missed"] != row["supported"]
        ):
            raise ValueError("Impossible result")
        if row["changed"] != (
            max(0, row["distinct_reads"] - BREAK) if key[0] == "shifted" else 0
        ):
            raise ValueError("The change was not applied on the scheduled request")
        first = by_design.setdefault(case["domain"], case)
        if any(
            first[field] != case[field]
            for field in ("html", "details", "gold", "objective")
        ):
            raise ValueError("The matched scenario differs before the intervention")
        arm[key] = row
    if len(grouped) != 8 or any(len(arm) != 4 for arm in grouped.values()):
        raise ValueError("Expected eight complete designs")
    outputs = []
    for variant in ("stable", "shifted"):
        pairs = [
            (arm[(variant, False)], arm[(variant, True)]) for arm in grouped.values()
        ]
        differences = [b["correct"] - a["correct"] for a, b in pairs]
        outputs.append(
            dict(
                variant=variant,
                pairs=len(pairs),
                absolute_yield_change=sum(differences),
                mean_yield_change=mean(differences),
                interval=paired({i: [d] for i, d in enumerate(differences)}),
                changes=dict(
                    Counter(
                        "gain" if d > 0 else "loss" if d < 0 else "tie"
                        for d in differences
                    )
                ),
                post_change_observed_positives=[
                    sum(p[j]["post_pilot"] for p in pairs) for j in (0, 1)
                ],
                applied=[b["case"] for _, b in pairs if b["reason"] == "expected_gain"],
                stopped=[
                    b["case"] for _, b in pairs if b["reason"] == "adverse_ordering"
                ],
                unmeasured_model_counts=sum(
                    r["calls"] is None for p in pairs for r in p
                ),
                over_page_budget=sum(
                    r["gross_detail"] + 1 > BUDGET for p in pairs for r in p
                ),
            )
        )
    # Both schedules share the same inventory. Bootstrap eight whole designs,
    # each carrying both schedules, with replacement. Enumerate the finite
    # distribution of the resampled sum by convolution instead of Monte Carlo.
    delta = [
        sum(
            arm[v, True]["correct"] - arm[v, False]["correct"]
            for v in ("stable", "shifted")
        )
        for arm in grouped.values()
    ]
    return dict(summary=evidence, effects=outputs, paired_schedules=both(delta))


def both(differences):
    """Combined effect in correctly returned records per run, two visits per design."""
    n = len(differences)
    if not 1 <= n <= 16 or any(
        type(d) is not int or abs(d) > BUDGET * 2 for d in differences
    ):
        raise ValueError("Unexpected number of designs or yield")
    hist = Counter({0: 1})
    for _ in differences:
        result = Counter()
        for total, count in hist.items():
            for d in differences:
                result[total + d] += count
        hist = result

    def quantile(thousandths):
        accumulated = 0
        for value in sorted(hist):
            accumulated += hist[value]
            if accumulated * 1000 >= thousandths * n**n:
                return value / (2 * n)
        raise ValueError("Empty distribution")

    return dict(
        designs=n,
        deltas=[d / 2 for d in differences],
        estimate=mean(differences) / 2,
        interval=[quantile(25), quantile(975)],
        enumerated=n**n,
        gains=sum(d > 0 for d in differences),
        losses=sum(d < 0 for d in differences),
        ties=differences.count(0),
    )
