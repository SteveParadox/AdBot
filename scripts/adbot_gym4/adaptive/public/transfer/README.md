# Context transfer, phase 2

This synthetic English diagnostic is for local development only. Exclude it from training and acceptance testing.

## Reading a row

Each line of `cases.jsonl` describes a separate situation. An `objective` asks for all qualifying entities in a `domain`. Decide whether the single candidate in `entity` qualifies, using only that row's ordered `passages`. Each `subject` is a heading that can identify a speaker, object, event or source. Read it with its `text`. In 14 cases the candidate's full name appears only in a heading.

Withhold `label`, `evidence` and `reason` from the system being evaluated. The evidence list contains zero-based positions in the original passage order. It identifies the support for the decision, including partial facts and conflicting reports when relevant. Equivalent evidence sets may exist. The reason states the decisive inference or gap.

## How the judgments were made

One evaluator composed the cases and assigned all three reference fields by hand, without consulting project data, outside sources or model predictions. The scenarios use invented local facts. They require ordinary English comprehension and occasional comparisons of times or quantities.

- `match` requires support for the candidate's type and every condition on at least one qualifying path.
- `nonmatch` requires an attributable contradiction on every qualifying path. A single decisive failure can rule out a conjunction. An alternative needs its own disqualifying fact unless a shared requirement fails.
- `unknown` covers omissions, unresolved references and material conflicts that leave qualification open. Predictions, intentions and permission alone do not establish actual performance.

Keep a claim attached to the right participant, object, clause and time. A copied report adds no independent witness. An explicit correction can resolve an earlier mistake. Conflicting accounts of the same event otherwise remain unresolved unless the passages settle the dispute. A negative observation has the scope of the observer and occasion that produced it.

The evaluator reread each case against its objective, checked the reasoning and references, and revised ambiguous wording. A first distribution check showed excess single-passage negatives. Further revisions and additional cases improved the balance across passage counts. Row order was shuffled after authoring.

## File checks

The file has 30 domains, 61 distinct objectives, 222 unique candidate names, 466 passages and 426 cited positions. Each domain has 7 to 9 cases and all three labels. Forty cases contain at least one uncited passage.

| Passages per case | Match | Nonmatch | Unknown | Total |
| --- | ---: | ---: | ---: | ---: |
| 1 | 15 | 16 | 14 | 45 |
| 2 | 41 | 38 | 42 | 121 |
| 3 | 15 | 15 | 15 | 45 |
| 4 | 3 | 4 | 4 | 11 |
| **Total** | **74** | **73** | **75** | **222** |

A local check parsed every UTF-8 line, rejected duplicate keys, checked the exact row and passage fields, verified nonempty text and allowed labels, and checked that citation lists were nonempty, sorted, unique and in range. It also checked for repeated objective and passage combinations and verified that a cited heading or text contained the candidate name, ignoring case.

SHA-256 of `cases.jsonl`

`fb13f876596708bc718ce15292e00ce4e3caf9df2a6d1917983cd91f4bb4fa9d`

## Limits

The same evaluator wrote and reviewed the labels. There was no second adjudication. The cases share some phrasing and reuse objectives across independent situations. Counts are deliberately balanced, so aggregate accuracy here cannot estimate real-world prevalence or deployment performance. For error analysis, inspect results by objective or domain as well as by row.
