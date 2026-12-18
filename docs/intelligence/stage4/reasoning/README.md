# Deterministic reasoning in direct research

The development diagnostic increased from 38/110 to 110/110 correct decisions. The main change was coverage. Main answered seven of the 68 solvable inputs. The final solver answered all 68 and correctly withheld a definitive answer on 42 other inputs. The implementation team authored these questions. These results do not estimate held-out performance, open-ended reasoning, browser task completion or Stage 4 readiness.

## Runtime and limits

The existing research router in `backend/app/research/contracts.py` calls `app.cognition.solver.solve` for eligible automatic questions. The direct branch of `Research.run` calls the same solver before generation. The new implementation keeps the public result shape, including `method`, `version`, `answer` and `status`. It reads the entire input, up to 256 characters after trimming. Unresolved calculations give the direct worker a partial result. A declined input returns `None` to the existing route, which can still select a different path. This solver cannot authorize actions or acquire sources. It adds no dependencies, network access, model requests, state storage or orchestration loop.

| Component | Supported inputs and safeguards |
|---|---|
| `algebra.py` | Rational arithmetic without executable syntax. At most 64 tokens per side and 12 nested parser levels. Supports up to four simultaneous affine equations in x, y and z, or a single one-variable inequality. Checks unique solutions by exact substitution, and inequalities on both sides of their boundary. Rejects nonlinear operations, ambiguous divisors and malformed trailing text. |
| `calculation.py` and `quantities.py` | Decimal and rational measurements use exact fractions. Dimensional checks, absolute zero, conversions through a common base, mean bounds, nonnegative weights and up to eight consecutive percentage changes. Caps lists at 32 entries. Checks reduced rational sizes at 512 bits in expression, elimination and aggregation operations. |
| `calendar_math.py` | Civil dates, inclusive weekdays and absolute elapsed units. Converts named local times by round trip through UTC. Missing or ambiguous times require a UTC instant. No implicit current time, leap seconds, holiday rules or local time zone. |
| `geometry.py` | Latitude and longitude in degrees, on a sphere. The user supplies the radius for distances. Answers identify the convention and mark the distance approximation to 0.001 km. The vector half-angle formula handles poles and the antimeridian. Separation differences within 10⁻¹² radians remain unresolved. No place lookup or road distances. |
| `logic.py` | Explicit Boolean premises, one optional added assumption and is/must/can questions. At most 12 clauses and eight Boolean symbols, hence at most 256 assignments. An assumption cannot discard conflicting facts. Strict order questions use a cycle check and transitive closure on one comparison dimension. Inconsistent premises remain unresolved. A conditional conclusion establishes only what follows from the premises. |

The scope excludes unstructured factual verification and free-form text problems. A recognized expression does not prove that its premises describe reality. New conservative declines include case-colliding variable names, unqualified date-shaped arithmetic and compound percentage changes with a negative intermediate base. Use an explicit arithmetic directive or spaced operators to request subtraction. Existing uppercase variable inputs remain supported when they have no conflicting lowercase spelling.

## Frozen development measurements

[Protocol](protocol.md) and [questions](questions-v1.json) were committed at `188d800ca1eb7d2939de2f9ce4b15ad1efc114c2` before runtime edits. The first two archive attempts failed during setup because the worktree root was incorrect and the application required an API configuration during import. The final evaluator uses an isolated temporary home, an ephemeral local key and an in-memory SQLite URL. The successful baseline and frozen evaluator were recorded at `22c27bfa816f312cf04484b57771a875d9de4b8d` before implementation. The question file SHA-256 is `ed8261e093e7fed5d8e20c6ca364ade3f6f0489d1f82062222be0feac4aa0dcc` and the evaluator SHA-256 is `83623259cc7936e23e30adc219c75949b282b6f3b0dc38c341e9d2e2976ac954`.

| First trial group | Main | Final |
|---|---:|---:|
| Existing direct capabilities | 9/9 | 9/9 |
| Linear constraints | 0/13 | 13/13 |
| Statistics and scenarios | 0/14 | 14/14 |
| Quantities and dimensions | 0/12 | 12/12 |
| Temporal | 0/12 | 12/12 |
| Geometry | 0/8 | 8/8 |
| Logic and ordering | 0/13 | 13/13 |
| Out-of-scope controls | 29/29 | 29/29 |
| **Total** | **38/110** | **110/110** |

| Measure | [Main](main.json) | [First candidate](candidate-a.json) | [Final candidate](candidate.json) |
|---|---:|---:|---:|
| First-trial success, 95% Wilson interval | 26.32–43.82% | 96.63–100% | 96.63–100% |
| Correct computed decisions | 7/68 | 68/68 | 68/68 |
| Appropriate unresolved decisions | 2/13 | 13/13 | 13/13 |
| Incorrect computed decisions among computed answers | 0/7 | 0/68 | 0/68 |
| Upper endpoint for this error rate, 95% Wilson interval | 35.43% | 5.35% | 5.35% |
| Median / p95 milliseconds, first trial | 0.041 / 0.171 | 0.102 / 0.673 | 0.058 / 0.396 |
| Correct over three trials | 114/330 | 330/330 | 330/330 |
| Median / p95 milliseconds, all trials | 0.042 / 0.101 | 0.095 / 1.085 | 0.052 / 0.173 |
| Loop CPU seconds over three trials | 0.022988 | 0.069607 | 0.027418 |
| Peak child resident memory including imports, KiB | 70,332 | 70,592 | 70,568 |

The final version took more CPU and time per query than main and answered 61 additional distinct calculations. Each measurement includes routing and one explicit solver call, so automatic routing can invoke the solver twice. The shared host introduces timing noise. Repeats are correlated. No benchmark process performed provider inference, web research, browser work or a paid operation. Input and output tokens and inference cost were zero. We did not measure savings against a model answering the declined questions. The sample cannot validate a false-success target below 1%.

## Self-review and corrections

A perfect result on the initial diagnostic concealed incorrect answers. [Sixteen additional controls](review-v1.json) were written during self-review and replayed separately after reproducing the issues. The first draft lacked an unresolved stratum, causing an empty-median error during summary. A contradictory-premises control supplied that stratum. No primary questions or grading rules changed.

| [Review replay](review.json) | Passed | Incorrect computed decisions |
|---|---:|---:|
| Main | 11/16 | 3/7 |
| First candidate | 7/16 | 9/14 |
| Final candidate | 16/16 | 0/5 |

Unicode case folding could change the meaning of a comparison keyword while bypassing unit checks. Variables that differed only in case could silently merge in algebra or split into different premises in logic. A compact date could be reported as subtraction or division. A percentage increase could move a negative intermediate value further below zero. The corrections enforce ASCII comparison keywords, validate variable identity and decline ambiguous cases. The explicit review cases were selected for these defects and carry no independent generalization claim.

## Reproduction

Tests ran on 2026-12-17 with Linux x86-64, CPython 3.12.14, system time zone database 2026c and installed `tzdata` 2025.2. Use a virtual environment with `backend/requirements-dev.txt` installed. Zone rules can change across releases. The following commands require the listed commits in the local object database. Run in a disposable checkout to preserve the recorded timing files. Committed JSON keeps each attempt on one line for review. The replay emits the same fields with expanded whitespace.

```sh
cd docs/intelligence/stage4/reasoning
base=ff02191853056399a96a5e8b033ed2bd6a4c2821
first=b8f23617ff026f793c8276f576d74e4933fc949c
candidate=c39ededff94bd2bdc84f0a1e6b75ded91d13bec4
python measure.py "$base" main.json
python measure.py "$first" candidate-a.json
python measure.py "$candidate" candidate.json
python review.py "$base" "$first" "$candidate"
```

The final test-only revision `5c6f0d079569335f740de377f84f5e53a8c139eb` adds an independent truth-table check. Its application files match `c39eded`. From the repository root on that revision, with service test URLs unset, run the non-browser suite.

```sh
cd backend
python -m pytest -q tests/test_*reasoning.py tests/test_calendar_geometry.py tests/test_research*.py -m 'not browser' --tb=short
ruff check app/cognition tests/test_*reasoning.py tests/test_calendar_geometry.py ../docs/intelligence/stage4/reasoning/*.py
```

The original 27 checks passed on main. The final 80 reasoning checks include API submission, claim, worker execution and retrieval of the persisted result. Eight new end-to-end cases require zero provider calls, charged tokens, search requests and attempted pages. Other checks use independent formulas for 350 two-variable systems, 180 spherical distances and 56 weekday counts, all permutations for 120 strict-order problems, and 360 truth-table queries across negated literals, hypotheses and modalities.

The [verification receipts](checks.json) record 308 passes and nine browser deselections on this branch. An additional temporary overlay with the research workstream at `947b8d625757f900e235614172c17d04c02e8c05` passed 487 checks with 11 browser deselections. Each reported three dependency warnings from OpenTelemetry, Starlette test client compatibility and optional SOCKS support. Ruff passed. The browser, PostgreSQL, Redis, pgvector and live provider gates are outside this component check. Integration with other branches still requires their own verification.

To repeat the overlay, export the two committed file sets into a fresh temporary directory and run the same pytest command. These commands use the listed trusted archives only and leave the temporary directory available for inspection.

```sh
base=ff02191853056399a96a5e8b033ed2bd6a4c2821
research=947b8d625757f900e235614172c17d04c02e8c05
tested=5c6f0d079569335f740de377f84f5e53a8c139eb
folder=$(mktemp -d)
git archive "$research" backend | tar -x -C "$folder"
git diff --name-only -z "$base" "$tested" -- backend | xargs -0 git archive "$tested" | tar -x -C "$folder"
cd "$folder/backend"
python -m pytest -q tests/test_*reasoning.py tests/test_calendar_geometry.py tests/test_research*.py -m 'not browser' --tb=short
```

## Independent branch retest

The separate reasoning change keeps the original study history. It also extends the ambiguous-date check to short years. An explicit arithmetic directive still selects arithmetic. The runtime is independent of PR #40. No offline semantics assets, generation or external destinations are required.

The evaluation harness and data digests match the original study. [Main](packaged-ff02191.json) scored 38/110 and the [packaged application](packaged-4e6528c.json) scored 110/110 on the first trial. Three repetitions yielded 114/330 and 330/330, respectively. These are 110 previously disclosed development questions, including 29 appropriate abstentions and 13 unresolved cases. The solver computed the other 68 exactly as graded. First-trial median / nearest-rank p95 rose from 0.043 / 0.298 ms to 0.098 / 0.513 ms. These timings cover local routing and calculation on a shared CPU. They exclude job queueing and HTTP. The small error-free sample leaves an upper 95% Wilson endpoint of 5.35% for error among computed results. The [scope and evaluation limits](protocol.md) still apply.

On Python 3.12 with backend development dependencies installed, use the repository root and a separate output directory.

```sh
folder=$(mktemp -d)
for sha in ff02191853056399a96a5e8b033ed2bd6a4c2821 4e6528c7dc6ac45e183bed1b2fd016c8c366b396
do
  python -IB docs/intelligence/stage4/reasoning/measure.py "$sha" "$folder/$sha.json"
done
ruff check backend scripts docs/intelligence/stage4/reasoning
cd backend
python -m pytest -q -m 'not browser' tests/test_*reasoning.py tests/test_calendar_geometry.py tests/test_research*.py --tb=short
```

The packaged code passed static analysis and 312 tests. Nine browser cases were excluded. The 84 focused checks are a subset of the 312.
