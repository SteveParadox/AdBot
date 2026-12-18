"""Safety and labeling checks using a simulated child process. No application execution."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import package_files as package
import run_regression as rerun


class RetiredTests(unittest.TestCase):
    def args(self, target, mode="disabled"):
        return ["run_regression.py", "a" * 40, mode, "--repo", str(package.ROOT), "--out", str(target),
                "--image", "sha256:" + "d" * 64]

    def test_no_unsafe_path(self):
        for name in ("../reserve.json", "/absolute", "a//b", "./grade.py"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                package.read(name)

    def test_duplicate_manifest_entry(self):
        with self.assertRaises(ValueError):
            package.manifest((("d" * 64 + "  item\n") * 2).encode())

    def test_replay_cannot_overwrite_results(self):
        with patch.object(rerun.sys, "argv", self.args(package.ROOT / "results")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                rerun.main()

    def test_missing_model_directory(self):
        with patch.object(rerun.sys, "argv", self.args("unused", "installed")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                rerun.main()

    def test_failed_trial_stays_retired(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "rerun"
            with patch.object(rerun.sys, "argv", self.args(target)), patch.object(rerun.subprocess, "run") as run:
                run.return_value.returncode = 2
                with self.assertRaises(SystemExit):
                    rerun.main()
            note = json.loads((target / "FAILED.json").read_text())
            self.assertEqual(note["evaluation_status"], "non-blind regression")
            self.assertFalse(note["eligible_for_unseen_gate"])

    def test_success_stays_retired(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "rerun"

            def simulated(command, cwd, capture_output):
                self.assertTrue((cwd / "worker_limited.py").is_file())
                self.assertTrue((target / "NON_BLIND_REGRESSION.json").is_file())
                raw = Path(command[command.index("--out") + 1])
                raw.mkdir()
                (raw / "score.json").write_text(json.dumps({
                    "panel_sha256": package.PANEL, "revision": "a" * 40, "mode": "disabled",
                    "summary": {"primary_semantic_macro_f1": {"actual": 1.0}},
                }))
                return rerun.subprocess.CompletedProcess(command, 0)

            with patch.object(rerun.sys, "argv", self.args(target)):
                with patch.object(rerun.subprocess, "run", side_effect=simulated):
                    with contextlib.redirect_stdout(io.StringIO()) as stream:
                        rerun.main()
            self.assertIn("non-blind regression", stream.getvalue())
            note = json.loads((target / "regression.json").read_text())
            self.assertFalse(note["eligible_for_unseen_gate"])


if __name__ == "__main__":
    unittest.main()
