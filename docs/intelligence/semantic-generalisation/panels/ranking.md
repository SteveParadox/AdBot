# Independent catalog review

**The learned order helped surface matches for review. It cannot verify a match.** The contextual fit surfaced 52.1% of matches in the first three positions, averaged over 12 catalogs. Half of its top-three positions were true matches. The contextual fit improved on lexical ranking in six catalogs and declined in two. Four tied.

| Order | Mean recall at 3 | Precision at 3 | Recall at 5 | Mean reciprocal rank |
|---|---:|---:|---:|---:|
| Seeded shuffle | 22.08% | 25.00% | 43.75% | 0.508 |
| Lexical | 30.69% | 33.33% | 40.97% | 0.412 |
| Relevance logit | 30.28% | 33.33% | 40.56% | 0.799 |
| Learned pair | 50.69% | 50.00% | 73.06% | 0.692 |
| Learned with context | 52.08% | 50.00% | 84.17% | 0.781 |

Context minus lexical recall at three was +21.39 percentage points, with a paired bootstrap 95% interval from +1.39 to +42.08. Pair minus lexical was +20.00 points [+2.78, +40.69]. Context minus pair was +1.39 points [−8.33, +12.50]. The small sample cannot establish a reliable benefit from the extra contextual reading. The raw relevance score had the highest reciprocal rank, so the preferred method depends on how many candidates a person can inspect.

## Method

A separate AI author wrote 120 fresh fictional profiles across 12 new domains. Each catalog had 10 distinct people sharing one objective. Seven catalogs included additional requirements. Every catalog contained all three judgments with varying proportions. The author used no previous predictions to construct the catalogs. The panel was sealed before viewing the ranking code. The same author had previously worked on the historical evaluation. No independent human adjudicator checked these references.

Input SHA-256 was `3ab4f42769b49b51a03136847a6576df2bcc433d9b572ac4759bff6dee706fc8`. The three feature workers received visible fields only. The grader checked the original ordered observation digest, model revision and feature protocol against each bound array. One Python Random generator seeded 82483 shuffled the catalogs internally in first-seen order. All five methods used the same permutation in each catalog. The rankers operated on observations and aligned model features. Labels entered only after ranking.

Primary recall at three divides matches found in the first three by all true matches in that catalog. Precision divides by three. Recall at five uses the first five slots. Reciprocal rank uses the first true match. Neither negatives nor unresolved entries count as matches. Each catalog contributes equal weight. The intervals resample whole catalogs with replacement in 2,000 paired draws using seed 82483. They describe this synthetic sample. They do not cover variation over different shuffles, authors or populations. Comparisons were not adjusted for multiplicity. Full means, paired intervals, anonymous catalog summaries and hashes appear in `ranking.json`.

## Secondary qualification

The same panel separately tested f59cdf3b and 3d5046a1 under the frozen membership protocol. This comparison did not change the historical 350-row results for d37a35c2. Baseline passed 42/120 with macro F1 17.28% [15.05, 19.33]. The final candidate passed 43/120 with macro F1 19.19% [15.71, 22.87]. The candidate made a single decisive prediction. Baseline made none. Both passed 26 of the 70 compound requests. These scores fall short of qualification. Paired paraphrase and directional tests do not apply to the new catalogs. See `qualification.json` for aggregate details.

## Reproduction boundary

The accompanying graders consume externally supplied data. They contain no private observations, answers or row identifiers. Make the evaluation modules importable through PYTHONPATH and run the qualification and historical graders in the corresponding Gym checkout. Run the catalog grader under the numeric research environment. The model arrays must be bound in the original input order. See each script's docstring for its arguments. Exact reproduction requires the same sealed inputs, runtime, feature arrays and model parameters. The published aggregates alone cannot reconstruct the catalogs.
