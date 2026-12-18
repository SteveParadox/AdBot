# Offline catalog membership v3

## Scope

These are pointwise classification measurements on retired and developer-authored inventories. The three calibration sources were available during development. The prospective comparison must use a separate independently frozen panel. The replay exercises local semantics directly. It does not measure objective parsing, navigation, catalog coverage or end-to-end task completion.

The comparison runs application revisions `c3dc45c08acd833f5568681fe735481502ea0978` and `3853595e377eab3e09cdc78f741ee476cfa2bc43`. The latter uses `membership-v3` and `paired-v7`. The replay logs executable module digests as well as the declared revision. Scheduling and browser work are outside this comparison.

## Decision and resource boundaries

The assessor separates literal metadata from semantic membership. Exact categories and tags use the requested field only. Direct declarations, incompatible record types, exclusions, indirect offers, conflicting assertions and unmet prerequisites can resolve or defer an assessment before model use. A category without functional detail retains its separate two-probe policy. The optional local classifiers cannot access a generative provider. Without the verified installation, unresolved descriptions remain unknown.

For a description requiring inference, two ModernBERT probes test the full requested identity and use. Four DeBERTa probes test the item's own role, the reverse relation to the complete description and two views of the requested noun phrase. These latter views can expose a shared attribute masking different activities. For a noun phrase with at least three words, the first view removes the opening modifier and the second looks between that modifier and the head. Embedded prepositions and conjunctions delimit the noun phrase. For shorter phrases these views retain the complete noun or request. This English-language heuristic can split idioms or discard useful qualifiers. Both full-request frames stay in the decision.

A positive requires support for both role and function unless a complete assertion is already present. A weak interaction between scope and a partial phrase cannot authorize an action. An unresolved recipient, relative clause, aligned category or different stated identity can consume one or two further checks. When an alternate identity is followed by functional claims, a separate reading of those claims can reject or defer a proposed verdict. A fragment can never create a match. The complete description remains available to the initial checks and all six ordinary probes. The role check is shared with callers through `membership.role_claim(review.subject)`.

There are at most eight probe calls per description, 160 tokens per pair, 64 rows per batch, 512 pairs and 180 seconds per replay batch. The component rejects descriptions exceeding 480 characters for functional inference. This preserves qualifiers and exclusions beyond the beginning of the text. The production caller can impose smaller budgets. Exact verdicts, abstentions and unavailable assets remain distinguishable.

## Calibration and validation

The [original protocol](../released-v1/PROTOCOL.md) defines balanced F1 per objective, including missed decisions and unsupported assertions. Each inventory stays together under different objectives. The evaluator reports the arithmetic mean across objectives, a seeded 10,000-draw whole-catalog bootstrap interval, and Wilson intervals for proportions. [Raw diagnostics](results/diagnostics.json) include per-objective scores, confusion counts, pooled class scores and uncertainty. The three calibration sources contain 770 semantic assessments. Only the 547 requiring a learned decision enter fitting. Explicit decisions remain in the evaluation denominators.

For each fold, [report.py](report.py) standardizes the training rows, fits three-class softmax with inverse square-root class weights, L2 penalty 0.025 and 220 full-batch updates. Projection limits the length coefficient difference between membership and nonmembership to 0.40 per training standard deviation. Longer descriptions can still inform uncertainty. This reduces the influence of unrelated detail. The frozen weights absorb the scaling and round to nine decimals. No catalog, entity, word identity, source or expected classification is a feature. Coefficient reproduction on the recorded data had maximum absolute difference zero.

The positive and unresolved thresholds are each 0.55. The minimum joint role and function test uses a 0.03 floor on the stronger signal for each condition. The extra checks use separate bounded criteria. The component treats classifier scores as signals, without claiming calibrated probabilities of correctness. Development comparisons included alternative entailment frames, different regularization and support floors, and separate binary and paired ranking losses. A stricter common floor of 0.10 or a threshold of 0.60 for all inferred positives lost required coverage or recall on one or more development diagnostics. The selected thresholds and grammar were developed with access to these panels. Grouped refits test coefficient transfer only. Repeated development choices make these estimates unsuitable as independent acceptance evidence.

The two diagnostic inventories never enter coefficient fitting. The existing 72 controls cover 24 records under three objectives. The [additional challenge](challenge.json) was frozen at `5bcbd4622d53d0fbeb5030c717335862b9a0cfb2` before its first use. It covers 32 longer descriptions across eight inventories and 16 objectives, each record tested twice. It exposed unsupported assertions from incidental use of a capability, a trailing action misread as a competing noun and an ordinary work review misread as a product review. These observations informed subsequent implementation choices.

### Local results

One attempt per assessment per revision produced 985 verdicts, including 906 semantic assessments of 695 distinct record signatures across 56 catalogs and 74 objectives. Both revisions scored 39/39 literal labels and 40/40 literal tags. No generic negative control was admitted as a match. The table shows the primary metric.

| Development evidence | N | v2.3 | v3 frozen | v3 leave catalog out | v3 leave panel out |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial development | 96 | .9611 | .9491 | .9422 | .9365 |
| Retired first blind | 390 | .9519 | .9479 | .9422 | .9386 |
| Retired first reserve | 284 | .8263 | .9335 | .9156 | .9217 |
| Companion controls | 72 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Additional multi-sentence challenge | 64 | .7760 | .9219 | .9219 | .9219 |
| All semantic assessments | 906 | .8812 | .9404 | .9326 | .9325 |

On the retired reserve, deployed precision rose from .8318 to .9697 (96/99, Wilson 95% interval .915–.990), coverage from .8979 to .9702 and utility from .8085 to .9277. Paraphrase recall rose from .7143 to .8333 (35/42, .694–.917). The catalog-held-out reserve result was .9156 (.881–.951), precision .9596, coverage .9532, utility .9021, paraphrase recall .8333 and correct abstention .8980. Removing the reverse or focus features during catalog refitting reduced reserve F1 to .9068 or .9049 respectively. Removing the length projection yielded .9151. Suppressing the independent clause check on the challenge reduced F1 to .8313 and precision to .8333. These are component ablations with the other decision guards retained.

**Limitations.** Unsupported positive decisions fell from 28 to 8 overall, including 18 to 3 on the first reserve and 7 to 0 on the additional challenge. They increased from 0 to 1 in initial development and 3 to 4 on the retired blind inventory. New mistakes inferred a specific cleaning method from generic garment cleaning, and a converter from related generation equipment. The additional challenge still has a lowest objective score of .50, below the .60 diagnostic. Its paraphrase stratum is unannotated, so recall there is unverified. Rare roles, adjacent activities and ambiguous restrictions remain difficult. All intervals describe these authored inventories only. A zero count cannot establish absence of risk.

### Resources

The separately installed, integrity-checked `membership-v1-596d35055680d64f` assets are unchanged. See the [prior model comparison and license discussion](../calibration-v2/) and [pinned revisions, byte sizes and SHA-256 hashes](../../../../../backend/app/agent/offline_nli.py). Runs used Linux x86-64, CPython 3.12.14, NumPy 2.2.6, ONNX Runtime 1.22.1, tokenizers 0.22.2 and one CPU affinity slot. Service providers were disabled, with no generation, remote inference, inference charges or unavailable assets.

| Across 985 calls to the assessment interface | v2.3 | v3 |
| --- | ---: | ---: |
| Zero-probe decisions | 298 | 313 |
| Six / seven / eight probes | 583 / 74 / 30 | 493 / 94 / 85 |
| Evaluated pairs / cache hits | 4,253 / 3 | 4,279 / 17 |
| Local classifier input tokens | 119,270 | 115,600 |
| Batch process CPU seconds | 350.141 | 210.925 |
| Per-assessment median / p95 CPU ms | 401.0 / 809.0 | 241.9 / 558.1 |
| Batch wall seconds | 503.972 | 229.339 |
| Per-assessment median / p95 elapsed ms | 442.7 / 1,418.9 | 250.3 / 617.4 |
| Peak process RSS, KiB | 905,020 | 918,180 |

Wall time includes differing contention from other local development work. CPU time is more comparable. Replacing two of four routine ModernBERT calls with smaller DeBERTa calls reduced measured CPU consumption despite a small rise in pair count and peak memory. Batch totals include auditing overhead. Per-assessment timing covers the actual call before reconstruction of the captured scores. These figures exclude browser time, training and grading.

## Reproduction

From the repository root use Bash and an isolated Python 3.12 environment. Install the semantic assets once as documented in the [prior study](../calibration-v2/). The replay has no download step. Use the committed first reserve release from `8ec996604c00fefe9abb9ed5ae9f06e6ddae237f` or specify its local directory with `--reserve` on each script. The tools verify the input hashes. Only the projected record, observed fields and objective enter the classifier. This development program shares a process with its data and does not provide process isolation for sealed evaluation.

~~~bash
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
base=docs/intelligence/stage4/semantics/calibration-v3
(cd "$base" && sha256sum --check SHA256SUMS)
run=$(mktemp -d)
baseline=c3dc45c08acd833f5568681fe735481502ea0978
candidate=3853595e377eab3e09cdc78f741ee476cfa2bc43
for version in baseline candidate
do
  revision=${!version}
  mkdir -p "$run/$version/src"
  git archive "$revision" backend/app/{__init__.py,config.py,schemas.py,security.py,agent} |
    tar -xf - -C "$run/$version/src"
  python "$base/replay.py" --backend "$run/$version/src/backend" \
    --revision "$revision" --out "$run/$version"
done
python "$base/report.py" --results "$run" --out "$run"
cmp "$base/results/predictions.jsonl" "$run/predictions.jsonl"
~~~

For score-only verification, use the committed signal files. The report uses the v3 policy from the current checkout and the original v2 metric definitions. Reruns have different timings.

~~~bash
check=$(mktemp -d)
python "$base/report.py" --out "$check"
cmp "$base/results/predictions.jsonl" "$check/predictions.jsonl"
cmp "$base/results/diagnostics.json" "$check/diagnostics.json"
~~~

Local nonbrowser regression verification yielded 444 passed, 65 deselected and three dependency warnings. No browser or CI result is inferred here.

~~~bash
cd backend
python -m pytest -q tests/test_membership*.py tests/test_offline_membership.py tests/test_{category_enumeration,classification_replay,directory_strategy,directory_workflow,inventory_conditions,inventory_permissions,structure_discovery,structured_categories,structured_grounding,structured_source_generation,unseen_category_transfer,xavkit_benchmark}.py -m 'not browser' --tb=short
~~~
