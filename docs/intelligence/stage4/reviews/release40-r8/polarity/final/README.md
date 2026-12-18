# Final check of restrictive headings

**The two false publication cases identified at `46c998602302e5d423a2f51b48a421d234118339` are resolved.** This independent check ran directly on `36ca649ea54fe175e8b8c36fbed31fa9fb7c8954`. Its backend tree `a071d8d7ebf4528af3c818672a870fee6e77cb25` is identical to that of `71f4f28a9248aa79a49c8927c10836da57543710`. Policy versions are `membership-v11` and `paired-v22`. No material publication blocker remains in this review. Some affirmative statements are now withheld.

The change checks the heading and value together before examining a complete sentence in the value. A restrictive heading can veto a positive statement. An independent restrictive statement still receives scrutiny under a neutral heading. The earlier implementation replaced the heading while reading statements, which could erase its adverse meaning. Both verdict versions were updated.

| Frozen public checks | Observed result |
| --- | --- |
| [Six answers to the restrictive heading](referents.json) | 6/6 correct in both interfaces, previously 4/6 |
| [Original 80 placements](summary.json) | 80/80 in each interface, all comparator records accepted |
| [36 clause placements](changes.json) | 36/36 in each interface, all comparator records accepted |
| [Withdrawals with models](boundaries-native.json) and [without](boundaries-disabled.json) | 12/12 per representation in each mode |
| [JSON restoration](upgrade.json) and [re-observation](reobserve.json) from v6 | 3/3 in each mode, prior charges preserved |

The [directory](directory.json), [structured](structured.json) and [clause](roles.json) inputs were replayed by the original runners. Neither directory panel produced a wrong publishable record. Browser requests were blocked and the planning verify step was held complete. Structured decisions were observed before final model verification. These are correlated development controls. They cannot establish population error rates or unseen-category performance. The full regression suite was outside this independent recheck.

## Remaining limitation

A [small coverage comparison](confirmation.py) crossed the same three previously recorded pronoun replies with three positive headings and one adverse heading. With no provider or CPU model, the [previous build](confirmation-before.json) preserved 6/9 positive combinations and wrongly approved 2/3 restrictive combinations. The [new build](confirmation-after.json) preserved 3/9 positives and approved 0/3 restrictive combinations. Directory and structured results agreed in all twelve combinations.

Under “Claim status”, “Description valid” and “Actual pressure gauge included”, the answer “This is correct.” now produces unknown. “That is correct.” already produced unknown. “It is confirmed.” continues to permit the original direct claim. The same short expressions under “Accessory only” now all prevent approval. This comparison isolates conservative behavior when the parser cannot bind an affirmative answer to its subject. Future improvements should retain the heading's polarity when interpreting a reply. The three withheld affirmations repeat one phrase and do not estimate general retrieval loss.

## Verification

Use the [preceding recheck's commands and environment](../recheck/README.md) to reproduce the original panels, substituting the candidate backend for `C` and the previous backend for `B`. Keep `D` set to the parent polarity directory, `R` to its recheck directory and `P` to the original release40 directory. Use `F` for this final archive. Compare the new clause results against the immediately preceding candidate. The following commands replace the earlier referent and comparison invocations.

```sh
nice -n 12 python -IB "$R/referents.py" "$C" > "$OUT/referents.json"
nice -n 12 python -IB "$F/confirmation.py" "$B" > "$OUT/confirmation-before.json"
nice -n 12 python -IB "$F/confirmation.py" "$C" > "$OUT/confirmation-after.json"
python -IB "$D/compare.py" "$R/roles.json" "$OUT/roles.json" > "$OUT/changes.json"
python -IB "$F/check.py" "$OUT" > "$OUT/recheck.json"
python -IB "$P/grade.py" "$F" | cmp - "$F/summary.json"
python -IB "$D/compare.py" "$R/roles.json" "$F/roles.json" | cmp - "$F/changes.json"
python -IB "$F/check.py" "$F" | cmp - "$F/recheck.json"
```

The scripted checks used the same six answers and exact v6 input bytes from the prior recheck. The supplementary comparison was fixed at `93d565af2830747682177b626c6490e16f660727` before its first run. All three archived summaries regraded byte for byte. [The final regrade](recheck.json) records the withdrawal, restored-state and answer checks.
