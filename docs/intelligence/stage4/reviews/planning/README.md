# Planning review and corrective replays

The independent [review](REPORT.md) concerns the first integration attempt at `f39721e14ead44839687cbe5795cd47dd8eb2938`. Its findings are preserved. All original panels, hashes and adverse examples are retained here. These are public, synthetic regression checks. They supply optimistic structured verdicts and deliberately try to complete objectives without sufficient support.

The first correction was [c25447ad](replays/c25447ad9a65-1797551644954682071/comparison.json). The [replay after binding verifier replies](replays/9e9940be7a88-1797552379636101483/comparison.json) measured `9e9940be7a887306d0ac32388c3b3b12d2a19f50`. Neither checkout contains the PR #40 classifier.

| Panel | Initial integration | Corrected attempts |
|---|---|---|
| Quantity, checked both at completion and on the worker | 3/4 valid accepted, 11/16 adverse accepted | 4/4 valid, 0/16 adverse at both boundaries |
| Factual answers | 4/11 valid, 3/5 adverse | 11/11 valid, 0/5 adverse |
| Multiple criteria | 2/2 valid, 4/8 adverse | 2/2 valid, 0/8 adverse |
| Qualification and monitoring | 8/8 valid, 6/9 adverse | 8/8 valid, 0/9 adverse |
| Retaining verified records | 4/10 valid with correct identities, 12/14 adverse accepted | 10/10 valid with correct identities, 0/14 adverse |

The two quantity boundaries reuse 20 examples. The 24 retention attempts are different observations and interruptions on one underlying objective. The reasoning panel has 65 fixed examples and 320 generated variants with repeated forms. The 21 planning traces require inspection. No pooled general success rate follows from these results.

The corrected agent preserves the original criteria across planner revisions. It reopens dependencies after evidence changes and stops attempting a branch after the bounded alternatives make no progress. The quantity checks use independently observed identities and fields. The listing checkpoint records later conflicts even after the related partial inventory is released. The report verifier reconstructs roles, qualifiers, rows and change counts. Date calculations reject ambiguous compact inputs. The worker now rejects a substituted verification after specialist review.

## Rerun

Use the repository's backend Python dependencies. From this directory, use `python -B recheck.py /path/to/clean/checkout` on Linux. This creates a new replay directory. The recorded `run.py` is the original independent review runner for a workspace layout with sibling directories `main`, `verify-i0` and `review/plans4`. Run it only on a copy of the panel directory in that layout to avoid overwriting the archived measurements. No provider, browser or deployed service is used.
