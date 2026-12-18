"""No model or container calls. Validate the released-panel wrapper with a mocked child process."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_regression as r


class RetiredPanel(unittest.TestCase):
    def args(self, where, panel="primary"):
        return ["run_regression.py", panel, "a" * 40, "disabled", "--repo", str(r.ROOT),
                "--out", str(where), "--image", "sha256:" + "d" * 64]

    def test_no_unreleased_panel(self):
        with patch.object(r.sys, "argv", self.args("unused", "reserve")):
            with patch.object(r.subprocess, "run", side_effect=AssertionError):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    r.main()

    def test_failed_attempt_stays_labeled(self):
        with tempfile.TemporaryDirectory(dir=r.ROOT) as tmp:
            target = Path(tmp) / "trial"
            with patch.object(r.sys, "argv", self.args(target)), patch.object(r.subprocess, "run") as child:
                child.return_value.returncode = 1
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                    r.main()
            data = json.loads((target / "FAILED.json").read_text())
            self.assertEqual(data["evaluation_status"], "non-blind regression")
            self.assertFalse(data["eligible_for_unseen_gate"])
            self.assertFalse((target / "regression.json").exists())

    def test_success_is_marked_ineligible(self):
        with tempfile.TemporaryDirectory(dir=r.ROOT) as tmp:
            target = Path(tmp) / "trial"

            def simulate(command, capture_output):
                out = Path(command[command.index("--out") + 1])
                self.assertTrue((target / "NON_BLIND_REGRESSION.json").is_file())
                self.assertEqual(out.name, "non-blind-raw")
                out.mkdir()
                (out / "score.json").write_text(json.dumps({
                    "panel_sha256": "b" * 64,
                    "summary": {"primary_semantic_macro_f1": {"actual": .99}},
                }))
                return r.subprocess.CompletedProcess(command, 0)

            with patch.object(r.sys, "argv", self.args(target)), patch.object(r.subprocess, "run", side_effect=simulate):
                with contextlib.redirect_stdout(io.StringIO()) as stream:
                    r.main()
                self.assertIn("non-blind regression", stream.getvalue())
            data = json.loads((target / "regression.json").read_text())
            self.assertFalse(data["eligible_for_unseen_gate"])
            self.assertEqual(data["panel"], "primary")


if __name__ == "__main__":
    unittest.main()
