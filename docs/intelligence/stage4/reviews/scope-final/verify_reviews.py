"""Offline integrity and grade replay across the published shopping review history."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import accounting  # noqa: E402
import check  # noqa: E402
import context_grade  # noqa: E402
import retest  # noqa: E402
import revision_compare  # noqa: E402
import scope_memory_grade  # noqa: E402
import scope_presence  # noqa: E402
import trace_grade  # noqa: E402
import transmission  # noqa: E402

PREVIOUS = "83d5aba569e7e406b62c943bee197e00e7570f70"
CURRENT = "8a16d4267222ad6ce6565302556acd045cf863aa"
SCOPED = "e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9"
HISTORY = [
    ("e547b6aefffbe287afe3dd887a5760416913f36d", 5),
    ("b7dff7307a2766ee80e83df8d1f287278153ce20", 6),
    (PREVIOUS, 8),
    (CURRENT, 8),
    (SCOPED, 8),
]


def validate():
    if not __debug__:
        raise RuntimeError("Run the archive checker with Python assertions enabled")
    for lock in ("PANEL.sha256", "transfer/LOCK-decimal", "check2/LOCK", "cross/LOCK", "scope-memory.sha256"):
        for line in (HERE / lock).read_text().splitlines():
            digest, filename = line.split("  ", 1)
            assert sha256((HERE / filename).read_bytes()).hexdigest() == digest, filename
    check.main()
    for sha, arms in HISTORY:
        folder = HERE / ("retest-" + sha[:7])
        retest.verify(folder, sha, additional=arms >= 6, cross=arms == 8)
        stats = json.loads((folder / "resources.json").read_text())
        expected = {f"review-scope-{sha[:7]}-{p.stem}" for p in folder.glob("*.jsonl")}
        if arms == 8:
            expected.add(f"review-scope-{sha[:7]}-trace")
            check.check(folder / "accounting.json", accounting.account(folder))
            check.check(folder / "trace-interval.json", trace_grade.compare(folder))
            check.check(folder / "transmission.json", transmission.audit(folder))
        assert {r["slug"] for r in stats} == expected
        assert len(stats) == arms and all(r["sha"] == sha and r["rc"] == 0 for r in stats)
    old = HERE / ("retest-" + PREVIOUS[:7])
    new = HERE / ("retest-" + CURRENT[:7])
    check.check(new / "paired.json", revision_compare.matched(old, new))
    check.check(new / "scope-presence.json", scope_presence.diagnostic(new))
    check.check(new / "context-grade.json", {
        "before": context_grade.review(new / "context-before.ndjson", old / "records.jsonl"),
        "after": context_grade.review(new / "context-after.ndjson", new / "records.jsonl"),
    })
    context = json.loads((new / "context-resources.json").read_text())
    assert [r["sha"] for r in context] == [PREVIOUS, CURRENT] and not any(r["rc"] for r in context)
    scoped = HERE / ("retest-" + SCOPED[:7])
    check.check(scoped / "paired.json", revision_compare.matched(new, scoped))
    check.check(scoped / "scope-presence.json", scope_presence.diagnostic(scoped))
    check.check(scoped / "delivery.json", scope_memory_grade.evaluate(new, scoped))
    deliveries = json.loads((scoped / "delivery-resources.json").read_text())
    assert [r["sha"] for r in deliveries] == [CURRENT, CURRENT, SCOPED, SCOPED]
    assert not any(r["rc"] for r in deliveries)
    failed = json.loads((scoped / "aborted-resources.json").read_text())
    assert len(failed) == 1 and failed[0]["sha"] == CURRENT and failed[0]["rc"] == 1
    aborted = json.loads((scoped / "aborted-first-delivery.ndjson").read_text())
    assert aborted["code"] == "S01" and aborted["revision"] == CURRENT
    assert aborted["original"]["status"] == aborted["repeat"]["status"] == "completed"
    print("Shopping review comparisons, diagnostics and process snapshots verified")


if __name__ == "__main__":
    validate()
