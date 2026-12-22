# AdBot autonomous intelligence studies

**Hold the release.** [The reliability follow-up](resumed-review/README.md) compares main including #43 through #47 against #50. The [independent held-out pair](evaluation-follow50.md) found 224/300 exact outcomes on each revision. [New adverse cases](reviews/assembled/README.md) exposed unsupported event claims. The offline classification branch has its own unresolved generalization gate.

## Start here

1. [Architecture audit](architecture-audit.md) traces the path from a request to durable decisions, evidence, approval, verification and learning. It includes concrete false successes, follow-up controls and outstanding integration risks.
2. [Reproduced baseline](baseline/README.md) identifies the main and #40 starting commits, test partitions, commands and the unmodified directory workflows. [Public-site comparison](external/README.md) distinguishes task status from answers matched to cited excerpts.
3. [AdBotGym protocol](evaluation.md) specifies eligibility, grading, ablations and statistical limits. [Evaluation ledger](evaluation-ledger.md) records development and validation trials. [Long-horizon protocol](acceptance-horizon/PROTOCOL.md) treats a full job as the unit of analysis.
4. [Independent review](reviews/README.md) links original adverse tests and replays. [Delivery review](reviews/delivery-retest/README.md) includes a retained expectation disagreement. A damaged modern receipt is withheld. Genuine legacy receipts have separate controls.

The earlier evidence snapshot joins `0a93c38de96347ea5606547115b609f124e3b6cc` to evaluation PR #46 at `b7c56931ad05e6cca44c53132b33c9d9db861363`. These two trees agree on the runtime, dashboard and evaluation code. The application represented here has the same backend as `d7cb67e918f18be61bfae74b57ad8fef2dd1a3a7`. Individual experiments cover different historical revisions. Use the SHA on each report when replaying it.

## Review by question

| Question | Implementation studies and independent checks |
|---|---|
| How are objectives, budgets and recovery bound to plans? | [Checked reasoning](reasoning/README.md), [adaptive execution](adaptive-execution/README.md), [resumption](plan-durability/README.md), [lease recovery](lease-review/recovery.md) |
| Which website actions can proceed? | [Interaction](browser/README.md), [navigation](navigation/README.md), [observation cost](observer-efficiency/README.md), [effects](reviews/effects/REVIEW.md) |
| Does an answer meet all its obligations? | [Research](research/README.md), [source constraints](source-constraints/README.md), [offers](shopping/README.md), [data and drafts](deliverables/README.md), [partial outputs](reviews/partial-scope/README.md) |
| What may be learned and reused? | [Memory](memory.md), [review](learning-review/audit.md), [recovery learning](recovery-learning/README.md), [skill validation](skill-validation/README.md), [transfer](skill-transfer/README.md) |
| When does coordinated review help? | [Specialist comparison](team-review/README.md), [coordination](coordination/README.md), [cancellation](coordination-cancellation/README.md), [interrupted review](reviews/coordination/REPORT.md) |
| Where is resource use accounted for? | [Providers](providers/README.md), [independent review](providers/independent-review.md), [queue measurements](throughput/README.md), [operator view](dashboard.md) |

## Reproduction and limitations

Use a full checkout containing the ancestors of the evidence branch. From the repository root run `python -IB docs/intelligence/stage4/verify_archive.py`. At this checkpoint it verifies 646 checks across 27 explicitly committed manifests, including repeated references. The initial transfer study committed its transport at `0fdbcfea90c0addaa889b5f9c688c1d36d33bed6`. The later decimal review changed the transport in `457d6a83b94393f71be24e0cd65dad42fa5ede86`. The historical manifest reads the earlier files from Git. The current manifest checks the decimal version in the working tree. The integrity check does not regrade model outputs or check every artifact in this directory.

Reproduce each experiment with its own instructions. Keep deterministic results, simulated providers, loopback browsers and authorized external measurements separate. Counts in overlapping panels, repeated trials or separate database runs must not be added as independent tasks. A public regression replay cannot replace a fresh held-out evaluation. Reported zeroes apply only to the tested samples. Unmeasured acceptance targets remain unverified.
