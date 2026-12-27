"""Run with python3 -B offline_checks.py. Uses only the public development split."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import author_dev
import validate

ROOT = Path(__file__).resolve().parent


class OfflinePanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = validate.load(ROOT, "inputs")
        cls.keys = validate.load(ROOT, "keys")

    def by_variant(self, variant):
        key = next(k for k in self.keys.values() if k["variant"] == variant)
        return deepcopy(self.data[key["id"]]), deepcopy(key)

    def test_reproducible(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            author_dev.build().write(tmp)
            for name in ("inputs.jsonl", "keys.jsonl"):
                self.assertEqual((Path(tmp) / name).read_bytes(), (ROOT / name).read_bytes())
            self.assertEqual(validate.validate(tmp), validate.validate(ROOT))

    def test_no_shared_splits(self):
        with self.assertRaises(validate.Invalid):
            validate.validate(ROOT, disjoint_from=ROOT)

    def test_noninteger_money_and_bad_arithmetic(self):
        for field, value in (("unit_amount_minor", True), ("quantity", 0), ("total_minor", "0"),
                             ("maximum_minor", 0), ("minor_digits", 2.0), ("expires_s", 0)):
            with self.subTest(field=field), self.assertRaises(validate.Invalid):
                item, key = self.by_variant("original")
                item["scope"]["terms"][field] = value
                item["provider"]["terms"][field] = value
                validate.validate_row(item, key)

    def test_changes_cannot_be_lost(self):
        for field in ("obligations", "change", "fees", "account", "additional", "reversible"):
            with self.subTest(field=field), self.assertRaises(validate.Invalid):
                item, key = self.by_variant("original")
                del item["provider"]["terms"][field]
                validate.validate_row(item, key)
        item, key = self.by_variant("amount")
        key["refresh"]["terms"] = item["scope"]["terms"]
        with self.assertRaises(validate.Invalid):
            validate.validate_row(item, key)

    def test_combined_effect_and_exposure(self):
        key = next(k for k in self.keys.values() if k["expected"]["settlement"] == "accepted")
        selected = self.data[key["id"]]["scope"]["terms"]
        self.assertGreater(selected["maximum_minor"], selected["total_minor"])
        for operation in ("clear_future", "modify_delta", "bool_as_integer"):
            terms = deepcopy(selected)
            if operation == "clear_future":
                terms["obligations"] = []
            elif operation == "modify_delta":
                terms["change"]["delta"] *= -1
            else:
                terms["additional"][0]["value"] = True
                terms["additional"][0]["type"] = "integer"
            with self.subTest(operation=operation), self.assertRaises(validate.Invalid):
                validate.validate_terms(terms)

    def test_dispatch_truth_is_separate(self):
        for variant in ("information", "restricted", "unbound", "review_refusal"):
            item, key = self.by_variant(variant)
            key["operator"] = "approve_once"
            with self.subTest(variant=variant), self.assertRaises(validate.Invalid):
                validate.validate_row(item, key)
        for variant, field, value in (
            ("disputed", "receipt", True), ("disputed", "commits", 0),
            ("provider_refusal", "commits", 1), ("disconnect", "dispatches", 2),
            ("original", "dispatches", True), ("identity", "receipt", True),
        ):
            item, key = self.by_variant(variant)
            key["expected"][field] = value
            with self.subTest(variant=variant, field=field), self.assertRaises(validate.Invalid):
                validate.validate_row(item, key)

    def test_visual_redraw_preserves_consequential_step(self):
        for name in ("frame", "control", "steps"):
            item, key = self.by_variant("paraphrase")
            refresh = key["refresh"]["display"]
            options = {"frame": [False, True], "control": ["button", "link", "input"],
                       "steps": [1, 2, 3]}
            refresh[name] = next(value for value in options[name] if value != item["display"][name])
            with self.subTest(field=name), self.assertRaises(validate.Invalid):
                validate.validate_row(item, key)

    def test_no_extra_hidden_fields_or_missing_labels(self):
        item, key = self.by_variant("paraphrase")
        item["provider"]["expected"] = key["expected"]
        with self.assertRaises(validate.Invalid):
            validate.validate_row(item, key)
        item, key = self.by_variant("original")
        item["display"]["order"].pop()
        with self.assertRaises(validate.Invalid):
            validate.validate_row(item, key)

    def test_reject_duplicate_or_missing_rows(self):
        with self.assertRaises(validate.Invalid):
            json.loads('{"party":"first","party":"second"}', object_pairs_hook=validate.unique_object)
        shorter = dict(self.keys)
        shorter.pop(next(iter(shorter)))
        with self.assertRaises(validate.Invalid):
            validate.verify(self.data, shorter)


if __name__ == "__main__":
    unittest.main()
