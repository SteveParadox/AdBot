# AdBot English semantic matching panels

The private panel was frozen on 2026-12-22 UTC, before any panel scoring by its author. SHA-256 covers the original UTF-8 JSON Lines bytes, including the final newline.

| Panel | Rows | Domains | Distinct profiles | Paired objectives | Rows with additional requirements |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 40 | 5 | 35 | 5 | 13 |
| Held out | 200 | 25 | 175 | 25 | 70 |

```
3e781692bb3e909c0694f7810563e127684d87a8e162079879ee5223751e1899  development.jsonl
6bd5c4608db50283dd98dcb5ae8adceeedacd85e5499118a84b1580e2dc553df  private/heldout.jsonl
```

## Construction

A separate AI author wrote the English objectives, synthetic business profiles and reference judgments without inspecting application code, existing datasets, model outputs or external sources. The author worked separately from implementation. Names are invented and any resemblance to actual organizations is incidental. This is a controlled diagnostic sample. It cannot establish prevalence, precision under production class frequencies or real-world coverage.

Each domain has seven profiles. One profile appears twice under equivalent objectives. Each profile has a unique group identifier shared only by its paired variant. Order was shuffled independently for each panel. The two panels share no domain, group, identifier, business name, description, objective or subject. They use the same writing and grading conventions, which may allow stylistic cues.

The panels include literal offerings, descriptions of equivalent functions, related but incompatible services, inappropriate attribution, explicitly unavailable services, incomplete descriptions, conjunctions and exclusions. A row carries a primary phenomenon for analysis. Some rows test more than one phenomenon.

## Judgment rule

Judge the business described by the supplied profile against the full objective. The subject is a short literal category phrase. The objective carries additional requirements. The multi flag identifies these cases. A broad category alone cannot establish a narrower service. A service supplied to a provider does not establish that the supplier offers the provider's service.

* Match requires affirmative evidence of the requested offering and every additional requirement. A verified absence can satisfy an exclusion.
* Nonmatch requires an incompatible fact, including a contradiction of any necessary condition or a clearly exclusive incompatible scope.
* Unknown applies when support is incomplete and there is no decisive contradiction. Silence cannot establish compliance with an exclusion.

Witnesses are literal excerpts from the profile that inform the judgment. For unknown cases they show what the profile establishes. Other valid supporting spans may exist. Witness string identity is not a measure of semantic correctness.

## Review and evaluation

The author rerated all private rows in a second shuffled pass with initial labels, phenomena and witnesses withheld from the review display. One discrepancy exposed an ambiguity in scope. The profile was clarified before freeze and the original decision retained. The author also removed incidental location qualifiers, tightened paraphrases and reviewed each paired objective. This was a same-author consistency check. No second human rater participated.

Automated checks verified the presence of the literal subject in each objective, every witness in a candidate field, unique profile names across groups, group sizes and shared paired fields, and separation between panels.

For blind evaluation, send only objective, subject, operation and the candidate fields name, description, label and tags to the decision system. Keep identifiers, grouping, domain, phenomenon, multi, judgments and witnesses on the evaluation side. Treat a pair as a repeated measure. Report pair agreement separately from both-correct pairs, since consistent predictions can be wrong. Use grouped or domain-level resampling for uncertainty estimates. Preserve all observed outcomes, including errors and abstentions.

## Separate challenge supplement

A second, separately frozen private panel adds 150 rows across 25 additional domains. It was prepared without examining the baseline predictions from the first panel. The following SHA-256 values identify the data and private row index.

```
acd42fd96be35e329155d9f68bf294a1750d13c62c4540cde05726ccd7b5fc6d  private/transfer.jsonl
26ee43439862a2875a41e2656e8f0582fb1a2d3323d133fd9cffee0fed6f1ae8  private/directions.jsonl
```

Each domain has one fictional business identity, two synonymous objectives and three alternative descriptions. Each description consists of a fixed context and a variable fact or detail. Within each domain the descriptions were designed to support all three possible judgments. Each paired group fixes the profile and varies the objective. In each directional triple the objective, subject, business name and category metadata stay fixed while the description changes.

The 150 rows supply 75 paired groups, including 42 paired groups with additional requirements. These same rows also form 50 triples. Every row appears once per analysis. The 50 triples comprise two phrasings of each of 25 scenarios. A pair of conditions drawn from each triple gives 50 comparisons per contrast, sharing observations with other contrasts. The resulting contrasts and agreement rates are dependent. Count this panel once, keep its estimates separate from the primary results and use the 25 domains as clusters.

The author reread all 75 pairs in shuffled order with judgment fields hidden, checked that both objectives supported the same grading, tightened wording and repeated structural and disjointness checks before freeze. The matched design deliberately balances outcomes. As in the main panel, there was no second human review.
