# Scope of a denial in a long listing

## Baseline

The independent trial on `36ca649ea54fe175e8b8c36fbed31fa9fb7c8954` missed the semantic gate. After panel retirement, deterministic reinspection found that **92** of 338 decidable cases received the conflict veto. All 92 also triggered `Reading.conflict`. The field checker vetoed only three of the 92. In 68 cases a word repeated between the first clause and some later text. A separate denial anywhere in the description can currently interact with that repetition, even if it concerns an independent property. In 41 cases the attribution detector also fired in the body. These cues overlap. The earlier public semantic panels contain ten such conflict errors, alongside 44 appropriate conflict abstentions.

## Design

Test whether it is safe to assess the complete description after identifying an unrelated denial, uncertain adjunct or secondary role. Preserve the whole premise, scope and local budget. Restore no new deterministic positives. Require the existing local model checks to evaluate any reopened proposal. Preserve literal operations, retractions, field status checks, necessary qualifications, identity disputes, explicit exclusions and injection defenses. Reject a design which defers a correct abstention on the earlier panels to a positive-capable review, changes the literal operations, or allows an evident contradiction through strong scripted opinions.

Use separately authored polarity pairs covering unrelated properties, multiple activities, target restrictions and adverse controls. Include changes to the position of the denial. Compare the same objective under unchanged and extended wording. A larger eligible set is a change in routing. It cannot establish quantitative classification quality on its own.

## Data and accounting

Inspect all 390 long and all 1,393 earlier public semantic cases, including the failed examples. This is development work on released panels. Exclude literal controls from the semantic counts. Preserve the original labels and graders. `fixed_correct` and `fixed_incorrect` compare fixed decisions to the labels. `deferred` counts requests sent for optional verification, including reviews from which only a negative verdict is admissible. Record every transition. Costs of re-running a classifier and independent generalization require separate measurements.

Run `inspect_preparation.py` with the repository's pinned backend dependencies and `--backend <checkout>/backend --out <output>.jsonl`. It reads the local release trees, imports only the targeted application and performs no model inference. When the released long panel lives in a separate checkout, specify its path with `--long`. The companion JSON summaries contain the revision and aggregate counters.
