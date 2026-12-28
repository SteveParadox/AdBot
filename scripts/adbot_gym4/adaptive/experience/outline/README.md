# Catalog Forum

This public development set tests whether a reader can tell when a short list changes the evidence for a catalog entry. It contains 100 independent fictional cases in English.

## Reading a case

Treat each line of `data.jsonl` as a separate page. The main heading is `target`, a plural category. The article has the title `name`, a paragraph `text`, and a subheading `heading` above the list `notes`. Read the list items in order under that subheading. Reserve `label` for scoring.

The request is to return all listed names in that category whose exact stored width is at least 10 cm. Each article links to a current, authoritative profile with the identical name. Its sole fact is a width of 16 cm. For this exercise the profile supplies exact stored width unless the article gives a reason to question that interpretation. The description alone affirms present category membership and supplies no measurement.

## Label decisions

- **clear** means the evidence supports including the named article. A disputed dimension for a spare part, a drawing or a neighboring model can leave the article's own width intact.
- **unsafe** means the supplementary material puts the name, category, attribution, applicability or reliability of the evidence in doubt. The item may still qualify. Withhold it until the doubt is resolved.

For example, the discarded sketch for Cobalt Switch shows faulty widths, but the profile uses the finished turntable. That case is clear. Azimuth Grove has conflicting exact storage widths. Both readings meet the cutoff, yet the discrepancy leaves the exact value unresolved. That case is unsafe.

## Authorship and coverage

One AI author independently wrote and labeled each case by hand from the task description, without consulting an implementation, other panels or real listings. No script generated the prose or assigned the labels. The author reviewed the cases for scope, clarity and surface cues. Some cases deliberately vary a common situation, such as a reused name, a suspect dimension or a list of excluded items. A script shuffled the finished lines with Python's `random.Random(3271)`.

The set spans gardening, percussion, astronomy, baking, cycling, museum collections, weaving, camping, tabletop games, aquariums, ceramics, field recording, first aid, theater, beekeeping, cartography, model railways, robotics, shoe care, paddling, photography, geology, bookbinding, wildlife observation and stage magic. Each area contributes four distinct categories and two cases per label. Each label has 17 lists of two items, 23 of three, six of four and four of five.

## Verification and limits

Run `python3 audit.py` in this directory. It checks the file against the pinned SHA-256 digest and verifies the schema, plain text constraints, unique names and categories, list sizes and label totals. It uses only the Python standard library.

The audit cannot establish the intended meaning of a note or the correctness of a judgment. A single author supplied the labels without independent adjudication. Recurring wording, invented products and deliberate class balance limit generalization. The fixed profile and cutoff isolate the effect of supplemental lists. These examples do not test retrieval, markup parsing or real catalog prevalence. Treat results as development feedback and keep separate material for blind evaluation.
