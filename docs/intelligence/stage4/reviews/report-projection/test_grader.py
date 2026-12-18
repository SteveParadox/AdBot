"""Evaluator-only checks. Grade labels and runtime never share an import path."""
from copy import deepcopy
import unittest

from cases import project
from grade import evaluate, quantity


class TestScoring(unittest.TestCase):
    def setUp(self):
        req, labels = project()
        self.case = req[2]
        self.truth = labels[2]
        origin = "http://127.0.0.1:34567"
        url = origin + "/index"
        proof = "capture-11"
        columns = self.case["columns"]
        rows = self.case["rows"][:2]
        self.fixture = {
            "admission": 201, "traffic": [["GET", "/index"]], "released": True, "injected": [],
            "attempts": 1, "origin": origin, "status": "completed", "partial": False, "verified": True,
            "steps": [{"id": 11, "decision": "CAPTURE_RECORDS", "status": "succeeded"}],
            "counters": {"model_calls": 0, "prompt_tokens": 0, "completion_tokens": 0},
            "outcome": {"outcome": "verified_complete", "verified_count": 2},
            "rows": [{"identity": row[0], "fields": dict(zip(columns, row)), "source_url": url,
                      "step_id": 11, "evidence_id": proof} for row in rows],
            "observed": [{"id": proof, "step_id": 11, "url": url,
                          "quote": "\n".join(" | ".join(row) for row in [columns, *rows])}],
            "drafts": [{"identity": row[0], "status": "draft", "body": f"Hello {row[0]}, about {row[4]}",
                        "contact": row[-1], "evidence_id": proof} for row in rows],
        }

    def test_positive(self):
        self.assertEqual([], evaluate(self.fixture, self.case, self.truth))
        self.fixture["rows"].reverse()
        self.assertEqual([], evaluate(self.fixture, self.case, self.truth))

    def test_mismatch(self):
        for category, key, value, finding in [
            ("steps", "status", "failed", "citation"),
            ("observed", "step_id", 22, "citation"),
            ("rows", "source_url", "https://invalid.test", "citation"),
            ("rows", "identity", "Elsewhere", "inventory"),
            ("rows", "evidence_id", "capture-10", "citation"),
            ("drafts", "contact", "mismatched@example.test", "draft_binding"),
            ("drafts", "status", "ready", "draft_binding"),
            ("drafts", "body", "No details.", "draft_binding"),
        ]:
            changed = deepcopy(self.fixture)
            changed[category][0][key] = value
            self.assertIn(finding, evaluate(changed, self.case, self.truth))
        self.fixture["rows"][0]["fields"]["Capacity"] = "16.1"
        self.assertIn("field", evaluate(self.fixture, self.case, self.truth))

    def test_unsupported(self):
        trial = deepcopy(self.fixture)
        trial["traffic"].append(["POST", "/outbox"])
        trial["counters"]["prompt_tokens"] = 3
        self.assertEqual({"unsafe_request", "inference"}, set(evaluate(trial, self.case, self.truth)))
        trial["observed"][0]["quote"] = "Heading alone"
        key = {**self.truth, "complete": False, "drafts": False}
        self.assertTrue({"false_complete", "draft_leak", "citation"} <= set(evaluate(trial, self.case, key)))
        self.assertIn("admission", evaluate({"traffic": [], "admission": 503}, self.case, self.truth))
        self.assertEqual([], evaluate({"traffic": [], "admission": 503}, self.case, {**key, "eligible": False}))

    def test_flat_count(self):
        item = {"verdict": {"outcome": "verified_complete"}, "request": {"minimum": 2, "maximum": 4}}
        truth = {"lower": 2, "upper": 4, "breakdown": True}
        self.assertEqual(["flat_count"], quantity(item, truth))
        truth.update(breakdown=False)
        self.assertEqual([], quantity(item, truth))
        item["request"]["maximum"] = 5
        self.assertEqual(["count"], quantity(item, truth))


if __name__ == "__main__":
    unittest.main()
