import unittest
import review


class TestReview(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(subject="stones", objective="find pink stones", description=text)
            for text in ("white rocks", "pink stones", "pink stones")
        ]

    def test_all_records_even_on_tie_and_missing_assets(self):
        for mode in ("lexical", "pair", "context"):
            decision = review.queue(self.rows, mode)
            self.assertEqual(decision["order"], [1, 2, 0])
            self.assertEqual(decision["mode"], "lexical")
            self.assertEqual(decision["calls"], 0)
            self.assertEqual(
                decision["fallback"], None if mode == "lexical" else "FileNotFoundError"
            )

    def test_mixed_or_oversized_requests_never_silently_shortened(self):
        for bad in (
            [],
            self.rows * 50,
            self.rows + [dict(self.rows[0], objective="find gold")],
            [dict(self.rows[0], description="a" * 1500)],
        ):
            with self.assertRaises(ValueError):
                review.queue(bad)

    def test_no_partial_permutation_or_nonfinite(self):
        for scores in ([0], [0, 1, float("nan")]):
            with self.assertRaises(ValueError):
                review.permutations(self.rows, scores)


if __name__ == "__main__":
    unittest.main()
