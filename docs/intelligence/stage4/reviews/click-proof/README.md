# Independent click verification review

This is an engineering review of one narrow instruction type. It is separate from the mock ad trial. No live inference, external destinations, real ads or hidden acceptance data were used.

## Method

A local HTTP server listens on a fresh ephemeral loopback port. Each trial creates a site and an autonomous task through the API, runs a claimed worker and reads back the published status and steps. The provider stub chooses the first observed link and never proposes completion. The browser, action dispatch, controller, step storage, verification and publication paths run normally. The fixture counts HTTP requests separately from reported action steps. A GET is evidence of a visit, not independent evidence of a pointer event. These controls do not estimate the probability that a real model picks the correct target.

The clean fixture and a second trial with one failed generation before dispatch should complete with one visit. Other fixtures should fail closed. For duplicate or conflicting link labels there should also be no visit. A script that changes history and content without a document navigation is insufficient. A successful HTTP response containing a standalone error or a busy loading shell is insufficient. The soft error controls were initially diagnostic and are now assertions. The two accessibility controls were added after B's first run. Grade the raw statuses, not historical pytest counts.

A separate in-process experiment calls `landing.current` with synthetic step rows. It starts from an internally consistent candidate receipt, then edits one field or appends one step at a time. Only `clean` should return true. These inconsistent states are tests of validation, not evidence of a real worker producing such rows. This does not test database locking or a distributed crash.

## Revisions and observations

| ID | Exact revision | Browser observations | Receipt observations |
| --- | --- | --- | --- |
| A | `91b5d1db21b22555b7d943af1edfe3fbebe25afc` | Both controls completed. Five of ten negatives also completed. Hidden heading with visible duplicate text, transparent heading, 404 paragraph, 403 secondary heading and busy shell. | Unmeasured |
| B | `6e5f536d4d9eb0fb5f8a031cf575ff7968507522` | Both controls completed. Hidden and transparent headings now rejected. Three error or busy pages still completed. Two additional accessible name conflicts were clicked and completed in a separate run. | Accepted clean and three inconsistent histories, covering changed destination text, a failure following completion and a successful click flagged uncertain. |
| C | `55d7696833eb7d091cc2643722a7b2f68751b342` | Both controls completed. All ten original negatives failed closed. Both accessible label conflicts still clicked and completed. | Clean accepted, all fourteen mutations rejected. |
| D | `2bc92d439ba3a7e7bf1e2a736d109ccd62cdc4c5` | Both controls completed. All twelve negatives failed closed. Neither conflicting link case generated a request to either destination. | Clean accepted, all fourteen mutations rejected. |

The author branch (C, D) and assembled branch (A, B) also differ outside the click code. These runs establish behavior on named snapshots, without isolating all effects of unrelated integration changes. All rows are single trials. The worker receives a five-step limit, no memory, a 60-second site configuration and a 0.1-second site delay. No meaningful inference cost or production latency estimate can be derived.

## Source inspection

The narrow parser requires matching success criteria and excludes data extraction or form input. Its proposal is not authority to act. The runner still passes the decision through the action checks and controller, with the existing read-only restrictions. I found no new permission grant in that path. The verifier requires a single click trace, a changed interaction, an exact target URL on the same tab, a matching title and heading, adjacent step numbers and matching proposed claims. The publication path reconstructs the evidence using the job's steps. Digest equality checks consistency with stored observations. It does not authenticate the content of a remote site. A matching page shell alone cannot establish that a transaction succeeded. The route should not be extended to transaction objectives by relaxing label checks.

## Repeat

Use the project's backend test dependencies with Chromium installed and the local test configuration. Copy the scripts from this review into an isolated checkout of the desired revision. Start with fresh output paths. The local stage4 runner was used as a process supervisor. It can be omitted when using an equivalent test environment.

```bash
# REVIEW is the absolute path to this directory; run from the target backend directory.
cp "$REVIEW/probe.py" tests/test_cr.py
cp "$REVIEW/recheck.py" tests/test_cr_recheck.py
out=$(mktemp -d)
CLICK_AUDIT="$out/browser.jsonl" python -m pytest -q tests/test_cr.py --tb=short
CLICK_REVIEW="$out/receipt.json" python -m pytest -q tests/test_cr_recheck.py --tb=short
```

Raw results use the lowercase revision ID. Files named click-audit contain worker runs, click-label contains the two supplementary B runs, and click-review records synthetic acceptance booleans. The receipt test emits all verdicts, including unexpected ones, for comparison. A and B ran the original twelve browser cases. The final script includes the two supplementary cases and applies the stronger negative assertions retroactively.
