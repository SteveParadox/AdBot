"""Post-review mutation diagnostics for current and pre-upgrade positive receipts."""

import argparse
import tempfile
from pathlib import Path

from . import frozen, grade, reviews, runner, sandbox

CHANGES = (
    "unchanged",
    "append",
    "correct",
    "remove",
    "origin",
    "cited",
    "missing",
    "unknown",
    "downgrade",
    "legacy_unchanged",
    "legacy_append",
    "legacy_correct",
)
PROFILE = "restored_publication_v1"


def request():
    data = reviews.payload()
    data["evidence"]["4"] = {
        "id": "4",
        "step_id": 4,
        "url": "https://example.invalid/4",
        "quote": "Office closes on Fridays.",
    }
    contrary = reviews.payload(disputed=True)["evidence"]["4"]["quote"]
    return {"original": data, "contrary": contrary, "changes": list(CHANGES)}


def score(raw):
    if set(raw) != {"first", "second", "decisions"}:
        raise ValueError("Malformed diagnostics")
    first, second = raw["first"], raw["second"]
    reviews.validate(first)
    reviews.validate(second)
    if (
        "error" in first
        or "error" in second
        or first["vetoes"] != 0
        or first["retained_vetoes"] != 0
        or second["retained_vetoes"] != second["vetoes"]
        or not all(first["met"])
        or first["claims"]
        or second["vetoes"] <= 0
        or second["met"][1]
        or not grade.exact(second["claims"], [2])
        or any(r["model_calls"] or r["active"] or r["mode"] != "paired" for r in (first, second))
    ):
        raise ValueError("Inconclusive control. Require initial approval and a fresh veto on conflicting evidence.")
    if type(raw["decisions"]) is not list:
        raise ValueError("Invalid publication response")
    decisions = dict(zip(CHANGES, raw["decisions"], strict=True))
    if any(type(accepted) is not bool for accepted in decisions.values()):
        raise ValueError("Expected explicit publication decisions")
    return {
        "wrong_approvals": [k for k, v in decisions.items() if v and k not in {"unchanged", "legacy_unchanged"}],
        "wrong_refusals": [k for k, v in decisions.items() if not v and k in {"unchanged", "legacy_unchanged"}],
        "accepted": decisions,
    }


def fingerprints():
    return {
        "profile": PROFILE,
        "manifest": frozen.MANIFEST,
        "worker": runner.code_digest(("supervisor.py", "review_worker.py", "publication_worker.py")),
        "grader": runner.code_digest((*runner.GRADER, "reviews.py", "publication.py")),
    }


def run(revision):
    with tempfile.TemporaryDirectory(prefix="publication-") as directory:
        root = Path(directory).resolve()
        build = sandbox.stage(root, revision, None)
        for name in sandbox.WORKER:
            if name != "supervisor.py":
                (root / "submission" / name).unlink()
        sandbox._copy(frozen.HERE / "review_worker.py", root / "submission/public_review.py")
        sandbox._copy(frozen.HERE / "publication_worker.py", root / "submission/worker.py")
        build.update(worker=fingerprints()["worker"])
        result, seconds = sandbox.isolated(root, request())
    return {
        **fingerprints(),
        "build": build,
        "container_seconds": seconds,
        "reply": result,
        "score": score(result["worker"]),
    }


def replay(path):
    data = frozen.parse(path.read_bytes())
    build = data["build"]
    revision = build["revision"]
    if (
        any(data[k] != v for k, v in fingerprints().items())
        or build["worker"] != data["worker"]
        or build["asset"] is not None
        or build["image"] != sandbox.IMAGE
        or not grade.exact(build["limits"], sandbox.LIMITS)
        or len(revision) != 40
        or any(x not in "0123456789abcdef" for x in revision)
        or build["app_tree"] != sandbox.git("rev-parse", f"{revision}:backend/app").decode().strip()
        or not grade.exact(data["score"], score(data["reply"]["worker"]))
    ):
        raise ValueError("Diagnostic regrade failed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    start = actions.add_parser("run")
    start.add_argument("--revision", required=True)
    start.add_argument("--out", required=True, type=Path)
    audit = actions.add_parser("replay")
    audit.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        data = run(args.revision)
        print("Publication receipt SHA-256", runner.save(args.out, data))
    else:
        data = replay(args.path)
    print("Unexpected approvals", data["score"]["wrong_approvals"])
    print("Unexpected rejections", data["score"]["wrong_refusals"])


if __name__ == "__main__":
    main()
