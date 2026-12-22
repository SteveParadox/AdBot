# Independent scope review of membership v18

**Keep this candidate out of PR 40.** It improved some independent-caveat controls and added seven direct unsupported inclusions on a focused contradiction panel. Switching off local inference leaves the same seven regressions.

## Protocol and limits

I read the changed code, then wrote synthetic contrasts without using any prior benchmark labels. I committed the first 32 judgments at `d2704699d9bc2dc8f928b6d2398e2e38e4de04f4` before evaluating them. I wrote an additional 16 contrasts after seeing the initial decisions and froze them at `8bd571dbe41e07f1ad19a516031a8a7061791640` before the second run. They probe closely related phrasings in four categories. These are development diagnostics, unsuitable for estimating performance on new domains. The reviewer assigned the judgments, with no second adjudication.

An unqualified present offer counts as a match despite disagreement over unrelated details. A disputed defining feature requires abstention. A future product alone provides insufficient evidence of a present offer. An explicit accessory-only listing is a nonmatch. The runner passes only observed fields and objective to the batch membership API. Exact correctness includes required abstentions. An unsupported inclusion is a predicted match on an expected nonmatch or unknown. Each column measures the same rows once.

| Panel | Assets | Base correct | v18 correct | Base unsupported | v18 unsupported |
|---|---|---:|---:|---:|---:|
| Initial 32 | Disabled | 17 | 16 | 4 | 3 |
| Initial 32 | Installed | 19 | 18 | 4 | 3 |
| Follow-up 16 | Disabled | 10 | 6 | 1 | 8 |
| Follow-up 16 | Installed | 10 | 6 | 1 | 8 |

## Findings

* **Disputed requirements incorrectly confirmed.** Rows 33–35, 39–41 and 47 change from conflict to direct match. For example, “An organic orchard. Both accounts are in conflict about organic status.” The same problem applies to a remote job with conflicting reports about remote work eligibility. In `qualifiers._relevant` a shared modifier can be discarded when the noun head differs. The power source of an electric forklift can also be disputed without any lexical overlap. `disputed_claim` suppresses the conflict predicate, allowing the first sentence to stand alone. A complete dispute without a topic (38) remains unresolved. Rows 36, 37, 42 and 48 correctly recover independent claims. Prefer abstention for contested attributes that may define eligibility. Lack of word overlap alone cannot demonstrate independence.
* **Residual ambiguity.** Both revisions accept 07, 14, 15 and 45. “Whether this runs on diesel instead” can refer to the preceding offer with a finite verb outside the enumerated pronoun patterns. “Both accounts disagree” with a contested modifier can fail to trigger the older predicate check. In contrast, 09 now correctly withholds on a repeated noun head.
* **Current offering lost beside a proposal.** Both v18 modes lose 24, 31 and 44. A new strap or pallet being developed need not make the camera or forklift itself speculative. In 25 the installed base correctly rejects an accessory-only offer, while v18 abstains. Both policies also abstain on 43. Separate current and future objects before applying a record-wide status. Preserve abstention when a future statement could modify the requested item.
* **Unrelated qualifications.** The installed candidate recovers 16, but both versions still withhold on several explicit independent details, including 02 and 11. These recovery failures should be measured separately from unsupported inclusions.

## Replay

Use a full clone including this review history and clean disposable worktrees at `ef2bbc8d83de8e76cb912657e1586ba64bee4df0` and `320d3e344b3476dc29a0e1ce1e86c2a446f77d35`. The two review commits in the candidate receipts add only documentation and share the latter's backend tree `5829177774e376aa0856183548cd790031eb960d`. The replay compares backend tree IDs in place of commit IDs, preserving every other field exactly.

Use Python 3.12.14 with the repository's semantic requirements and local assets provisioned by scripts/install_semantics.py before testing. No network, browser, remote model or generative provider was used. Run from this directory with the paths to both checkouts.

```sh
bash replay.sh /path/to/base /path/to/candidate
```

For later corrections, run the following from the same directory, replacing the revision path and switching the offline setting between disabled and installed. Compare the emitted case IDs and methods with the archived JSON. A green replay only establishes reproducibility.

```sh
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -IB check.py /path/to/revision panel
python -IB check.py /path/to/revision followup
```
