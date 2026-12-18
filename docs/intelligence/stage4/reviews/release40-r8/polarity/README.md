# PR 40 clause polarity recheck

**Follow-up.** The [Boolean recheck](recheck/README.md) shows the original restrictions fixed in `46c9986`. It also documents two new cases in which a full-sentence confirmation loses its adverse heading.

**Hold `860bf9ca9a4917ac557551cb5075dcf3f5044391` for the remaining wrong publications.** This repair corrects all four reported regressions, including two unintended model dispatches, and preserves the earlier qualifier panel. The original and revised parsers both mistake certain restrictive Boolean headings for neutral metadata. This loses material evidence before the membership assessment.

The comparison uses `fba31abb2923ed4814579798e5d83ead1840af30` and `860bf9ca9a4917ac557551cb5075dcf3f5044391` (backend tree `dbb476b2a6bf1a83acdc0c18dd793ac5d2384182`, `membership-v9`, `paired-v20`). The candidate changed the qualifier parser and the two policy versions. Both applications used the environment described in [the initial review](../README.md), with generation and fallback disabled. Chromium worked entirely offline. All new diagnostic controls used zero local inference pairs.

## Existing regressions

Exactly four cases failed on the earlier revision in a focused 38-case selection. The same selection passed all 38 on the candidate. Nine new implementation tests also passed. Each pytest invocation reported three warnings.

| Evidence excerpt | Before | Candidate |
| --- | --- | --- |
| “We sell freight elevators. The policy states that only stairs are provided.” | Match | Unknown |
| “We used to sell freight elevators. Our current offering is unknown.” | Attempted to score with the sentinel model | Unknown |
| “A field microscope is not included.” | Unknown | Nonmatch |
| “Training program. Ask which accreditations are included.” | Attempted to score with the sentinel model | Unknown |

The [unchanged release40 diagnostic](../../release40/protocol.md) accepted every adequate target, rejected all adverse approvals and kept all comparison rows in both the [directory](directory.json) and [structured](structured.json) arms. These were 80 executions per arm with 20 repeated qualifiers. The [regrade](summary.json) includes latencies. The original saved v6 JSON checks also passed all three cases both [without local models](upgrade.json) and [with the same page re-observed using the installed configuration](reobserve.json). Prior charges remained intact. No stale false publication survived.

## Remaining evidence loss

The new [labels](roles.tsv) and [protocol](protocol.md) were frozen before evaluation at `32d9e4d8a34edd2b533e3ca7fbe1dd2198c65c97`. SHA-256 of the TSV is `1d5a4120be19ed26989272981403f6e2b3aa5ea41e610a537ed1c73349a8cd9b`. The 18 qualifiers include nine adverse and nine adequate. Each appeared twice, once with pressure gauges and once with camping tents. These are public development controls chosen after code inspection. Repetitions do not constitute independent estimates for unseen categories.

| Result | [Earlier build](verify-r8b.json) | [Candidate](verify-r9.json) |
| --- | ---: | ---: |
| Wrong complete directory answers passing the restored publication check | 18/18 | 8/18 |
| Wrong structured approvals before final verification | 18/18 | 6/18 |
| Adequate targets approved in each arm | 16/18 | 16/18 |
| Vale comparator matches, directory | 36/36 | 36/36 |
| Vale comparator matches, structured | 32/36 | 32/36 |

The [comparison](changes.json) shows no newly wrong target decisions on this panel. Five adverse qualifiers improved in the browser and six in structured classification. The following shared defects remain material.

* **IDs 02, 05 and 08.** The two-card catalog states “Pico is a pressure gauge.” and then “No pressure gauges supplied: Yes”. Another variant reads “Only storage boxes included: Yes”. A third says “Only tarpaulins available: Yes”. The candidate approves Pico in all three cases after trimming the field from the evidence view. An identical structured qualification is also discarded. The output of `qualified_text` on these fields is the empty string, representing metadata. A conflict would produce null.
* **ID 17.** The sentence “Only storage boxes are included.” blocks the claim when labeled “Notes”. When prefixed by “Qualification” the card still passes. The structured representation catches this one. `qualifiers._field` checks the owner for restrictions under bare text and a small set of note headings. An arbitrary heading can leave a restricted proposition unexamined in the card.
* **ID 06 and several comparison records.** Answering “No” to the negative heading “No pressure gauges supplied” fails to preserve an already valid direct identity. Some readers may find a negative field with a negative answer ambiguous. The material false positives above also occur on affirmative answers and positive exclusive statements.

Treat the meaning of the whole predicate as a prerequisite to discarding metadata. A restriction expressed by a heading must retain its scope when a Boolean value supplies the polarity. A heading alone must never establish a positive identity. Preserve the distinction between an unrelated object's status and an assertion restricting the inventory to another object. Inspect restrictive clauses embedded in values even under unfamiliar headings. Continue invalidating previously saved votes when changing policy.

The [runner](clauses.py) passes only the rendered source or typed fields to the application. The browser arm checks the actual returned names, restored digest and publishability with the planning verification step fixed. The structured arm checks a digest-bound name projection before final model verification. A wrong structured decision need not become a completed result, particularly where the comparator remained unknown. Neither arm exercises the entire scheduler.

## Reproduction

Set `D` to this review directory, `B` to the earlier backend, `C` to the candidate backend and `V6_STATE` to the old-state JSON prepared in [the restoration check](../restoration/README.md). All commands use the same prior Python and Playwright environment. A process supervisor reaped Chromium children.

```sh
OUT="$(mktemp -d)"
P="$D/../../release40"
for arm in structured directory
do
  nice -n 9 python -IB "$P/sensitivity.py" "$C" installed "$arm" > "$OUT/$arm.json"
done
python -IB "$P/grade.py" "$OUT" > "$OUT/summary.json"
nice -n 9 python -IB "$D/clauses.py" "$B" > "$OUT/verify-r8b.json"
nice -n 9 python -IB "$D/clauses.py" "$C" > "$OUT/verify-r9.json"
python -IB "$D/compare.py" "$OUT/verify-r8b.json" "$OUT/verify-r9.json" > "$OUT/changes.json"
nice -n 9 python -IB "$D/../upgrade.py" "$C" < "$V6_STATE" > "$OUT/upgrade.json"
nice -n 9 python -IB "$D/../upgrade.py" "$C" --installed --repeat-page < "$V6_STATE" > "$OUT/reobserve.json"
python -IB "$P/grade.py" "$D" | cmp - "$D/summary.json"
python -IB "$D/compare.py" "$D/verify-r8b.json" "$D/verify-r9.json" | cmp - "$D/changes.json"
for backend in "$B" "$C"
do
  (
    cd "$backend"
    nice -n 9 python -B -m pytest -p no:cacheprovider -q --tb=short --disable-warnings \
      tests/test_membership_attachment.py::test_disputes_and_unresolved_references_cannot_be_released_for_rejection \
      tests/test_membership_calibration.py::test_a_secondary_or_denied_object_is_not_an_offer \
      tests/test_membership_relations.py::test_competing_current_claims_and_missing_requirements_abstain \
      tests/test_clause_conflicts.py::test_disputed_scope_is_never_treated_as_ordinary_positive_evidence
  )
done
cd "$C"
nice -n 9 python -B -m pytest -p no:cacheprovider -q --tb=short --disable-warnings \
  tests/test_record_qualifiers.py::test_a_clause_or_restriction_cannot_be_removed_as_ancillary_metadata \
  tests/test_record_qualifiers.py::test_object_denial_is_not_an_unattributed_status_field \
  tests/test_record_qualifiers.py::test_negated_additional_objects_stay_attached_to_the_prose
```

The earlier pytest arm returns status 1. Both candidate pytest selections returned 0. The two standalone graders report the decisions and permit inspection of unfavorable outcomes.
