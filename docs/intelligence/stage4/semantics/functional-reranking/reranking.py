"""Fold-local function and dependency estimates. No text or identifiers enter a model."""

from dataclasses import dataclass
import numpy as np

from report import LABELS, fit, policy, softmax
from transfer import TRAIN

FIELDS = tuple(policy._WEIGHTS)
LEVELS = ("full", "panel", "catalog")


@dataclass(frozen=True)
class Arm:
    family: str
    probes: str = ""
    interaction: bool = False

    @property
    def name(self):
        return self.family + ("_" + self.probes if self.probes else "") + ("_joint" if self.interaction else "")


ARMS = (
    Arm("reference"), Arm("refit"),
    *(Arm(family, probes, joint) for family in ("replace", "residual")
      for probes in ("F", "I", "E", "FI", "FE", "IE") for joint in ((False, True) if len(probes) == 2 else (False,))),
)


def encode(features, probes, arm):
    """Only evidence from the same observation may interact."""
    values = {}
    for key in arm.probes:
        signal = probes[key]["score"]
        if key == "F":
            values[key] = policy.log_odds(signal)
        else:
            against, supports, _ = signal
            values[key] = policy.log_odds(supports)
            values[key + "_against"] = policy.log_odds(against)
    if arm.interaction:
        if arm.probes == "FI":
            values["joint"] = min(values["F"], values["I"])
        else:
            values["independent"] = min(values[arm.probes[0]], values["E_against"])
            values["dependent"] = min(values["E"], max(features["role_entailment"], features["suffix_entailment"]))
    return tuple(values.values())


def correct(train, y, offset, test):
    """Fit a regularized residual on the scaled new signals with a fixed prior."""
    if not len(train):
        raise ValueError("No eligible training rows")
    mu = train.mean(axis=0)
    sigma = train.std(axis=0).clip(min=.12)
    x = (train - mu) / sigma
    expected = np.eye(len(LABELS))[y]
    weight = 1 / np.sqrt(np.maximum(expected.mean(axis=0) * len(LABELS), .10))
    sample = (expected @ weight)[:, None]
    step = 1 / (.10 + np.linalg.norm(x, 2) ** 2 / (2 * len(x)))
    slopes = np.zeros((x.shape[1], len(LABELS)))
    for _ in range(220):
        gradient = x.T @ ((softmax(offset + x @ slopes) - expected) * sample) / len(x)
        slopes -= step * (gradient + .025 * slopes)
    return ((test - mu) / sigma) @ slopes


def training_sets(rows, level):
    """Yield model, test and historical-training row indices for each complete split."""
    train = np.array([r["panel"] in TRAIN for r in rows])
    original = np.array([r["panel"] in TRAIN[:-1] for r in rows])
    if level == "full":
        yield train, np.ones(len(rows), dtype=bool), original
        return
    groups = np.array([r[level] for r in rows])
    for group in sorted(set(groups[train])):
        test = groups == group
        yield train & ~test, test, original & ~test
    yield train, ~train, original


def matrix(values):
    x = np.array(values, dtype=np.float64)
    if x.ndim != 2 or not np.isfinite(x).all():
        raise ValueError("Invalid observations")
    return x


def estimate(rows, level):
    """Fit all arms using paired folds. Keep direct and ineligible decisions intact."""
    active = np.array(["features" in r for r in rows])
    prior_active = np.array([r["original"] is not None for r in rows])
    observations = [r for r in rows if "features" in r]
    history = [r["original"] for r in rows if r["original"] is not None]
    old = matrix([[v[k] for k in FIELDS] for v in history])
    current = matrix([[r["features"][k] for k in FIELDS] for r in observations])
    labels = np.array([LABELS.index(r["truth"]) for r in rows])
    y, original_y = labels[active], labels[prior_active]
    free = np.array([r["free"] for r in observations])
    outputs = {arm.name: np.full((len(y), len(LABELS)), np.nan) for arm in ARMS}
    inputs = {}
    for arm in ARMS:
        if not arm.probes:
            continue
        values = matrix([encode(r["features"], r["probes"], arm) for r in observations])
        if arm.family == "replace":
            omitted = ("focus_", "reverse_") if len(arm.probes) == 2 else ("focus_",)
            keep = [i for i, field in enumerate(FIELDS) if not field.startswith(omitted)]
            values = np.column_stack((current[:, keep], values))
        inputs[arm.name] = values
    index = FIELDS.index("detail")
    if any(i < index for i, field in enumerate(FIELDS) if field.startswith(("focus_", "reverse_"))):
        raise ValueError("Unexpected position of constrained field")
    covered = np.zeros(len(y), dtype=int)
    for fit_mask, test_mask, old_mask in training_sets(rows, level):
        train, test, historical = fit_mask[active], test_mask[active], old_mask[prior_active]
        if not test.any():
            continue
        covered[test] += 1
        base = fit(old[historical], original_y[historical], index).round(9)
        if level == "full" and np.max(np.abs(base - np.array([*policy._WEIGHTS.values(), policy._BIAS]))) > 1e-8:
            raise ValueError("Unexpected historical fit")
        prior = current @ base[:-1] + base[-1]
        outputs["reference"][test] = softmax(prior[test])
        for arm in ARMS[1:]:
            x = inputs.get(arm.name, current)
            if arm.family == "residual":
                outputs[arm.name][test] = outputs["reference"][test]
                eligible = test & free
                if eligible.any():
                    use = train & free
                    delta = correct(x[use], y[use], prior[use], x[eligible])
                    outputs[arm.name][eligible] = softmax(prior[eligible] + delta)
            else:
                # Detail precedes every omitted field in the archived schema.
                weights = fit(x[train], y[train], index).round(9)
                outputs[arm.name][test] = softmax(x[test] @ weights[:-1] + weights[-1])
    if not np.all(covered == 1):
        raise ValueError("Fold overlap or missing prediction")
    for name, scores in outputs.items():
        if not np.isfinite(scores).all():
            raise ValueError("Missing estimate")
        key = f"{name}/{level}"
        for row in rows:
            row[key] = row["prediction"]
        for r, p in zip(observations, scores, strict=True):
            r[key] = policy.verdict(r["features"], p, r["audience"], r["category"])
            if name == "reference" and level == "full" and r[key] != r["prediction"]:
                raise ValueError("Learned policy disagrees with observed runtime")
            if name.startswith("residual_") and not r["free"] and r[key] != r[f"reference/{level}"]:
                raise ValueError("Supplemental arm changed a reserved decision")
