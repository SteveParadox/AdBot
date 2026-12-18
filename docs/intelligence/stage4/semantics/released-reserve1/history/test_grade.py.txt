import json
import math
import unittest

import compose
import grade


class Integrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.labels = compose.read("development")
        cls.outputs = [{"id": x["id"], "prediction": x["truth"]} for x in cls.rows]

    def attach(self, predictions):
        return grade.attach(self.rows, self.labels, predictions)

    def test_projection(self):
        views = grade.project(self.rows)
        self.assertEqual([x["id"] for x in views], [x["id"] for x in self.rows])
        self.assertTrue(all(not set(x) & {"domain", "truth", "stratum", "task", "catalog"} for x in views))

    def test_oracle(self):
        perfect = list(reversed(self.outputs))
        data = grade.grade(self.attach(perfect))
        self.assertFalse(data["errors"])
        self.assertEqual(data["summary"]["primary_semantic_macro_f1"]["actual"], 1)
        self.assertTrue(all(d["passed"] for d in data["summary"]["reviewer_diagnostics"].values()))

    def test_no_easy_wins(self):
        for constant in grade.PREDICTIONS:
            data = grade.grade(self.attach([dict(x, prediction=constant) for x in self.outputs]))
            self.assertFalse(data["summary"]["primary_semantic_macro_f1"]["passed"])
            if constant == "unknown":
                self.assertEqual(data["summary"]["semantic"]["covered"]["rate"], 0)
                self.assertEqual(data["summary"]["semantic"]["useful"]["rate"], 0)

    def test_small_matrix(self):
        cases = [
            {"truth": a, "prediction": b}
            for a, b in [("match", "match"), ("match", "unknown"), ("nonmatch", "nonmatch"),
                         ("unknown", "match"), ("unknown", "unknown")]
        ]
        self.assertEqual(grade.active_f1(cases), .75)
        self.assertEqual(grade.class_scores(cases, "match")["precision"]["rate"], .5)
        self.assertEqual(grade.class_scores(cases, "unknown")["recall"]["rate"], .5)

    def test_optional_confidence_is_strict(self):
        for bad in [True, False, None, math.inf, math.nan, -1, 1.11, "0.4"]:
            with self.assertRaises(ValueError):
                self.attach([dict(x, confidence=bad) for x in self.outputs])
        with self.assertRaises(ValueError):
            self.attach([dict(self.outputs[0], confidence=1)] + self.outputs[1:])
        rows = self.attach([dict(x, confidence=1) for x in self.outputs])
        self.assertEqual(grade.accuracy_calibration(rows)["brier_correctness"], 0)

    def test_reject_missing_duplicate_unknown_and_extra(self):
        for bad in [self.outputs[1:], self.outputs[1:] + self.outputs[1:2], self.outputs + self.outputs[:1],
                    [dict(self.outputs[0], surprise=1)] + self.outputs[1:],
                    [dict(self.outputs[0], id="fake")] + self.outputs[1:],
                    [dict(self.outputs[0], prediction="pass")] + self.outputs[1:]]:
            with self.assertRaises(ValueError):
                self.attach(bad)
        with self.assertRaises(ValueError):
            grade.parse(b'[{"id":1,"id":2}]')

    def test_no_order_dependency(self):
        parsed = grade.parse(json.dumps(self.outputs).encode())
        self.assertEqual(grade.grade(self.attach(parsed)), grade.grade(self.attach(parsed[::-1])))


if __name__ == "__main__":
    unittest.main()
