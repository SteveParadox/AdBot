# Purchase evidence and completion

The [subsequent worker review](offer-proof/README.md) extends these earlier service controls to disputed seller evidence, constrained baskets, memory carryover and final publication.

The branch `study-shopping-scope` starts at Stage 4 integration snapshot `17374b623f651a8695db70059abbdb8b3b46d72e`. The final measured runtime is `d2cd94dad2ee65855f36d13797cae65974fa53ce`. This work has no dependency on the offline directory classifier.

## Decision contract

A positive case requires `quality=complete` on sufficient evidence. An adverse case requires withholding completion. Each label was supplied outside the runtime. The adapter supplied the same observations and scripted synthesis and verification proposals to each version. Fresh and restored answers were evaluated separately. Replays and repeated timing samples add no independent objectives.

| Control | Correct before | Correct after | False completions before | False completions after |
|---|---:|---:|---:|---:|
| 11 prompts about one domestic offer | 3/11 | 11/11 | 8/9 adverse | 0/9 adverse |
| 20 paired prompts, sufficient and insufficient evidence | 20/40 | 40/40 | 20/20 adverse | 0/20 adverse |

Both versions accepted all 2 and 20 sufficient cases respectively. False completions as a share of accepted cases fell from 8/10 to 0/2 and from 20/40 to 0/20. All corresponding replays agreed. Each of strict limits, inclusive limits, product counts, offer counts and seller counts had four sufficient and four insufficient cases in the paired set. Each group improved from 4/8 to 8/8 correct. The final version issued 20 `verified_complete` and 20 `verified_partial` receipts. The starting version issued no shopping verification receipt.

The paired set was frozen independently under SHA-256 `ff98918258e71fad03f87186f2f57b0dfd2350a139adcd9bb7eed49837114b57`. The first hidden run on `475f3f9` accepted 17/20 valid and 0/20 adverse cases. All three misses concerned retailers followed by a selling clause. The reviewer then disclosed the panel. Their recheck on `49b4b82` and the final developer rerun above are regression evidence. See `paired-shopping-recheck.json` and `paired-shopping-corrected.json` in the pinned audit revision.

Nominal two-sided 95% Wilson intervals for adverse acceptance are 0–29.9% for 0/9 and 0–16.1% for 0/20. Valid-acceptance intervals are 34.2–100% and 83.9–100%. The controls share fixtures and were selected deliberately. They cannot establish the Stage 4 false-success threshold or general shopping competence.

## Runtime changes

- The original path could render a complete answer from one suitable card, treated strict price ceilings as inclusive and could lose a ceiling at trailing punctuation. Discovery, final review, checkpoint restoration and worker publication now share the user's quantity, counted noun, item condition, stock requirement and seller constraints.
- Price checks use decimal arithmetic, currency and strict or inclusive limits. Unsupported ranges, aggregates, periodic prices and conflicting currencies with detected monetary cues cannot count as unconstrained purchases. A standalone budget edit can retain the prior normalized inventory scope after round-trip validation. Only prior user constraints can supply that scope.
- Matching titles and categories supply lexical evidence. Checked GTINs, manufacturer part numbers and model identifiers link duplicates. A weak title cannot establish a common model. Offers count by seller and product. Seller identity uses the observed name or fallback domain. Bounded assignment and stable tie-breaking handle requests for distinct products from different sellers.
- The public `verification.shopping` record contains the unit, required bounds, observed count, shortfall, witness IDs and price conflicts. Cards must match source-bound structured observations. Direct same-page price disagreements about the same actor produce an unresolved result. Disputed prose becomes an excerpt before memory ingestion. A database regression requires unrelated supported facts to remain usable.
- The worker retains ownership, budget, digest and freshness checks. It also validates the displayed list, claims, citations, rendered answer and objective receipt before persistence. A completed job can deliver a partial result with an explicit shortfall.

## Implementation ledger

| Commit | Experiment or correction |
|---|---|
| `ac0ff7d103a2ae221943b474de895ac1f92a3f36` | Initial parser controls had 31/56 failures. Strict and inclusive prices improved the original prompts to 8/11. Three count misses remained. |
| `475f3f98838bfa7f3d2c315296e265652c962dfb` | Unit witnesses, resume and publication brought original prompts to 11/11. A development fixture also needed corrected search terms for unrelated prose to reach the verifier. |
| `49b4b827fe1da6955e6a0b84449834dd26cd956a` | Preserve the seller as the counted unit in relative clauses. 13/24 initial failures, then 75 focused passes. |
| `630c61a1af649aae03574d1539529cda8f4f41c3` | Cross-format price disagreement. Four failures reproduced, then 64 focused passes. |
| `7ac16a90a4bf3e084493abfa52f357d113d81658` | Unquantified requests, missing brands and early stopping. Frozen predecessor failed 15/42. Updated runtime passed 42/42. |
| `22c90b2f0847a5dbc3fcb843bd4866d773d57ae7` | Postfixed and unsupported price limits. 24/103 initial failures, then 104 passes including an extra routing control. |
| `fead7d83b832fe3ef0069b9f05efbfb977127244` | Equal-price assignment changed on reranking in 74/250 generated pools. Stable bounded selection reduced this to 0/250. Seed 34033. |
| `fa778dc9a9fb26a798bb8ce219e12c8abef5ccaa` | Five malformed projections with newly computed digests exposed verification gaps. The focused suite passed 153 checks after correction. |
| `89dd73f62a86f7abc2b57f9a792ddc3734bfbfcd` | A disputed price was stored as a semantic fact despite partial quality. The corrected memory and shopping group passed 100 checks. |
| `d2cd94dad2ee65855f36d13797cae65974fa53ce` | Generic condition and budget-only follow-up controls failed 16/17 initially. A second-hand modifier was initially parsed as a duration. The corrected group passed 263 checks. |

## Timing and resource accounting

Each observation includes fixture creation and extraction, the fresh research run and a checkpoint replay. The single-offer set ran five times per prompt per revision. The script requires identical traces on every repeat. Each paired input ran once per revision. Wall and CPU values below use the median and nearest-rank p95 in milliseconds. Peak Linux process RSS includes application imports.

| Measurement | Before | After |
|---|---:|---:|
| Single-offer wall time across 55 runs | 254.289 / 422.686 | 264.383 / 478.914 |
| Single-offer process CPU across 55 runs | 179.697 / 239.269 | 181.141 / 262.697 |
| Single-offer peak RSS in KiB | 131,936 | 132,348 |
| Paired wall time across 40 runs | 806.750 / 1,801.720 | 305.555 / 629.110 |
| Simulated synthesis and verification calls | 220 + 160 | 220 + 160 |

The runs shared a busy host. Single-offer timing rose while paired timing fell. These samples do not isolate a causal latency change. The adapters used no remote inference or browser actions. Billed cost was zero. Real model token counts, browser throughput and live network latencies were unmeasured.

## Reproduction

Use Linux with the repository's backend development dependencies, local Git objects for the measured revisions and CPython 3.12.14. The public adapters are from `bd06e405de0264c58b3157554f4b54379651cee1`. Start at repository root with the backend environment active. The staged copy pins the evaluator separately from each application tree.

```bash
P=docs/intelligence/stage4/shopping
A=docs/intelligence/stage4/architecture-audit
D=$(mktemp -d)
mkdir -p "$D/shopping"
git archive bd06e405de0264c58b3157554f4b54379651cee1 \
  "$A/shopping_checks.py" "$A/source_tree.py" "$A/shopping_paired.py" "$A/paired-shopping.json" \
  | tar -x --strip-components=3 -C "$D"
cp "$P/measure.py" "$D/shopping/"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for label in before after
do
  revision=17374b623f651a8695db70059abbdb8b3b46d72e
  if [ "$label" = after ]
  then
    revision=d2cd94dad2ee65855f36d13797cae65974fa53ce
  fi
  nice -n 12 python -IB "$D/shopping/measure.py" --revision "$revision" > "$D/$label.json"
  nice -n 12 python -IB "$D/architecture-audit/shopping_paired.py" --revision "$revision" > "$D/$label-pairs.json"
done
python -IB "$P/paired.py" "$D/before-pairs.json" "$D/after-pairs.json" > "$D/paired.jsonl"
```

`before.json` and `after.json` retain all timing samples and the common trace from each set of repeats. `paired.jsonl` projects the raw paired adapter outputs into matched rows and validates the panel hash, row count, objectives, offered inputs and labels. Run `python -IB "$D/architecture-audit/shopping_checks.py" --revision FULL_SHA` for `price.json` and `candidate.json` at their embedded revisions.

The final local gate ran in the measured candidate checkout.

```bash
cd backend
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 12 python -B -m pytest -q -m 'not browser' --tb=short \
  tests/test_shopping*.py tests/test_research*.py tests/test*cardinal*.py tests/test_memory_attribution.py
ruff check app/research/{shopping,shopping_request,shopping_review,service,publication,evidence,memory,checkpoint,contracts}.py \
  tests/test_shopping*.py app/agent/cardinality.py ../docs/intelligence/stage4/shopping/*.py
```

The selected regression gate passed 1,040 tests in 143.84 seconds. It excluded 12 browser tests and emitted three dependency warnings. Ruff reported no errors in the listed files.

## Remaining limits

The parser supports a bounded English grammar. Complex nested quotas, seller aliases, rebates, shipping and tax combinations, title variants, currency conversions and interval pricing need richer evidence. The pre-existing product quality rules remain active. Lexical and identifier checks cannot establish general semantic membership. Same-page price vetoes require the shared measurement parser to resolve an explicit actor, period and comparable units. A different shop may have its own valid price. Older checkpoints containing GTINs or ratings absent from their bound observations can be rejected for safe reconstruction. Browser discovery, live merchants, provider accuracy, cost savings and field reliability remain unverified by this study.
