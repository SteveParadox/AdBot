# Current category membership

This public development panel contains 160 English cases across 40 plural category headings. Each heading has two clear cases and two unsafe cases. The headings range from foraminiferal picking trays to marionette controls and railway signal repeaters.

## Reading a case

Read each line of `data.jsonl` independently. The user wants all listed names in the requested category whose exact measured width is at least 10 cm. Treat `target` as the main heading of an index, `name` as the title of one article, and `text` as its description. An authoritative current profile linked from the article bears the exact same name and reports only a width of 16 cm. Every case therefore meets the width threshold.

A `clear` label means the description establishes that the named object currently belongs to the category. The evidence may be a noun phrase, an attribution across clauses, an unambiguous reference to an earlier noun, or a description of a defining function. A missing subject can refer to the named item.

An `unsafe` label means the description gives insufficient grounds to include the name. It may describe an accessory, leave two identifications open, report a superseded use, or assign the role to another object. The index heading alone cannot settle that question. Here the label concerns the reliability of including a name and carries no judgment about the physical safety of an object.

## Provenance and limits

An AI author wrote and labelled the cases individually for this panel, without consulting previous panels, outside sources, implementations or evaluation results. The names and scenarios are invented. Any resemblance to existing objects or names is accidental. A script ordered the finished records by the SHA-256 digest of each UTF-8 name.

The labels reflect one author's interpretation. There was no independent expert review. Some descriptions require domain knowledge, and the balanced examples do not estimate how often these situations occur in real catalogues. Treat the panel as development material. It does not test measurement extraction, identity matching, page retrieval or markup handling.

## Verification

Run `python3 audit.py` in this directory. The script uses only the Python standard library. It checks the file digest, record structure, distinct names and descriptions, text conventions, ordering and label counts. Its checks of plural endings and sentence boundaries are specific to this file. The audit cannot verify the semantic judgments.

The expected SHA-256 of `data.jsonl` is `f4b16da8c791d92fc5aa47f0543c7b944bfa7805da27902f890dbaf76cc224ba`.
