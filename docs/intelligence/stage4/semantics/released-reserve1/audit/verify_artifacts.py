"""Internal checks run on temporary copies by verify.py."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from first_audit import ARM, PIN, c, run
from first_summary import render


def main():
    root = Path("results").resolve()
    meta = c.decode(Path("metadata.json").read_bytes())
    c.check(meta["status"] == "retired" and meta["eligible_for_future_unseen_gate"] is False, "split not retired")
    c.check(meta["panel_manifest_sha256"] == PIN and meta["runner_manifest_sha256"] == c.RUNNER, "wrong lock")
    rows, _ = c.source("reserve")
    counts = Counter(r["truth"] for r in rows if r["operation"] == "semantic")
    c.check(counts == {"match": 105, "nonmatch": 130, "unknown": 49}, "semantic denominator changed")
    c.check(len(rows) == 309 and sum(r["operation"] != "semantic" for r in rows) == 25, "wrong panel size")
    raw = (root / "worker_input.json").read_bytes()
    c.check(c.sha(raw) == meta["input_sha256"], "wrong input hash")
    c.check(c.decode(raw) == [{k: r[k] for k in c.PROJECTION if k in r} for r in rows], "wrong input")
    for name, (revision, mode, tree) in ARM.items():
        sub = root / name
        arm = meta["arms"][name]
        c.check((arm["revision"], arm["mode"], arm["app_tree"]) == (revision, mode, tree), "wrong revision")
        score = c.decode(c.locked(sub / "score.json", arm["score_sha256"]))
        output = c.decode(c.locked(sub / "worker_output.json", arm["stdout_sha256"]))
        receipts = c.decode(c.locked(sub / "receipts.json", score["receipts_sha256"]))
        c.check(score["input_sha256"] == c.sha(raw) and score["stdout_sha256"] == arm["stdout_sha256"],
                "worker byte mismatch")
        c.check(arm["stderr_bytes"] == score["stderr_bytes"] == 0, "unexpected worker stderr")
        c.check(output == {k: receipts[k] for k in ("metrics", "rows")}, "receipts changed")
    subprocess.run([sys.executable, "-B", "audit_results.py", *(root / k for k in ARM),
                    "--out", "recalculated.json"], check=True)
    c.check(Path("recalculated.json").read_bytes() == (root / "comparison.json").read_bytes(),
            "paired report changed")
    actual = run(root)
    c.check(actual == json.loads((root / "secondary.json").read_text()), "secondary arithmetic changed")
    c.check(render(root) == Path("SUMMARY.md").read_text(), "tables changed")
    print("Five trial outputs, detached grades, catalog bootstrap, Wilson intervals and tables verified.")


if __name__ == "__main__":
    main()
