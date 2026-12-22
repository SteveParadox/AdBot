"""Synthetic score-contract regression probes. Run beside the six study scripts from the root checkout."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from decision import load_features  # noqa: E402
from material import binding, payload  # noqa: E402
from report import metrics  # noqa: E402


def sample():
    item = dict(
        id="a",
        operation="semantic",
        subject="A",
        objective="Find A.",
        domain="Audit",
        name="Example",
        description="A nominal offering.",
        truth="match",
        witness=["nominal"],
    )
    row = dict(id="a", prediction="match", evidence="A nominal offering.", method="fixture", elapsed_us=1)
    return item, row


class Audit(unittest.TestCase):
    def test_measured_evidence_not_label_only(self):
        item, row = sample()
        for evidence in ("An unrelated offer.", "A nominal"):
            case = dict(item, witness=["offering"])
            result = metrics([case], [dict(row, evidence=evidence)])
            self.assertEqual(result["unsupported"]["successes"], 1)
            self.assertEqual(result["unsupported_label"]["successes"], 0)

    def test_no_repeated_ids_or_unusable_scores(self):
        item, row = sample()
        with self.assertRaises(ValueError):
            metrics([item, item], [row, row])
        for values in ([0.1, 0.5, 0.4], [float("nan"), 0.5, 0.5], [0.7, 0.1], [1.0, 1.0, 1.0]):
            with self.assertRaises(ValueError):
                metrics([item], [dict(row, probabilities=values)])

    def test_observables_and_order(self):
        item, _ = sample()
        self.assertFalse({"truth", "witness", "domain", "id"} & payload(item).keys())
        items = [item, dict(item, id="b", description="Second observation.")]
        with TemporaryDirectory() as temp:
            for model, output in (("deberta", [[0.9, 0.05, 0.05]] * 3), ("reranker", [1.0])):
                obj = dict(model=model, binding=binding(items, model), rows=[dict(output=output)] * 2)
                (Path(temp) / (model + ".json")).write_text(json.dumps(obj))
            self.assertEqual(len(load_features(items, temp)[0]), 2)
            with patch.dict(os.environ, ADBOT_GYM_ALLOW_UNBOUND="1"):
                with self.assertRaises(ValueError):
                    load_features(items[::-1], temp)
            for path in Path(temp).glob("*.json"):
                trial = json.loads(path.read_text())
                del trial["binding"]
                path.write_text(json.dumps(trial))
            with patch.dict(os.environ, ADBOT_GYM_ALLOW_UNBOUND="0"), self.assertRaises(ValueError):
                load_features(items, temp)
            with patch.dict(os.environ, ADBOT_GYM_ALLOW_UNBOUND="1"), self.assertWarns(RuntimeWarning):
                self.assertEqual(len(load_features(items, temp)[0]), 2)


if __name__ == "__main__":
    unittest.main()
