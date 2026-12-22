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

## Review of membership v19

Candidate `b8d48e1516d7a4bbec684a099bd7b86f5d71ae28` correctly withheld every unsupported inclusion in the existing panels. It still directly confirms a contested claim expressed as a full sentence, and five new examples become unsupported inclusions. **Keep this correction under review.**

I read the candidate patch and froze [12 additional contrasts](supplement.tsv) at `f94dfcf5f8f9f407c85ea6093f9b24d36720db06` before executing v19. These deliberately stress one nominal phrase. When an adjacent project could be a synonym, a prototype or an unfinished version of the offering, the judgment is unknown. There is no independent confirmation of current availability. A clearly distinct component such as a cup holder does not invalidate an otherwise sufficient direct statement. As before these are the reviewer's judgments, on development data.

| Panel | Assets | v18 correct | v19 correct | v18 unsupported | v19 unsupported |
|---|---|---:|---:|---:|---:|
| Initial 32 | Disabled | 16 | 22 | 3 | 0 |
| Initial 32 | Installed | 18 | 23 | 3 | 0 |
| Follow-up 16 | Disabled | 6 | 12 | 8 | 0 |
| Follow-up 16 | Installed | 6 | 12 | 8 | 0 |
| Supplement 12 | Disabled | 8 | 4 | 3 | 8 |
| Supplement 12 | Installed | 8 | 4 | 3 | 8 |

* **Narrow veto.** Row 40 now withholds, but 49–51 all match directly on both revisions. Adding “This is”, “We offer” or “In stock” alongside the same unresolved disagreement about the power source defeats the bare-noun comparison in `qualified_text`. An affirmative sentence alone cannot resolve the contradiction. Row 52 is the control with a paint color dispute. The stronger veto also loses 13, 36, 37, 42 and 48, plus 16 with installed assets. Parking, opening hours, paint and salary are outside these requests.
* **Project ambiguity.** The candidate recovers the new cup holder control (57), while the demonstrative (58) and repeated phrase (59) still withhold correctly. But 53–56 and 60 become direct matches. “Only the prototype is being developed” and “A battery-powered lift truck is being developed” can concern the same electric forklift. The new early return in `_availability` infers independence from disjoint terms. Reserve that conclusion for independently grounded evidence of a different referent. In its absence preserve uncertainty even at a cost to recall.
* Every unsupported decision on the supplement takes the direct path in both modes. Replacing an inference model cannot correct those decisions.

To replay, set V18 and V19 to clean checkouts at the two exact candidate revisions. Use the original Python environment from above. Run from the review directory. The files under [v19](v19/) are the raw outputs. The initial and follow-up v18 counts above use the earlier retained files.

```sh
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for mode in disabled installed; do
  export ADBOT_OFFLINE_SEMANTICS="$mode"
  python -IB check.py "$V18" supplement | diff - "v19/supplement-$mode-scope18-replay.json"
  for panel in panel followup supplement; do
    python -IB check.py "$V19" "$panel" | diff - "v19/$panel-$mode-union40c.json"
  done
done
python -IB compare.py
```
