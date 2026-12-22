# Listing and request pairs, supplement 2

These are English **training examples only** for supervised matching of a short listing to a request. Keep all rows out of evaluation, including threshold tuning. A catalog is a single group for any partitioning or deduplication. The same listing appears once for each of its three requests.

A language model wrote each fictional listing and request from scratch, assigned three judgments together for each description, and revisited the wording and labels. A formatting script expanded the individually written examples into records, without generating text from templates. No external listings, source datasets, benchmarks, or classifier outputs were used. There was no independent human annotation.

## Reading the pairs

Use the entire `objective` and `description` as input. The `subject` is an optional short gloss for the request. The remaining metadata is for bookkeeping, grouping, and analysis. In particular, `stratum` describes a writing or evidence feature of the listing. It is shared by all three judgments and correlates with some classes. Exclude it along with identifiers and labels from model inputs.

- **match** means the listing offers the requested thing and supports all material constraints. A functional description can be sufficient.
- **nonmatch** means the listing advertises a distinct offering, rules out a requirement, or mentions the requested thing only in passing, in a referral, as a discontinued plan, or as something the author wants from others.
- **unknown** means an offering plausibly covers the request but leaves a material fact unresolved. Examples include an unspecified age cutoff and contradictory current policies with no resolution.

Judge the actual offer a reader can act on. A short, concrete listing for one service supplies no affirmative evidence for unrelated services. An explicit correction supersedes the older claim. A proposal alone supplies no current offer. Requests for opportunities to volunteer or participate can be satisfied by a recruiting notice.

Each UTF-8 line in `training.jsonl` is one object. The stable `id` is unique per pair, `task` identifies one request, and `catalog` keeps nearby variants together. The labels are in `truth`. All fields are strings. To verify the file, run `python3 check.py` with Python 3.9 or newer. The checker validates the schema, identifiers, group completeness, label coverage, length bounds, counts, and digest. It checks 19 catalogs with paired general and narrower requests. A narrow match requires a general match, and a general nonmatch rules out a narrow match or unknown. These checks cannot establish semantic correctness.

```
40 catalogs, 120 objectives, 640 descriptions, 1920 pairs
686 match, 943 nonmatch, 291 unknown
SHA-256 7079bda377d77bbabec930994c6a96b0a8ff73e74f77126719f171d8492ed5da
```

## Limits and rights

The fictional domains, small groups, English phrasing, and deliberately frequent hard contrasts are a convenience sample. The class proportions do not estimate prevalence. Omitted details can admit a different reading. Review examples before using them for high-stakes decisions.

To the extent permitted by law, the contributors dedicate the original examples and their annotations to the public domain under [CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/).
