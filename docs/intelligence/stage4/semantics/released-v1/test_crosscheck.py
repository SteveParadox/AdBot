"""Tamper checks for retained records. Only the development split is used."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import crosscheck


class CrossCheck(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=crosscheck.ROOT)
        self.addCleanup(tmp.cleanup)
        self.sample = Path(tmp.name) / "sample"
        shutil.copytree(crosscheck.ROOT / "runs/e708812a-v1/development/main", self.sample)
        self.score = json.loads((self.sample / "score.json").read_text())
        self.revision = crosscheck.LEGACY_REVISIONS[0]

    def verify(self):
        (self.sample / "score.json").write_text(json.dumps(self.score))
        return crosscheck.verify("development", self.sample, self.revision)

    def spoof_receipts(self, transform):
        path = self.sample / "receipts.json"
        receipts = json.loads(path.read_text())
        transform(receipts)
        data = json.dumps(receipts).encode()
        path.write_bytes(data)
        self.score["receipts_sha256"] = hashlib.sha256(data).hexdigest()

    def test_clean_receipts(self):
        self.assertEqual(self.verify()["assessments"], 121)

    def test_score_is_recomputed(self):
        self.score["summary"]["primary_semantic_macro_f1"]["actual"] = .99
        with self.assertRaisesRegex(ValueError, "independent calculation"):
            self.verify()

    def test_wilson_bounds_checked(self):
        self.score["summary"]["semantic"]["covered"]["wilson_95"][0] = .65
        with self.assertRaisesRegex(ValueError, "independent calculation"):
            self.verify()

    def test_fabricated_evidence_fails(self):
        self.spoof_receipts(lambda x: x["rows"][0].update(evidence="Quote absent from source XYZXYZ"))
        with self.assertRaisesRegex(ValueError, "citation did not originate"):
            self.verify()

    def test_leaked_field_fails(self):
        self.spoof_receipts(lambda x: x["rows"][0].update(truth="unknown"))
        with self.assertRaisesRegex(ValueError, "metadata leak"):
            self.verify()

    def test_projection_fails_closed(self):
        self.score["input_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "expected projection"):
            self.verify()

    def test_wrong_revision_fails(self):
        self.score["revision"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "wrong revision"):
            self.verify()

    def test_ignored_limit_fails(self):
        self.spoof_receipts(lambda x: x["metrics"]["limits_observed"].update(logical_cpu_affinity=[0, 1]))
        with self.assertRaisesRegex(ValueError, "CPU limit ineffective"):
            self.verify()

    def test_syntax_validation(self):
        for bad in (b'{"a":1,"a":1}', b'{"v": NaN}', b'{"v": Infinity}', b'{"v": -Infinity}'):
            with self.assertRaises(ValueError):
                crosscheck.decode(bad)


if __name__ == "__main__":
    unittest.main()
