"""Check the supplemental corpus, model projection and common data publication failures."""

from copy import deepcopy
from itertools import combinations
import json
import re
import subprocess
import sys
import unittest

import verify


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = verify.SOURCE.read_bytes()
        cls.rows = verify.read(cls.raw)
        cls.expected = json.loads(verify.MANIFEST.read_text(encoding="utf-8"))

    def test_manifest(self):
        self.assertEqual(verify.summary(self.raw, self.rows), self.expected)

    def test_input_boundary(self):
        data = subprocess.check_output([sys.executable, "-B", str(verify.HERE / "verify.py"), "--project"])
        inputs = [json.loads(line) for line in data.splitlines()]
        fields = {"id", "operation", "name", "subject", "description", "objective"}
        self.assertEqual(inputs, [{k: r[k] for k in fields} for r in self.rows])

    def test_duplicate_ids(self):
        with self.assertRaisesRegex(ValueError, "duplicate judgment"):
            verify.organize([*self.rows, self.rows[0]])

    def test_changed_text(self):
        rows = deepcopy(self.rows)
        rows[0]["description"] += " Seasonal offer."
        with self.assertRaisesRegex(ValueError, "listing changed"):
            verify.organize(rows)

    def test_incomplete_catalog(self):
        with self.assertRaisesRegex(ValueError, "unpaired question"):
            verify.summary(self.raw, self.rows[1:])

    def test_mislabelled_relation(self):
        row = self.rows[0]
        changed = "match" if row["truth"] != "match" else "nonmatch"
        with self.assertRaisesRegex(ValueError, "relation and judgment disagree"):
            verify.read(json.dumps(dict(row, truth=changed), separators=(",", ":"), ensure_ascii=False).encode() + b"\n")

    def test_invalid_sentence(self):
        for bad in ([], [True], [0], [99], [2, 1], [1, 1]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "evidence type|sentence references"):
                row = dict(self.rows[0], evidence_sentences=bad)
                verify.read(json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode() + b"\n")

    def test_listing_overlap(self):
        _, cards = verify.organize(self.rows)
        grams = []
        for _, _, text in cards.values():
            words = re.findall(r"[\w']+", text.casefold())
            grams.append(set(zip(words, words[1:], words[2:])))
        similarities = [len(a & b) / len(a | b) for a, b in combinations(grams, 2)]
        print(f"{len(similarities):,} listing pairs, maximum word-trigram Jaccard {max(similarities):.6f}")
        self.assertLess(max(similarities), .5)


if __name__ == "__main__":
    unittest.main()
