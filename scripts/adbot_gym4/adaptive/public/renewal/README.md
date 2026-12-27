# Phase 3 factual reasoning diagnostic

This is a public-on-release evaluation set. All scenarios were written individually for this diagnostic. The author worked independently of the application, earlier test sets and implementation. A local script assigned opaque identifiers, shuffled the rows and built the reviewer files. No application outputs informed the labels.

Keep the contents away from implementers until the runtime has been frozen. A separate reviewer can inspect the blind inputs before release. Keep this set out of training, calibration, prompt selection, threshold selection and tuning. Once published, the set remains useful for regression tests, but future results should acknowledge its public availability.

## Files

| File | Purpose |
| --- | --- |
| `cases.jsonl` | Shuffled reference rows containing queries, evidence, labels and reasons. |
| `projected.jsonl` | Independently shuffled reviewer inputs. Each row contains exactly `id`, `objective`, `entity` and `passages`. |
| `map.json` | Object mapping each 24-character hexadecimal reviewer ID to the zero-based row index in `cases.jsonl`. |
| `validate.py` | Offline structural audit and SHA-256 reporting, using the Python 3 standard library. |

Use UTF-8. Each JSONL line is a complete JSON object. For blind review, provide only `projected.jsonl` and the interpretation instructions below. Collect the review by ID before comparing it with the references. The repeated queries are intentional. Each row describes a separate situation.

## Interpretation

Read the objective as a request about the candidate in `entity`. In a selection request, decide whether that candidate satisfies the stated requirements. For a direct question, decide whether the supplied facts establish an affirmative answer. Evaluate each row independently.

A passage has exactly `subject` and `text`. The subject gives context for names, pronouns and attributed statements. A passage with a different subject can still supply a relevant fact through an explicit relationship. Similar names alone provide no link. Treat the statements as observations within the row. Ordinary language, basic arithmetic, standard unit conversions and time ordering are sufficient. Do not look up the named entities or assume unstated rules.

- **match** means the evidence establishes the requested proposition, including every required part.
- **nonmatch** means the evidence establishes its failure. A single failed requirement can settle a conjunction. For alternatives, every permitted route must fail.
- **unknown** means the available evidence leaves the proposition unresolved. This includes partial information, entirely unrelated passages and directly conflicting claims with no basis to prefer one account. A missing fact alone never rules an item out.

Return the relevant passage positions in `evidence` as unique zero-based integers within that row. Include the steps of an inference, including any necessary links across subjects. For a decisive failure, cite the facts sufficient to establish the failure. For an unresolved question, cite the available partial facts or both sides of a conflict. An empty list is appropriate if nothing bears on the candidate's query. Exclude distractors. The reference `reason` briefly explains the judgment.

## Design and checking

There are 120 rows, with 40 per class. Each of 12 domains contributes five pairs. A pair has one opaque 12-character hexadecimal `pair` ID, the same objective and entity, and two different sets of passages. The `change` field describes the expected relationship between labels. There are 42 directional pairs with different labels and 18 invariant pairs with the same label. Each unordered transition between distinct classes occurs 14 times. Each class has six invariant pairs.

Run the audit from this directory with `python3 validate.py`. It checks JSON keys, shapes, distinctness, index bounds, class and pair counts, label transitions, exact preservation of the projected queries and one-to-one ID mapping. It prints aggregate counts and current file digests. Compare the digests against the frozen release record to detect edits. Structural checks cannot establish semantic correctness.

For interpretation, report row results and the fraction of pairs where both decisions are correct. A prediction that changes on a directional pair can still be wrong on either row. Rows within a pair are related. If estimating uncertainty, preserve pairs when resampling. The examples are synthetic, the class balance was chosen deliberately and each domain has only five pairs. Results describe this diagnostic and do not estimate the prevalence of real requests.
