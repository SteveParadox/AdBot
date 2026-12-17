"""Replay separately disclosed self-review examples through the frozen diagnostic grader."""

import argparse
import json

import measure


def replay(revision):
    sha = measure.git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    metrics = measure.run(sha)
    print(sha, metrics["first_trial"])
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revisions", nargs="+")
    args = parser.parse_args()
    measure.PANEL = measure.HERE / "review-v1.json"
    data = [replay(revision) for revision in args.revisions]
    (measure.HERE / "review.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
