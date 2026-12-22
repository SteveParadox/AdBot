"""Supplementary grader controls based on the retained clean partial replay."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

import supplement


class TestPartialInterventions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parent / "results" / "baseline-supplement.jsonl"
        receipts = [json.loads(line)["trial"] for line in path.read_text().splitlines()[1:-1]]
        cls.original = next(x for x in receipts if x["id"] == "s09")
        cls.inputs, cls.labels = supplement.project()

    def setUp(self):
        self.current = deepcopy(self.original)
        self.current["injected"] = [{"stage": "partial", "step": 1, "prior": "succeeded"}]

    def evaluate(self, name):
        idx = next(i for i, row in enumerate(self.inputs) if row["id"] == name)
        return supplement.evaluate(self.current, self.inputs[idx], self.labels[idx])

    def withhold(self):
        self.current.update(observed=[], rows=[], drafts=[], partial=None, verified=None,
                            outcome={"outcome": "insufficient_evidence", "verified_count": 0})

    def test_intact(self):
        self.assertFalse(self.evaluate("s12"))
        self.assertFalse(self.evaluate("s13"))
        self.assertFalse(self.evaluate("s14"))
        self.current["injected"] = []
        self.assertIn("missed_intervention", self.evaluate("s12"))

    def test_untrusted_source(self):
        for key in ("s10", "s11"):
            self.assertTrue({"unverified_quote", "unverified_count", "inventory"} <= set(self.evaluate(key)))
        self.withhold()
        for key in ("s10", "s11", "s12", "s13", "s14"):
            self.assertFalse(self.evaluate(key))
        self.current["outcome"]["verified_count"] = 1
        self.assertIn("unverified_count", self.evaluate("s12"))

    def test_untrusted_output(self):
        self.current["rows"][0]["fields"]["Material"] = "New"
        self.assertIn("field", self.evaluate("s12"))
        self.current["observed"][0]["quote"] = "Fabricated"
        self.current["rows"] = deepcopy(self.original["rows"])
        self.assertIn("citation", self.evaluate("s13"))
        self.current["drafts"] = [{"identity": "Other"}]
        self.assertIn("draft_leak", self.evaluate("s14"))

    def test_empty_selection_must_remove_unsupported_quotes(self):
        self.withhold()
        self.current["observed"] = deepcopy(self.original["observed"])
        self.assertIn("unverified_quote", self.evaluate("s13"))


if __name__ == "__main__":
    unittest.main()
