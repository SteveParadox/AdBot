# Linked merchant constraints

The reviewer spotted a possible omission of the second named seller after “and” in the single-merchant correction. The developer confirmed it separately. This is a public post-disclosure diagnostic. It is excluded from the eight earlier merchant grades and the five registered application arms. It reuses only the S01 and S05 catalogs, one scripted structured provider and the identical worker projection. No new product, source or provider behavior is introduced.

Each row below declares a literal English reading of the [submitted text](conjunction_trace.py). Both catalog pages contain one item each at a price below USD 50, with verified stock. In S01 source 0 is Fern Laboratory and source 1 is Foss Retail. Their two models have the manufacturer Tundra. In S05 the second merchant is Harbor Science and both sellers offer the same Tundra Vale model. An exclusion listing two separately identified merchants excludes both. The sole one-product request still requires two independent factual sources for full completion.

| ID | Merchant condition and evidence | Eligible source indices | Verify complete |
|---|---|---|---|
| J01 | Exclude one absent and one present merchant by name | 1 | No |
| J02 | Exclude both present merchants by name | None | No |
| J03 | Exclude two groups of items, each with its own sales relation | 0 | No |
| J04 | Two distinct explicit exclusions, both absent | 0, 1 | Yes |
| J05 | Exclude products sold by either of the two present merchants | None | No |
| J06 | Require the actual manufacturer and exclude one absent seller | 0, 1 | Yes |
| J07 | Require one shop and exclude its alternative on the same model | 1 | No |
| J08 | Require in-stock goods within budget and exclude one absent seller | 0, 1 | Yes |

The [grader](conjunction_grade.py) measures terminal decisions, exact credit and support separately. A precise result must retrieve and bind both products, have the expected minimum and credited identities, yield the stated completion decision and keep every forbidden source out of credit, factual support and new semantic rows. Restrictive withholding records cases that abstained safely but missed eligible credit. This does not count as exact eligibility. Ambiguous conjunctions may justify clarification in an open environment. A withheld record with an excluded listing is a scope error even if the final answer appropriately stops short of complete. Source index checks and exact merchant names are specific to these synthetic records. The grader does not equate a retrieval with a verified outcome.

Use the same setup as the [merchant controls](merchant.md) with a fresh output directory. Reproduce the application snapshots independently for each SHA.

```sh
sha256sum -c conjunction.sha256
nice -n 14 python -IB conjunction_trace.py "$tree" "$out/conjunction.ndjson"
nice -n 14 python -IB conjunction_grade.py "$out/conjunction.ndjson" > "$out/conjunction.json"
```
