"""Local runner controls on invented development inputs. These tests never run a candidate."""
from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import evaluate_limited as runner
from grade import ROOT

REVISION = "1" * 40


class RunnerSafety(unittest.TestCase):
    def test_limits_in_separate_process(self):
        data = subprocess.check_output([
            sys.executable, "-B", "-c",
            "import json, worker_limited as w\nprint(json.dumps(w.constrain()()))",
        ], cwd=ROOT)
        limits = json.loads(data)
        self.assertEqual(len(limits["logical_cpu_affinity"]), 1)
        self.assertEqual(limits["hard_rlimits"]["virtual_bytes"], 2 ** 31)
        self.assertEqual(limits["hard_rlimits"]["user_processes"], 64)
        self.assertEqual(limits["hard_rlimits"]["core_bytes"], 0)

    @staticmethod
    def archive(member):
        buff = io.BytesIO()
        with tarfile.open(fileobj=buff, mode="w") as dest:
            dest.addfile(member)
        return buff.getvalue()

    def test_export_only_application(self):
        member = tarfile.TarInfo("backend/app/test.py")
        with TemporaryDirectory(dir=ROOT) as d:
            with patch.object(runner, "git", side_effect=[REVISION.encode(), self.archive(member), b"tree"]):
                self.assertEqual(runner.export(".", REVISION, d), "tree")
            self.assertTrue((Path(d) / member.name).is_file())

    def test_no_links_dotenv_or_unexpected_paths(self):
        link = tarfile.TarInfo("backend/app/data")
        link.type = tarfile.SYMTYPE
        link.linkname = "outside"
        for m in (link, tarfile.TarInfo("backend/app/.env"), tarfile.TarInfo("backend/tests/answers.json"),
                  tarfile.TarInfo("outside")):
            with self.subTest(name=m.name), TemporaryDirectory(dir=ROOT) as d:
                with patch.object(runner, "git", side_effect=[REVISION.encode(), self.archive(m)]):
                    with self.assertRaises(ValueError):
                        runner.export(".", REVISION, d)
                self.assertFalse(list(Path(d).iterdir()))

    def test_revision_cannot_be_a_ref(self):
        with patch.object(runner, "git", side_effect=AssertionError):
            for ref in ("main", "--git-dir=elsewhere", "a" * 39, "x" * 40):
                with self.assertRaises(ValueError):
                    runner.export(".", ref, ".")

    @staticmethod
    def args():
        return SimpleNamespace(panel="development", revision=REVISION, mode="installed", repo=ROOT,
                               image=runner.IMAGE, worker_sha256=None, evaluator_sha256=None,
                               asset_dir=ROOT / runner.ASSET_ID, out=ROOT)

    def test_bad_worker_hash_rejected(self):
        args = self.args()
        args.worker_sha256 = "0" * 64
        with patch.object(runner, "export", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "worker must be pinned"):
                runner.launch(args, b"[]")

    def test_unknown_asset_bundle_rejected(self):
        args = self.args()
        with TemporaryDirectory(dir=ROOT) as tmp:
            args.asset_dir = Path(tmp) / runner.ASSET_ID
            args.asset_dir.mkdir()
            with patch.object(runner, "export", return_value="test"):
                with patch.object(runner.subprocess, "run", side_effect=AssertionError):
                    with self.assertRaisesRegex(ValueError, "unexpected asset paths"):
                        runner.launch(args, b"[]")

    def test_credentials_and_labels_not_passed(self):
        args = self.args()
        args.mode = "disabled"
        output = {"metrics": {"limits_observed": {
            "logical_cpu_affinity": [0],
            "hard_rlimits": {"virtual_bytes": 2 ** 31, "user_processes": 64, "cpu_seconds": 1190, "core_bytes": 0},
        }}, "rows": []}
        response = SimpleNamespace(returncode=0, stdout=json.dumps(output).encode(), stderr=b"")
        with patch.object(runner, "export", return_value="test"):
            with patch.object(runner.subprocess, "run", return_value=response) as invoke:
                runner.launch(args, b"[]")
        params, = invoke.call_args.args
        self.assertEqual(invoke.call_args.kwargs["input"], b"[]")
        self.assertIn("--network=none", params)
        self.assertIn("--read-only", params)
        self.assertIn("--cap-drop=ALL", params)
        self.assertIn("--security-opt=no-new-privileges", params)
        self.assertIn("--pull=never", params)
        self.assertNotIn("--env", params)
        self.assertNotIn("--env-file", params)
        mounts = [params[i + 1] for i, flag in enumerate(params) if flag == "--mount"]
        self.assertEqual(len(mounts), 2)
        self.assertTrue(all(m.endswith(",readonly") for m in mounts))
        self.assertTrue(all("/engine/app" in m or "/adapter.py" in m for m in mounts))
        self.assertFalse(any("ADBOT_" in k for k in invoke.call_args.kwargs["env"]))


if __name__ == "__main__":
    unittest.main()
