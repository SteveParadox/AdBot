"""Executable offline smoke and failure tests for the experiment assets."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from semantic_onnx import ASSETS, LocalPairs, _read  # noqa: E402

ASSET_ROOT, ENCODER_ROOT = map(Path, sys.argv[1:3])


class Contracts(unittest.TestCase):
    def test_missing_and_corrupt(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                LocalPairs(folder)
            bad = Path(folder) / "bad"
            bad.write_bytes(b"123")
            with self.assertRaises(ValueError):
                _read(bad, 3, "0" * 64)
            with self.assertRaises(ValueError):
                _read(bad, 4, "0" * 64)
        with self.assertRaises(ValueError):
            LocalPairs(ASSET_ROOT, batch_size=9)

    def test_shape_and_budget(self):
        model = LocalPairs(ASSET_ROOT, "deberta")
        with self.assertRaises(TimeoutError):
            model.score([("x", "y")], deadline=0)
        for inputs in ([], [("x", "y")] * 65, [("y",)], [("", "x")], [("a " * 300, "x")]):
            with self.assertRaises(ValueError):
                model.score(inputs)
        self.assertEqual((model.rows, model.calls, model.tokens), (0, 0, 0))

    def test_three_and_two_class_interpretation(self):
        for name in ("deberta", "modernbert"):
            model = LocalPairs(ASSET_ROOT, name, batch_size=4)
            pair = [("We repair boats.", "We fix boats."), ("We do not repair boats.", "We fix boats.")]
            yes, no = model.score(pair)
            self.assertGreater(yes[0], no[0])
            self.assertAlmostEqual(sum(yes), 1)
            self.assertAlmostEqual(sum(no), 1)
            if name == "deberta":
                self.assertGreater(no[2], yes[2])
            else:
                self.assertEqual(no[2], 0)
            self.assertEqual((model.rows, model.calls), (2, 1))

    def test_vectors_and_relevance(self):
        import numpy as np

        self.assertEqual(len(ASSETS), 4)
        model = LocalPairs(ENCODER_ROOT, "minilm")
        x = model.encode(["Crane services", "Crane services", "Dandelions"])
        self.assertEqual(x.shape, (3, 384))
        self.assertTrue(np.isclose(np.linalg.norm(x, axis=1), 1).all())
        self.assertGreater(float(x[0] @ x[1]), float(x[0] @ x[2]))
        model = LocalPairs(ASSET_ROOT, "reranker")
        self.assertIsInstance(model.score([("Who can mend boots?", "Boot repair.")])[0], float)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
