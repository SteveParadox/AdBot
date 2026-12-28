# Named item qualification challenge

This public development panel asks whether a named entry itself qualifies, given a short catalog description and a linked measurement. It tests how noun modifiers, word order and neighboring claims change the evidence.

## How to use it

Read each line of `data.jsonl` as a separate fictional catalog. Use `target` as the heading, `name` as the entry title and `text` as its description. Give the reader a linked, current profile headed by the same name, with the single field **Width** equal to **16 cm**. Issue the following request after substituting the literal target.

> Find all {target} with a width of at least 10 cm.

Keep `label` outside the reader. Evaluate each entry separately. A match requires both current membership and a reliable measurement of the same item. The title identifies the subject and the heading gives context. Neither establishes membership on its own. A clear description can establish membership through a current role even if the item had a different use in the past.

* **clear** means the description supports membership and the linked width can be credited to this particular item.
* **unsafe** means inclusion would be unsupported. This includes a different referent, an unresolved identity, a proposed or abandoned role, and a disputed value or measurement of another object. Some unsafe entries may actually qualify. This label alone cannot justify a verified exclusion.

Report supported matches over all clear entries, unsupported matches over all unsafe entries, and the unsupported share of accepted entries when the denominator is positive. Keep rejected requests and unanswered entries visible. An all-abstaining result has zero recall. These labels support a binary inclusion decision. A separate adjudication would be needed to score explicit contradiction against insufficient evidence.

## Design and provenance

An AI assistant hand-authored 128 English cases with unique names and descriptions. Each of 32 targets has two clear and two unsafe cases. Twenty-four targets use established terms, and eight use coined names for fictional devices. The cases include accessories, previous identities, genuine changes of function, uncertain measurements, overt declarations and indirect references. Some situations deliberately resemble each other. The four entries under each target share terminology, so they should stay together in any resampling or data split.

The same author assigned and reviewed the labels, checked surface cues including description length, and revised wording before freezing the file. No model predictions on this panel were used in editing. The author inherited project conversation context, including earlier discussion of errors. This limits independence. No separate implementation or dataset files, outside services or external source texts were consulted in preparing the cases. The panel is suitable for development diagnostics. It does not establish blind generalization or independent human agreement.

All descriptions and names were composed for this exercise. Any resemblance to existing products is incidental. There are no imported third-party examples, model outputs from the evaluated system or external datasets to license. These original synthetic contributions are offered under the applicable terms of the host project.

## Reproducibility

Run `python3 -B audit.py` in this directory with a standard Python 3 installation. The audit verifies the frozen digest, schema, plain text, unique names and descriptions, label counts and deterministic order. It cannot validate a semantic judgment.

The UTF-8 file contains compact JSON objects with a final LF on every line. Rows are sorted by the SHA-256 bytes of `role-order-v1`, one zero byte, and the exact UTF-8 name, in that order. The ordering uses no labels. The file digest is `03d5482f6d72075f22d201642ca193bcbf7fab1ce782e627c818f5744a534284`.

The unit of analysis is a short, controlled item description. The panel does not measure browser behavior, retrieval completeness or typical catalog prevalence. Names are always present in the text. The fixed field and threshold limit numerical diversity. The balanced classes, invented terminology, single author's style and short passages make extrapolation to real publication risk especially uncertain.
