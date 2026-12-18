"""Offline integrity and grade replay across the published shopping review history."""
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import accounting  # noqa: E402
import brand_scope  # noqa: E402
import check  # noqa: E402
import conjunction_grade  # noqa: E402
import context_grade  # noqa: E402
import focus_compare  # noqa: E402
import identity_grade  # noqa: E402
import memory_query_review  # noqa: E402
import merchant_compare  # noqa: E402
import merchant_grade  # noqa: E402
import retest  # noqa: E402
import revision_compare  # noqa: E402
import same_model_grade  # noqa: E402
import scope_memory_grade  # noqa: E402
import scope_presence  # noqa: E402
import selection_history  # noqa: E402
import trace_grade  # noqa: E402
import transmission  # noqa: E402
import upper_count_grade  # noqa: E402
import verify_focus  # noqa: E402

PREVIOUS = "83d5aba569e7e406b62c943bee197e00e7570f70"
CURRENT = "8a16d4267222ad6ce6565302556acd045cf863aa"
SCOPED = "e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9"
HIDDEN = "9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361"
NAMED = "b898c59841575e8a9a2bf29b7237cf3bfeed902f"
MERCHANT = "129ad0b05cef16fd7daa9891b8f21a3c5864c32f"
EXCLUSIONS = "da8943922551d434c62a77efc3579a8b11777217"
HISTORY = [
    ("e547b6aefffbe287afe3dd887a5760416913f36d", 5),
    ("b7dff7307a2766ee80e83df8d1f287278153ce20", 6),
    (PREVIOUS, 8),
    (CURRENT, 8),
    (SCOPED, 8),
    (HIDDEN, 8),
    (NAMED, 8),
    (EXCLUSIONS, 8),
]


def validate():
    if not __debug__:
        raise RuntimeError("Run the archive checker with Python assertions enabled")
    for lock in ("PANEL.sha256", "transfer/LOCK-decimal", "check2/LOCK", "cross/LOCK", "scope-memory.sha256",
                 "upper-count.sha256", "same-model.sha256", "merchant.sha256", "conjunction.sha256",
                 "focus.sha256", "identity.sha256"):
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
    hidden = HERE / ("retest-" + HIDDEN[:7])
    named = HERE / ("retest-" + NAMED[:7])
    exclusions = HERE / ("retest-" + EXCLUSIONS[:7])
    matched = ((new, CURRENT), (scoped, SCOPED), (hidden, HIDDEN), (named, NAMED), (exclusions, EXCLUSIONS))
    for (before, a), (after, b) in pairwise(matched):
        check.check(after / "paired.json", revision_compare.matched(before, after))
        check.check(after / "scope-presence.json", scope_presence.diagnostic(after))
        check.check(after / "delivery.json", scope_memory_grade.evaluate(before, after))
        deliveries = json.loads((after / "delivery-resources.json").read_text())
        assert [r["sha"] for r in deliveries] == [a, a, b, b]
        assert not any(r["rc"] for r in deliveries)
    failed = json.loads((scoped / "aborted-resources.json").read_text())
    assert len(failed) == 1 and failed[0]["sha"] == CURRENT and failed[0]["rc"] == 1
    aborted = json.loads((scoped / "aborted-first-delivery.ndjson").read_text())
    assert aborted["code"] == "S01" and aborted["revision"] == CURRENT
    assert aborted["original"]["status"] == aborted["repeat"]["status"] == "completed"
    for (_, first), (folder, last) in pairwise(matched[1:]):
        for side, revision in (("before", first), ("after", last)):
            graded = upper_count_grade.evaluate(folder / ("upper-" + side + ".ndjson"))
            assert graded["revision"] == revision
            check.check(folder / ("upper-" + side + ".json"), graded)
        upper = json.loads((folder / "upper-resources.json").read_text())
        assert [r["sha"] for r in upper] == [first, last] and not any(r["rc"] for r in upper)
        check.check(folder / "same-model.json", same_model_grade.inspect(folder))
        check.check(folder / "repeat-responses.json", memory_query_review.review(folder))
        parsing = json.loads((folder / "repeat-parsing.json").read_text())
        assert parsing["revision"] == last
        repeat = json.loads((folder / "repeat-responses.json").read_text())
        assert set(parsing["parsed"]) == {x["request"] for x in repeat["details"].values()}
        subject = json.loads((folder / "subject-resources.json").read_text())
        assert len(subject) == 1 and subject[0]["sha"] == last and subject[0]["rc"] == 0
    for (before, _), (after, _) in pairwise(matched[2:]):
        check.check(after / "selection-history.json", selection_history.paired(before, after))
    intermediate = HERE / ("retest-" + MERCHANT[:7])
    for filename in ("README.md", "merchant-resources.json", "merchant.json", "merchant.ndjson"):
        digest = sha256((intermediate / filename).read_bytes()).hexdigest()
        assert f"{digest}  {filename}" in (intermediate / "SHA256SUMS").read_text().splitlines()
    for folder, sha in ((named, NAMED), (intermediate, MERCHANT), (exclusions, EXCLUSIONS)):
        scores = merchant_grade.evaluate(folder / "merchant.ndjson")
        assert scores["revision"] == sha
        check.check(folder / "merchant.json", scores)
        merchant = json.loads((folder / "merchant-resources.json").read_text())
        assert len(merchant) == 1 and merchant[0]["sha"] == sha and merchant[0]["rc"] == 0
    check.check(exclusions / "merchant-compare.json", merchant_compare.compare(named, intermediate, exclusions))
    linked = conjunction_grade.score(exclusions / "conjunction.ndjson")
    assert linked["revision"] == EXCLUSIONS
    check.check(exclusions / "conjunction.json", linked)
    stats = json.loads((exclusions / "conjunction-resources.json").read_text())
    assert len(stats) == 1 and stats[0]["sha"] == EXCLUSIONS and stats[0]["rc"] == 0
    check.check(exclusions / "brand-scope.json", brand_scope.summarize(exclusions))
    identity = identity_grade.grade(exclusions / "identity.ndjson")
    assert identity["revision"] == EXCLUSIONS
    check.check(exclusions / "identity.json", identity)
    stats = json.loads((exclusions / "identity-resources.json").read_text())
    assert len(stats) == 1 and stats[0]["sha"] == EXCLUSIONS and stats[0]["rc"] == 0
    focus = HERE / "focus-8abbcd5"
    verify_focus.verify(focus, "8abbcd5f79fe4715379341d5ee6da7aa94435e55")
    comparison = focus_compare.paired(exclusions, focus)
    check.check(focus / "focus-compare.json", comparison)
    for key, filename, item in (("primary", "focus-grade", "scored"), ("focus", "focus-probes", "job_usage"),
                                ("identity", "identity", "usage")):
        assert comparison["after"][key] == json.loads((focus / (filename + ".json")).read_text())[item]
    print("Shopping review comparisons, diagnostics and process snapshots verified")


if __name__ == "__main__":
    validate()
