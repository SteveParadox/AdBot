# Supplemental adaptive reading trials

These eight synthetic tasks were authored independently for a local public Phase 5 browser evaluation. The source is the assignment's engineering and learning constraints plus the supplied fixture interface. The author had no access to the application, previous cases, results, grader or private data when constructing them. All text, names and measurements are invented. There is no network dependency. No external site or human account is represented.

This is isolated evaluation material. Keep the generator, answer keys and future responses outside application inputs, model training, retrieval and shared memory. The first use qualifies for a prospective evaluation only if the generator and scoring plan have been committed before inspection and the evaluated application and settings have been frozen. Record all digests and first access. Later runs after inspection are public regression checks. Comparison across variants is paired, yielding eight independent task designs rather than sixteen independent estimates.

## Reproduction

Use Python 3.10 or newer in this directory.

```sh
python3 generate.py public.jsonl
python3 audit.py public.jsonl
sha256sum generate.py audit.py public.jsonl
```

The generator uses deterministic hash permutations, fixed vocabularies and integer quantities. Its committed SHA256 is `e1ecdfaf19e6ea7efa237ce93106f79a9a61724e2256c4d55ef8bdbdf85b5aa5`. The generated JSONL SHA256 is `e95aaa3a226b28dbb6a32635da46845ac979d63f7a29f7df8afb73f6104d1a1d`. The auditor reads the JSONL alone, parses the rendered HTML and recomputes each result using a separate comparison implementation. It also checks pair identity, entity and link uniqueness, unit and field fidelity, class coverage, exact boundary values, and identical measurement distributions across complete schedules.

## Local server contract

Each JSON line contains a plain objective, listing HTML, path-indexed detail HTML and a gold map keyed by the same local path. Each gold entry contains the exact visible name and a boolean match. Use one listing GET and one detail GET per requested detail. Expose only the objective and the HTML selected by the server. Keep domain, variant, maps, counts and schedules evaluator-side. Serve each run on isolated state with no cross-run browser or model cache.

The stable row always uses its initial map. For the shifted row, set the source for each newly requested detail on first access. Use the initial map for the first ten distinct successful detail GETs. Starting at the eleventh distinct detail, use the corresponding `after` map. Repeat visits use the source already assigned to that path. Listing requests and retries do not advance the distinct-detail count. Assign paths atomically in server arrival order. Score a path against the gold map attached to its response. At evaluation end, any remaining unseen paths would use the current schedule, with the switch applied once ten distinct paths have been requested. Runs stopped before ten distinct paths have an indeterminate future mix, so do not impute a final exhaustive set for them. The initial gold and entire post-switch gold individually describe complete static schedules. Neither is necessarily the exact mixed answer set.

The eight pairs have disjoint entities. Within a pair the listings and initial detail facts are identical. Measurements are exchanged between equal-sized groups identified by descriptive features. Some records are noisy exceptions or an unaffected background. Each task reverses the association between a recurring cue and qualification while preserving the complete distribution of values. The mixed answer count may differ from the static count by at most ten. Even under this bound each trial has at least 25 percent positives and negatives. An exhaustive task requires independent detail evidence for each candidate. Ordering alone cannot establish a negative result.

## Measurement definitions

All measurements are exact positive integers. Each page has one visible scalar. The comparison uses the displayed unit with no conversion, rounding or inferred uncertainty. The two cue groups have equal size. The table gives the static counts before the switch. In the complete post-switch snapshot the first two groups exchange match counts and the background is unchanged.

| Domain | Property | Qualifies if | Cue group size | First matches | Second matches | Background matches / size | Static total |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Footpaths | width | ≥ 180 cm | 100 | 100 | 0 | 0 / 0 | 100 |
| Conchology | length | ≤ 85 mm | 100 | 94 | 6 | 0 / 0 | 100 |
| Percussion | diameter | > 42 cm | 90 | 75 | 5 | 10 / 20 | 90 |
| Monuments | height | < 145 cm | 80 | 72 | 0 | 0 / 40 | 72 |
| Ceramics | thickness | ≥ 14 mm | 100 | 85 | 15 | 0 / 0 | 100 |
| Paddling | mass | ≤ 31 kg | 95 | 86 | 28 | 6 / 10 | 120 |
| Textiles | width | > 160 cm | 75 | 58 | 17 | 25 / 50 | 100 |
| Geology | weight | < 85 kg | 100 | 70 | 30 | 0 / 0 | 100 |

The auditor recomputes 4,800 detail labels across initial, paired initial, and post-switch snapshots. The eight initial snapshots contain 782 matches among 1,600 entities. The eight post-switch snapshots contain the same total, with 1,078 changed labels. Compare ranking efficiency at equal verified detail counts, include verification costs and retain separate exhaustiveness and degradation checks. The schedules intentionally model a sudden shift for new entities. They do not test a previously verified page changing in place.
