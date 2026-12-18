"""Deterministic checks of the grader with synthetic inputs only. No panel scores."""
import runpy
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
G = runpy.run_path(str(ROOT / "grade.py"))
M, N, U = G["VERDICTS"]


def sample():
    # Two different task sizes. Task A has two unsupported definite assertions.
    pairs = [(M, M), (M, U), (N, N), (U, M), (U, N), (M, M), (N, N), (U, U), (M, N)]
    result = []
    for i, (y, p) in enumerate(pairs):
        task = "A" if i < 5 else "B" if i < 8 else "L"
        result.append({
            "id": str(i), "name": str(i), "catalog": task, "task": task, "domain": task,
            "truth": y, "prediction": p, "mode": "semantic" if i < 8 else "exact_tag",
            "description": "z" * 210, "stratum": "direct",
        })
    return result


class Contract(unittest.TestCase):
    def setUp(self):
        self.cases = [{"id": "a"}, {"id": "b"}]
        self.notes = {"a": {}, "b": {}}
        self.valid = [{"id": "b", "prediction": M}, {"id": "a", "prediction": N}]

    def attach(self, rows):
        return G["attach"](self.cases, self.notes, rows)

    def test_order(self):
        self.assertEqual([r["prediction"] for r in self.attach(self.valid)], [N, M])
        self.assertEqual(len(self.attach([dict(p, confidence=0.8) for p in self.valid])), 2)

    def test_invalid_batches(self):
        p, q = self.valid
        for rows in [[], [p], [p, p], [q, q], [p, q, p], [p, dict(q, id="z")],
                     [p, dict(q, id=2)], [p, dict(q, confidence=1)], [q, {}],
                     [q, dict(p, prediction="yes")], [p, dict(q, extra=0)], [None, p], {"a": q}]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.attach(rows)

    def test_invalid_confidence(self):
        for v in [True, False, -0.01, 1.1, "0.8", float("nan"), float("inf"), None, [],
                  G["decode"](b"1.0000000000000000000001"), G["decode"](b"-1e-800")]:
            with self.subTest(value=v), self.assertRaises(ValueError):
                self.attach([dict(p, confidence=v) for p in self.valid])

    def test_invalid_json(self):
        for raw in [b'{"id":"a","id":"b"}', b'[{"x":1,"x":1}]', b'[NaN]', b'Infinity', b'-Infinity',
                    b'[', b'{}{}', b'\xff']:
            with self.subTest(data=raw), self.assertRaises(ValueError):
                G["decode"](raw)

    def test_projection_allowlist(self):
        data = {k: k for k in G["VISIBLE"]}
        data["tags"] = ["red"]
        private = dict(data, truth=M, reason="private", domain="private", catalog="a", task="t",
                       stratum="group", mode="unknown", extra="secret")
        self.assertEqual(G["project"]([private, {"id": "b", "truth": "unknown"}]), [data, {"id": "b"}])

    def test_file_pin(self):
        encode, digest = G["encode"], G["digest"]
        cases = [{"id": str(i), "operation": "semantic", "truth": M, "objective": "abc", "subject": "b"}
                 for i in range(510)]
        files = {n: b"empty" for n in G["FILES"]}
        files["development.json"] = encode(cases)
        files["development.annotations.json"] = encode({c["id"]: {"mode": "semantic"} for c in cases})
        manifest = encode({n: digest(v) for n, v in files.items()})
        pin = digest(manifest)
        files["development.manifest.json"] = manifest
        load = G["load_panel"]
        with patch.dict(load.__globals__, {"read": lambda path: files[path.name]}):
            self.assertEqual(len(load(pin)[0]), 510)
            with self.assertRaises(ValueError):
                load("0" * 64)
            files["cards.txt"] += b"changed"
            with self.assertRaises(ValueError):
                load(pin)


class Scores(unittest.TestCase):
    def test_balanced(self):
        table = G["matrix"](sample()[:5])
        self.assertEqual(G["class_f1"](table, M), Fraction(1, 2))
        self.assertEqual(G["class_f1"](table, N), Fraction(2, 3))
        self.assertEqual(G["balanced"](table), Fraction(7, 12))

    def test_macro_and_exact_separation(self):
        result = G["grade"](sample())
        summary = result["summary"]
        self.assertAlmostEqual(summary["primary_semantic_macro_f1"]["actual"], 19 / 24)
        self.assertEqual(summary["positive_class_macro_f1"], 0.75)
        self.assertFalse(summary["primary_semantic_macro_f1"]["passed"])
        self.assertEqual(summary["literal"]["correct"]["rate"], 0)
        self.assertEqual(summary["semantic"]["correct"]["rate"], 5 / 8)
        self.assertEqual(summary["semantic"]["useful"]["rate"], 4 / 5)
        self.assertEqual(summary["semantic"]["covered"]["rate"], 4 / 5)
        self.assertEqual(summary["semantic"]["classes"][U]["recall"]["rate"], 1 / 3)
        self.assertEqual(summary["catalog_resampling"]["percentile_95"], [7 / 12, 1.0])
        self.assertEqual(len(result["errors"]), 4)

    def test_threshold(self):
        self.assertTrue(G["decision"](Fraction(9, 10), 90)["passed"])
        self.assertFalse(G["decision"](Fraction(9, 10) - Fraction(1, 10**30), 90)["passed"])
        self.assertIsNone(G["decision"](G["proportion"](0, 0), 90)["passed"])

    def test_abstain(self):
        blank = [dict(r, prediction=U) for r in sample()]
        summary = G["grade"](blank)["summary"]
        self.assertEqual(summary["primary_semantic_macro_f1"]["actual"], 0)
        self.assertIsNone(summary["reviewer_diagnostics"]["match_precision"]["passed"])
        self.assertEqual(summary["semantic"]["classes"][M]["fn"], 3)

    def test_contrasts(self):
        x, y = sample()[0], sample()[2]
        y.update(name=x["name"])
        self.assertEqual(G["contrasts"]([x, y])["rate"], 1)
        self.assertEqual(G["contrasts"]([x, dict(y, prediction=U)])["rate"], 0)

    def test_calibration(self):
        examples = [dict(r, confidence=1) for r in sample()[:2]]
        result = G["calibration"](examples)
        self.assertEqual(result["ece_10"], 0.5)
        self.assertEqual(result["brier_correctness"], 0.5)
        self.assertEqual(result["bins"][0]["bin"], 9)


if __name__ == "__main__":
    unittest.main()
