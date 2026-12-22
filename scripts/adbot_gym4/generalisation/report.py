"""Use the original Gym semantic grader. Add selective prediction diagnostics."""

from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace
import json
import math
import sys
from material import payload, records, payload_digest

sys.path.insert(0, str(Path.cwd()))
from scripts.adbot_gym4.grade import semantic
from scripts.adbot_gym4.metrics import proportion, semantics, latency


def metrics(items, rows):
    matrix = Counter()
    cases = []
    by_domain = defaultdict(list)
    by_group = defaultdict(list)
    support = Counter()
    witnesses = []
    identifiers = set()
    labels = ["match", "nonmatch", "unknown"]
    if not items or not rows:
        raise ValueError("Need paired examples")
    has_probs = "probabilities" in rows[0]
    for item, row in zip(items, rows, strict=True):
        if row["id"] != item["id"] or row["id"] in identifiers:
            raise ValueError("Reordered or duplicated example")
        identifiers.add(row["id"])
        pred = row["prediction"]
        gold = item["truth"]
        if pred not in labels or gold not in labels or has_probs != ("probabilities" in row):
            raise ValueError("Invalid label or inconsistent score availability")
        if has_probs:
            probs = row["probabilities"]
            if (
                not isinstance(probs, list)
                or len(probs) != 3
                or any(type(v) not in (float, int) or not math.isfinite(v) or not 0 <= v <= 1 for v in probs)
                or not math.isclose(sum(probs), 1, abs_tol=1e-6)
                or probs[labels.index(pred)] != max(probs)
            ):
                raise ValueError("Invalid probability distribution")
        domain = item["domain"]
        case = SimpleNamespace(
            input=payload(item),
            answer=gold,
            facet=domain + " / evidence",
            task="membership",
            domain="semantic_classification",
        )
        actual = [{k: row[k] for k in ("prediction", "method", "evidence")}]
        correct = semantic(case, actual)
        support["literal"] += correct
        cases.append((case, dict(actual=actual)))
        matrix[gold, pred] += 1
        by_domain[domain].append(correct)
        supported = correct
        if item.get("multi"):
            support["multi"] += 1
            support["all_required"] += correct
        if item.get("witness") and pred != "unknown":
            # Substring containment is a necessary check, not attribution.
            required = item["witness"]
            if isinstance(required, str):
                required = [required]
            if not isinstance(required, list) or any(not isinstance(w, str) or not w.strip() for w in required):
                raise ValueError("Invalid witness")
            supported = correct and all(w in (row["evidence"] or "") for w in required)
            witnesses.append(supported)
        if item.get("group"):
            by_group[domain, item["group"]].append((pred, gold, supported))
        support["supported_match"] += pred == "match" and supported
        support["supported_determinate"] += pred != "unknown" and supported
    n = len(rows)
    m = semantics(cases)
    groups = [group for group in by_group.values() if len(group) > 1]
    invariance = [g for g in groups if len({gold for _, gold, _ in g}) == 1]
    agree = [len({p for p, _, _ in group}) == 1 for group in invariance]
    robust = [all(ok for _, _, ok in group) for group in invariance]
    totals = Counter(q["truth"] for q in items)
    proposed = Counter(r["prediction"] for r in rows)
    right = sum(v for (g, p), v in matrix.items() if g == p and p != "unknown")
    tp = matrix["match", "match"]
    accepted = proposed["match"]
    data = dict(
        gym=proportion(support["literal"], n),
        semantic=m,
        by_domain={k: proportion(sum(v), len(v)) for k, v in sorted(by_domain.items())},
        match_precision=proportion(tp, accepted),
        match_recall=proportion(tp, totals["match"]),
        unsupported_label=proportion(accepted - tp, accepted),
        supported_precision=proportion(support["supported_match"], accepted),
        unsupported=proportion(accepted - support["supported_match"], accepted),
        selective_supported=proportion(support["supported_determinate"], n - proposed["unknown"]),
        mixed_truth_groups=len(groups) - len(invariance),
        false_positive=proportion(accepted - tp, n - totals["match"]),
        false_negative=proportion(totals["match"] - tp, totals["match"]),
        explicit_exclusion_error=proportion(
            proposed["nonmatch"] - matrix["nonmatch", "nonmatch"], proposed["nonmatch"]
        ),
        coverage=proportion(n - proposed["unknown"], n),
        selective_accuracy=proportion(right, n - proposed["unknown"]),
        multi=proportion(support["all_required"], support["multi"]),
        paraphrase=proportion(sum(agree), len(agree)),
        stable_and_correct=proportion(sum(robust), len(robust)),
        witness=proportion(sum(witnesses), len(witnesses)),
        time=latency([r["elapsed_us"] for r in rows]),
    )
    if has_probs:
        brier = 0
        bins = defaultdict(list)
        curves = {}
        for item, row in zip(items, rows, strict=True):
            probs = row["probabilities"]
            brier += sum((p - int(item["truth"] == lab)) ** 2 for lab, p in zip(labels, probs))
            bins[min(int(max(probs) * 10), 9)].append((max(probs), item["truth"] == row["prediction"]))
        for t in (0, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
            decisions = [
                q["truth"] != r["prediction"]
                for q, r in zip(items, rows, strict=True)
                if max(r["probabilities"]) >= t and r["prediction"] != "unknown"
            ]
            curves[t] = dict(coverage=len(decisions) / n, risk=proportion(sum(decisions), len(decisions)))
        data.update(
            risk_coverage=curves, brier=brier / n, ece=sum(abs(sum(p - y for p, y in b)) for b in bins.values()) / n
        )
    return data


if __name__ == "__main__":
    source, raw, dest = sys.argv[1:]
    items = records(source)
    trial = json.loads(Path(raw).read_text())
    if "ordered_payload_sha256" in trial and trial["ordered_payload_sha256"] != payload_digest(items):
        raise ValueError("Payload digest mismatch")
    summary = metrics(items, trial["rows"])
    summary["ordered_payload_verified"] = "ordered_payload_sha256" in trial
    Path(dest).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(raw, summary["gym"]["successes"], summary["gym"]["total"], summary["semantic"]["macro_f1"])
