"""Development estimators. All scaling and fitting stays local to each training fold."""

import numpy as np

from transfer import TRAIN
from report import LABELS, fit, policy, softmax

FIELDS = tuple(policy._WEIGHTS)
SEMANTIC = tuple(k for k in FIELDS if k not in {"detail", "promotional"})
CONTRAST = ("identity_function", "agreement", "topic_only", "counterevidence", "noncommittal", "scope_uncertain")
ESTIMATORS = ("refit", "semantic", "contrast", "separate")


def contrast(row):
    """Test whether active support generalizes beyond an associated topic."""
    f = row["features"]
    identity = max(f["offering"], f["role_entailment"])
    function = max(f["function"], f["suffix_entailment"])
    direct = max(f["offering"], f["function"])
    indirect = max(f["suffix_entailment"], f["focus_entailment"])
    return {
        **f,
        "identity_function": min(identity, function),
        "agreement": min(direct, max(indirect, f["role_entailment"])),
        "topic_only": indirect - max(f["role_entailment"], direct),
        "counterevidence": max(f["role_contradiction"], f["reverse_contradiction"]),
        "noncommittal": min(f["role_neutral"], f["reverse_neutral"]),
        "scope_uncertain": float(row["audience"] == "unknown"),
    }


def binary(x, y):
    """Same standardized linear model as v3 with a binary outcome."""
    mean = x.mean(axis=0)
    scale = x.std(axis=0).clip(min=.12)
    design = np.column_stack(((x - mean) / scale, np.ones(len(y))))
    expected = np.eye(2)[y.astype(int)]
    weights = 1 / np.sqrt(np.maximum(expected.mean(axis=0) * 2, .10))
    row_weight = (expected @ weights)[:, None]
    rate = 1 / (.10 + np.linalg.norm(design, 2) ** 2 / (2 * len(y)))
    w = np.zeros((design.shape[1], 2))
    for _ in range(220):
        gradient = design.T @ ((softmax(design @ w) - expected) * row_weight) / len(y)
        gradient[:-1] += .025 * w[:-1]
        w -= rate * gradient
    slopes = w[:-1] / scale[:, None]
    return np.vstack((slopes, w[-1] - mean @ slopes))


def estimate(x, y, test, fields, method):
    if method == "separate":
        # The two heads estimate deferral and membership given sufficient
        # evidence, respectively. The deployment verdict still uses the joint
        # probability and the original decision guards.
        decidable = y != LABELS.index("unknown")
        uncertainty = binary(x, ~decidable).round(9)
        stance = binary(x[decidable], y[decidable] == LABELS.index("match")).round(9)
        u = softmax(test @ uncertainty[:-1] + uncertainty[-1])[:, 1]
        p = softmax(test @ stance[:-1] + stance[-1])[:, 1]
        return np.column_stack(((1 - p) * (1 - u), u, p * (1 - u)))
    length = fields.index("detail") if "detail" in fields else None
    weights = fit(x, y, length).round(9)
    return softmax(test @ weights[:-1] + weights[-1])


def classify(rows, method, group=None, stage="scope"):
    fields = FIELDS if method == "refit" else SEMANTIC
    if method in {"contrast", "separate"}:
        fields += CONTRAST
    key = method if group is None else f"{method}_held_{group}"
    active = [r for r in rows if "features" in r]
    values = [contrast(r) for r in active]
    x = np.array([[f[k] for k in fields] for f in values])
    y = np.array([LABELS.index(r["truth"]) for r in active])
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite signal")
    train = np.array([r["panel"] in TRAIN for r in active])
    scores = np.empty((len(x), len(LABELS)))
    if group:
        groups = np.array([r[group] for r in active])
        for name in sorted(set(groups[train])):
            test = groups == name
            keep = train & ~test
            scores[test] = estimate(x[keep], y[keep], x[test], fields, method)
    frozen = ~train if group else np.ones(len(train), dtype=bool)
    scores[frozen] = estimate(x[train], y[train], x[frozen], fields, method)
    for row in rows:
        if "features" not in row:
            row[key] = row[stage]
    for row, probabilities in zip(active, scores, strict=True):
        row[key] = policy.verdict(row["features"], probabilities, row["audience"], row["category"])
    return key


def legacy(rows, group, policy_name):
    """Refit the deployed v3 coefficients using only their original training inputs.

    Score the current evidence after fitting. A structural guard can change
    eligibility for the estimator. Filtering the training rows by *current*
    eligibility would silently change the earlier training set.
    """
    active = [r for r in rows if "features" in r]
    original = [r for r in rows if r["panel"] in TRAIN[:-1] and r["original"] is not None]
    x = np.array([[r["original"][k] for k in FIELDS] for r in original])
    y = np.array([LABELS.index(r["truth"]) for r in original])
    evaluated = np.array([[r["features"][k] for k in FIELDS] for r in active])
    groups = np.array([r[group] for r in original])
    valid = np.array([r[group] for r in active])
    scores = np.empty((len(active), len(LABELS)))
    field = f"{policy_name}_held_{group}"
    expected = np.array([*policy._WEIGHTS.values(), policy._BIAS])
    complete = fit(x, y, FIELDS.index("detail")).round(9)
    if np.max(np.abs(complete - expected)) > 1e-8:
        raise ValueError("Reference coefficients changed")
    for k in sorted(set(valid)):
        keep = groups != k
        test = valid == k
        w = complete if keep.all() else fit(x[keep], y[keep], FIELDS.index("detail")).round(9)
        scores[test] = softmax(evaluated[test] @ w[:-1] + w[-1])
    for r in rows:
        if "features" not in r:
            r[field] = r[policy_name]
    for r, values in zip(active, scores, strict=True):
        r[field] = policy.verdict(r["features"], values, r["audience"], r["category"])
    return field
