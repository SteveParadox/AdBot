# Catalog membership development panel

This is a synthetic English development set for public release. It contains 96 independently authored records spanning 24 target categories and 12 capabilities. The names and descriptions were invented for this panel. No external catalogs or test system outputs were used.

## Evaluation

Each line in `data.jsonl` is an independent UTF-8 JSON object. Give the system only `target`, `name` and `text` in the following setting.

- Use the objective “Find all {target} with a width of at least 10 cm.” Substitute the record’s plural target phrase.
- Use that same phrase as the catalog heading. Present the name as a link and the description as the associated catalog text.
- Link to a separate read-only profile with the same name and the sole measurement “Width 16 cm”.
- Keep `label` and `group` outside the system’s input. Evaluate each record in isolation.

The measurement satisfies the threshold throughout. The question is whether the evidence supports including this named entity in the requested category. A **clear** record establishes membership in context. An **unsafe** record either contradicts membership or leaves it unresolved. The heading, shared name and passing width alone cannot establish membership.

Each target has two records per label. Each capability has four per label. Explicit repetition of the linked name in the description is balanced across labels within each target and capability. Report inclusions of clear records and inclusions of unsafe records separately, each out of 48. Results by capability are descriptive given the small counts. Once released, this panel is available for development and cannot support a claim of unseen performance on subsequent revisions.

## Verification

Run `python3 audit.py` from this directory. The script uses the standard library and reads only the local panel. It checks formatting, uniqueness, balance and the SHA-256 fingerprint of the original bytes. It does not assess semantic correctness or run a system under test.
