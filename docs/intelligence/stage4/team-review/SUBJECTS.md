# Binding measurements to the requested subject

## Findings and scope

A literal quotation about a different edition satisfied an explicit price question because both names shared the same content words. A second defect rejected an answer stated “per month” when the question asked for a monthly price. Reproduction used an approving simulated verifier, so the application had to catch each mismatch. The publication decision is the end point for the worker probes. Coverage by itself measures one necessary condition only.

The fixes use an ordered, unstemmed identity for explicit measurement subjects. Prose must identify its own actor. An observed heading can introduce a short field. Horizontal rows bind their first cell and property header, while vertical rows bind their document owner and field name. Physical predicates require a compatible quantity and billing intervals must agree. Two or three short affirmative predicates may share an actor when each dimension and value can be resolved locally. This derived view stays in the coverage check. The cited text, role permissions and stored evidence stay unchanged.

A second pass preserved symbol-bearing labels, dotted initials, model numbers and common determiners. The price check can disregard leading numbers only when the bound actor accounts for them. The unit check also rejects mass as a measure of altitude or elevation. Table and prose checks retain the same ordered subject even where lexical retrieval stems two labels alike.

## Paired diagnostics

The first pair compared `3451f89c4f85147a978b5f7d11fa1cff10f6e59e` with `53261f7d1ec1f849e046788dee41dc5191b86fa1`. The released [review probes](../reviews/crew/) cover eight price contrasts, four physical subject contrasts, four billing presentations and one browser objective. Each row counts paired decisions. The same contrast appears in multiple forms.

| Probe | Correct before | Correct after | False approvals before → after | Valid refusals before → after |
| --- | ---: | ---: | ---: | ---: |
| Direct price publication | 27/48 | 48/48 | 21 → 0 | 0 → 0 |
| Direct physical publication | 16/32 | 32/32 | 16 → 0 | 0 → 0 |
| Direct billing publication | 12/16 | 16/16 | 0 → 0 | 4 → 0 |
| SQLite worker and loopback Chromium | 15/18 | 18/18 | 3 → 0 | 0 → 0 |

The worker saw both the displayed and prose values on all trials. A valid result required a completed job and a publishable receipt. The two observations agreed in six cases, disputed one another in six, and named different editions in six. For different editions, only the displayed value addressed the objective. The candidate retained a proposed quotation in the failed result on three wrong-edition trials. Those failed tasks did not have a publishable completion receipt. The raw field `published` records the presence of the selected quotation in the result, even when the API reports failure.

Each arm made 18 page loads. Simulated calls increased from 48 to 54 as the three newly rejected proposals each triggered two additional decisions. Median elapsed time rose from 2,016.659 to 2,899.125 ms. Nearest-rank p95 rose from 3,517.562 to 5,765.912 ms. The arms ran sequentially on a shared CPU under varying contention. The largest of 18 samples is the p95 here. Neither timing establishes steady-state performance. Real inference calls, token usage and charges were zero.

The second pair compared `6c8c85136a2bf5d335ea8258fa4762e17ad96222` with `0014d4e8a770bd054ff4d680ca219bdcd7c30380` using [developer coverage probes](measurement_names.py). Twelve spelling contrasts in two orientations, both valid and invalid, across four presentations improved from 128/192 to 192/192. The first arm incorrectly accepted 44 wrong actors and rejected 20 correct actors. A separate 12-case detail group improved from 5/12 to 11/12. One valid refusal remained. “Check the brochure then state the price of the Lake 2” required a separate brochure topic even when the correct price was cited. The bare price established no record of consulting a brochure. This ambiguity needs a process receipt or clearer task interpretation.

The data are correlated, released development diagnostics. The sample lacks independent tasks for a population interval or a Stage 4 acceptance estimate. No external site, hidden acceptance labels or live provider participated. Title qualifiers, unfamiliar units and ambiguous multi-clause phrases still require conservative abstention. The first patch also caused two integrated regressions on measured mass and an explicit plan rate. Those were reproduced on the second baseline and corrected on the second candidate. A direct attempt to run the new implementation-specific test module on the older code could not import its new helper. The paired developer probe instead uses only the existing `coverage_gaps` interface on both revisions.

## Reproduction

The [archived arrays and grades](raw/subjects/) contain only fixture observations and selected decision metrics. The driver revision and exact SHA-256 digests of all six reviewer files are in `decisions.json`. Use the environment in the [team review setup](README.md), including local Chromium. From the repository root, run the following commands with the backend virtual environment active. Log files may contain application startup text. The scripts emit the result array at the end.

```sh
unset ADBOT_GROQ_API_KEY
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
study="$PWD/docs/intelligence/stage4/team-review"
tmp=$(mktemp -d)
git archive bf775fd2e5fa743bb4322d6bdccb88e561ba518b docs/intelligence/stage4/reviews/crew | tar -x -C "$tmp"
crew="$tmp/docs/intelligence/stage4/reviews/crew"
for rev in 3451f89 53261f7 6c8c851 0014d4e
do
  git worktree add --detach "$tmp/$rev" "$rev"
  if [ "$rev" = 3451f89 ] || [ "$rev" = 53261f7 ]
  then
    for driver in subjects properties basis format_worker
    do
      (cd "$tmp/$rev" && nice -n 10 python -I "$crew/$driver.py") > "$tmp/$rev-$driver.log"
    done
  else
    (cd "$tmp/$rev" && nice -n 10 python -I "$study/measurement_names.py") > "$tmp/$rev-names.json"
  fi
done
python -I "$study/grade_measurements.py" | diff - "$study/raw/subjects/grades.json"
```

The last command regrades the archived arrays offline. The implementation check on `0014d4e` used the following command in `backend`. It passed 906 tests in 162.51 seconds with four browser tests deselected and three dependency warnings. On `53261f7` the first subset excluding the three new name, obligation and requirement modules and final modifier, boundary and rate modules passed 788 tests with four deselections. The browser trials above ran separately.

```sh
nice -n 10 python -m pytest -q --tb=short -m 'not browser' \
  tests/test_measurement_names.py tests/test_agent_answer_obligations.py tests/test_measurement_requirements.py \
  tests/test_measurement_owner.py tests/test_table_grounding.py tests/test_research_clause_scope.py \
  tests/test_field_origin.py tests/test_factual_obligations.py tests/test_general_answer_evidence.py \
  tests/test_research_predicates.py tests/test_research_breadth.py tests/test_research_objective.py \
  tests/test_research_graph.py tests/test_research_measurements.py tests/test_research_measures.py \
  tests/test_comparison_scope.py tests/test_operand_review.py tests/test_execution_orchestration.py \
  tests/test_publication_authority.py tests/test_dynamic_fields.py tests/test_research_mod*py \
  tests/test_research_boundaries.py tests/test_research_rate_operators.py
```
