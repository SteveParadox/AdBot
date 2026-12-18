# PR 40 recheck of Boolean restrictions

**Resolved.** The [final recheck](../final/README.md) verifies that `36ca649` fixes both false publications. A separate comparison records conservative handling of affirmative replies.

**Hold `46c998602302e5d423a2f51b48a421d234118339`.** All prior controls now pass. A new comparison isolates two full-sentence confirmations that lose their restrictive heading and receive an incorrect completion receipt.

The reviewed backend tree is `c617365a182a679c1988c7f32885398e57d8147e` with `membership-v10` and `paired-v21`. Relative to `860bf9ca9a4917ac557551cb5075dcf3f5044391`, the runtime changed the qualifier parser and policy versions. Explicit Boolean restrictions now account for leading negation and exclusivity. Statements under arbitrary headings can veto unrelated direct approvals.

| Public diagnostic | Result |
| --- | --- |
| [Original 80 placements](summary.json) | 80/80 in each arm, zero wrong directory receipts |
| [Restriction placements](changes.json) | 36/36 in each arm, all comparators approved, zero regressions on this panel |
| [Withdrawals with local models](boundaries-native.json) and [without](boundaries-disabled.json) | 12/12 in each mode for inline, separate and projected evidence |
| [Disabled upgrade](upgrade.json) and [installed re-observation](reobserve.json) | 3/3 in each mode, prior provider charges preserved |
| [Earlier heading answers](referents-r9.json) and [new heading answers](referents-r10.json) | 6/6 before, 4/6 after |

Each of the first two arms is a repeated rendering of the same underlying controls. The [raw browser](directory.json), [raw structured](structured.json) and [new placement](roles.json) records were graded by the unmodified earlier scripts. The [remaining regrade](recheck.json) covers withdrawal, restoration and heading-answer controls. These synthetic tests do not establish independent real-world rates.

## New regression

The [six answers](referents.tsv) were fixed before their first execution at `4842c9fe14287626fb87e1fcb60815f37fdedfc4`, SHA-256 `58c1083de8effc41617a12b64ce37d95037aa95a084c8b3ce8d4da6061448c0c`. The target row states “Pico is a pressure gauge.” with a field “Accessory only”. Both versions withhold the match for “Yes”, “Confirmed” and “That is correct.” and keep it for “No”. Only the new version approves “It is confirmed.” and “This is correct.”. In both cases the directory result includes Pico and passes the restored publication check despite the adverse or ambiguous qualifier. The structured pre-verification decision also approves Pico.

In `backend/app/agent/qualifiers.py` lines 68–85, the new full-sentence branch can replace an existing restrictive heading with the sentence subject before evaluating the heading. A pronoun or affirmation in a cell can refer back to the predicate in that heading. Dropping the predicate turns its confirmation into unrelated metadata. Preserve the heading's scope when interpreting a dependent answer. If the reference is ambiguous, withhold a decisive judgment. A separate statement of counterevidence must still be checked.

This [narrow probe](referents.py) uses two synthetic observed card records and a digest-checked typed capture. It exercises production collection, direct classification, restoration and receipt checks. It uses neither model inference nor a browser. The verify plan step is held complete. The structured result stops at classification. A published structured answer is unmeasured.

## Reproduction

Use the [parent environment and commands](../README.md) with candidate backend `C`, previous backend `B`, cached v6 checkpoint `V6_STATE` and this recheck directory `R`. Browser probes run with page network access blocked. No broader benchmarks were rerun here.

```sh
D="$R/.."
P="$D/../../release40"
V="$D/../../v5"
OUT="$(mktemp -d)"
for arm in structured directory
do
  nice -n 12 python -IB "$P/sensitivity.py" "$C" installed "$arm" > "$OUT/$arm.json"
done
python -IB "$P/grade.py" "$OUT" > "$OUT/summary.json"
nice -n 12 python -IB "$D/clauses.py" "$C" > "$OUT/roles.json"
python -IB "$D/compare.py" "$D/verify-r9.json" "$OUT/roles.json" > "$OUT/changes.json"
nice -n 12 python -IB "$V/boundaries.py" "$C" --no-inference > "$OUT/boundaries-disabled.json"
nice -n 12 python -IB "$V/boundaries.py" "$C" > "$OUT/boundaries-native.json"
nice -n 12 python -IB "$R/../../upgrade.py" "$C" < "$V6_STATE" > "$OUT/upgrade.json"
nice -n 12 python -IB "$R/../../upgrade.py" "$C" --installed --repeat-page < "$V6_STATE" > "$OUT/reobserve.json"
nice -n 12 python -IB "$R/referents.py" "$B" > "$OUT/referents-r9.json"
nice -n 12 python -IB "$R/referents.py" "$C" > "$OUT/referents-r10.json"
python -IB "$R/regrade.py" "$OUT" > "$OUT/recheck.json"
python -IB "$R/regrade.py" "$R" | cmp - "$R/recheck.json"
cd "$C"
nice -n 12 python -B -m pytest -p no:cacheprovider -q --tb=short --disable-warnings \
  tests/test_record_qualifiers.py::test_restriction_in_heading_obeys_the_observed_answer \
  tests/test_record_qualifiers.py::test_independent_heading_does_not_hide_a_restrictive_value \
  tests/test_record_qualifiers.py::test_negative_determiner_does_not_change_an_unrelated_object_or_authorize_a_match \
  'tests/test_membership_attachment.py::test_disputes_and_unresolved_references_cannot_be_released_for_rejection[We sell freight elevators. The policy states that only stairs are provided.]' \
  'tests/test_membership_attachment.py::test_disputes_and_unresolved_references_cannot_be_released_for_rejection[We used to sell freight elevators. Our current offering is unknown.]' \
  'tests/test_membership_calibration.py::test_a_secondary_or_denied_object_is_not_an_offer[A field microscope is not included.]' \
  'tests/test_membership_relations.py::test_competing_current_claims_and_missing_requirements_abstain[approved training-Training program. Ask which accreditations are included.]'
```

Fifteen focused regression tests passed with three warnings in 1.92 seconds. All three archived summaries regraded byte for byte. The new two-case regression is outside that pytest selection.
