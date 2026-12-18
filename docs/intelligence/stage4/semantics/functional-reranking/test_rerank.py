"""Guard the experiment itself. No inference or panel files required."""

from types import SimpleNamespace as NS
import unittest

import numpy as np

from evidence import NAMES, fingerprint, request
from limits import reachable, separation
from observations import valid_probe
from reranking import ARMS, FIELDS, Arm, encode, estimate, policy, training_sets
from score import budget
from transfer import TRAIN


def observation(scope=False, supporting=False, category=False):
    description = "A general description of an offering."
    review = NS(
        evidence=description, subject="desired type", label_only=False, supporting=supporting,
        aligned_category=category, reading=NS(features={"scope_gap": scope}),
    )
    source = NS(prepare=lambda item: review, Review=NS, _kind=lambda x: "a " + x)
    models = NS(PRIMARY=NS(revision="primary"), COUNTER=NS(revision="counter"))
    return dict(description=description), source, models


def costs(count):
    return {"pairs": count, "cache_hits": 0, "unavailable": 0}


def probes():
    raw = {"F": .6, "I": (.1, .85, .05), "E": (.8, .1, .1)}
    return {k: {"key": k, "score": v, "tokens": 17, "cpu_us": 2000, **costs(1)} for k, v in raw.items()}


def rows():
    for panel in (*TRAIN, "controls"):
        for n, truth in enumerate(("match", "nonmatch", "unknown")):
            features = {k: float(n - 1) for k in FIELDS}
            yield {
                "panel": panel, "catalog": f"{panel}_{n}", "features": features, "truth": truth,
                "prediction": "unknown", "audience": "match", "category": False,
                "free": n == 0, "probes": probes(), "original": features,
            }
    yield {
        "panel": "stress", "catalog": "independent", "original": None,
        "truth": "nonmatch", "prediction": "unknown",
    }


class Protocol(unittest.TestCase):
    def test_all_roles_reserved_and_complete_premise(self):
        for options in ({}, {"scope": True}, {"supporting": True}, {"category": True}):
            item, source, models = observation(**options)
            pairs, eligible = request(item, costs(6), source, models)
            self.assertEqual(tuple(pairs), NAMES)
            self.assertEqual(eligible, not options)
            for text, claim, _ in pairs.values():
                self.assertEqual(text, item["description"])
                self.assertIn("desired type", claim)
            self.assertFalse(request(item, costs(7), source, models)[1])
            self.assertFalse(request(item, costs(8), source, models)[1])
        self.assertEqual(request(item, costs(0), source, models), ({}, False))
        with self.assertRaises(ValueError):
            request(item, costs(9), source, models)
        with self.assertRaises(ValueError):
            request(item, {**costs(6), "unavailable": 1}, source, models)

    def test_receipts_bound_to_premise_and_model(self):
        item, source, models = observation()
        pair = request(item, costs(6), source, models)[0]["I"]
        answer = {**probes()["I"], "key": fingerprint(pair)}
        valid_probe("I", pair, answer)
        for broken in (
            {"score": (0., 0., 0.)}, {"score": (float("nan"), .1, .9)}, {"cache_hits": 1}, {"tokens": 161},
            {"key": fingerprint(("different", *pair[1:]))},
            {"key": fingerprint((*pair[:2], models.PRIMARY))}, {"unavailable": 1},
        ):
            with self.assertRaises(ValueError):
                valid_probe("I", pair, {**answer, **broken})

    def test_paired_support(self):
        features = {"role_entailment": 0., "suffix_entailment": 1.}
        self.assertEqual(encode(features, probes(), Arm("replace", "FI", True))[-1], policy.log_odds(.6))
        self.assertEqual(encode(features, probes(), Arm("residual", "IE", True))[-2:],
                         (policy.log_odds(.8), policy.log_odds(.1)))

    def test_no_extra_cost_for_replacement_and_no_unused_allowance_for_scope(self):
        sample = [
            {"batch": 1, "calls": 6, "probes": probes(), "free": True},
            {"batch": 1, "calls": 6, "probes": probes(), "free": False},
            {"batch": 1, "calls": 8, "probes": probes(), "free": False},
        ]
        self.assertEqual(len({a.name for a in ARMS}), 20)
        self.assertEqual(budget(sample, Arm("replace", "FI", True))["requests"], 20)
        self.assertEqual(budget(sample, Arm("residual", "FI"))["requests"], 22)
        self.assertEqual(budget(sample, Arm("residual", "I"))["observations"], 1)
        with self.assertRaises(ValueError):
            budget([{**sample[2], "free": True}], Arm("residual", "E"))

    def test_possible_outcomes_cover_threshold_transitions(self):
        for row in rows():
            if "features" not in row:
                self.assertEqual({row["prediction"]}, reachable(row, policy))
                continue
            for checks in ({}, {"missing_recipient": 1}, {"detail_offering": -1., "detail_function": -1.}):
                for audience in ("match", "unknown"):
                    for category in (True, False):
                        features = {**row["features"], **checks}
                        possible = reachable(
                            dict(row, audience=audience, category=category, features=features), policy,
                        )
                        measured = {
                            policy.verdict(features, (i / 20, j / 20, (20 - i - j) / 20), audience, category)
                            for i in range(21) for j in range(21 - i)
                        }
                        self.assertEqual(possible, measured)

    def test_tied_rankings_and_missing_classes(self):
        first, second = list(rows())[:2]
        result = separation([first], [second])
        self.assertEqual(result["rank_auc"]["I"], .5)
        self.assertEqual(result["catalog_bootstrap95"]["F"], [.5, .5])
        self.assertEqual(result["rank_auc"]["function"], 0.)
        self.assertLess(result["valid_resamples"], 10000)
        self.assertEqual(separation([], [second])["rank_auc"], {})

    def test_group_masks(self):
        sample = list(rows())
        for level in ("panel", "catalog"):
            predicted = np.zeros(len(sample))
            for train, test, history in training_sets(sample, level):
                predicted += test
                self.assertTrue((history <= train).all())
                selected = {r[level] for i, r in enumerate(sample) if test[i]}
                for i, r in enumerate(sample):
                    if train[i]:
                        self.assertIn(r["panel"], TRAIN)
                        self.assertNotIn(r[level], selected)
                    if history[i]:
                        self.assertNotEqual(r["panel"], TRAIN[-1])
            np.testing.assert_equal(predicted, np.ones(len(sample)))

    def test_changing_held_labels_cannot_change_votes(self):
        left, right = list(rows()), list(rows())
        held = TRAIN[0]
        for row in right:
            if row["panel"] == held:
                row["truth"] = "nonmatch"
        for sample in (left, right):
            estimate(sample, "panel")
        for a, b in zip(left, right, strict=True):
            for arm in ARMS:
                name = arm.name + "/panel"
                if a["panel"] == held:
                    self.assertEqual(a[name], b[name])
                if "features" not in a:
                    self.assertEqual(a["prediction"], a[name])
                if not a.get("free") and arm.family == "residual":
                    self.assertEqual(a["reference/panel"], a[name])


if __name__ == "__main__":
    unittest.main()
