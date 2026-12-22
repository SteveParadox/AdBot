# Locked AdBotGym v1 follow-up pair

This comparison uses the [original protocol](evaluation.md) and the [fixed execution configuration](evaluation-results/follow50-heldout-lock.json). The application revisions are `037d7f37781b2b7fd56c224950f774dfc787840e` and `b3e829be6bc2e21ee52f800abd71cc19f3b566e5`. The evaluator starts from `1514472458479b2ff1453cec7c02cad22b9604c6`.

## Prespecified comparison

Run the baseline first and the candidate second. Each receives one trial in a fresh offline container, with no semantic model installation, no remote provider and no network access. Use the original schedule and the same 300 primary probes on each side. The 27 additional attempts per trial are controls for comparative modes. The pair represents 300 distinct probes, 600 primary attempts and 54 additional attempts. Do not tune, retry for a better score, or select the better run.

The primary statistic is exact matches against the fixed independent rubric divided by 300. Absent interfaces and errors remain in the denominator. Record both directions of change, including pass-to-fail regressions. Report shared-interface results separately. A changed response need not change the grade.

Use the original Wilson 95% intervals for proportions. For the paired difference, resample whole reporting domains with replacement 10,000 times using seed 20261222. Preserve both outcomes together for each task, weight the resampled domains by task count and report the 2.5th and 97.5th percentiles of the candidate-minus-baseline difference. These describe sensitivity to domain composition. They cannot represent either repeated executions or future traffic. Domain results can share underlying components and correlated fixtures.

This is a component and bounded-workflow benchmark. A pass can represent a correct refusal, an abstention or an independently supported conclusion. The exact-match fraction cannot establish end-to-end job completion. Frozen release targets remain unchanged. The original concealed sample had earlier independent baseline measurements. This is a new revision pair on that same protected sample, without a claim that the evaluator has never used it.

Publish aggregate outcomes and receipt hashes only. Keep case IDs, inputs, keys, individual answers, detailed failure traces and full raw receipts outside the repository.
